"""Tests for the Steam posters in the GUI. Nothing here reaches the internet."""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PySide6.QtCore import QBuffer, QElapsedTimer, QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from export_inspector.gui import sources
from export_inspector.gui.main_window import MainWindow
from export_inspector.gui.settings_dialog import SettingsDialog
from export_inspector.gui.steam.posters import ABSENT, FAILED, OK, PosterStore
from export_inspector.steam import posters
from tests.gui_snapshot import FIXTURES

SIZE = QSize(160, 240)


def image(width: int, height: int) -> bytes:
    picture = QImage(width, height, QImage.Format_RGB32)
    picture.fill(Qt.darkGreen)
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    picture.save(buffer, "PNG")
    return buffer.data().data()


def listing(app_id: str, **assets: str) -> bytes:
    assets["asset_url_format"] = f"steam/apps/{app_id}/${{FILENAME}}"
    return json.dumps({"response": {"store_items": [{"assets": assets}]}}).encode()


def wait_until(condition, timeout_ms: int = 5000) -> None:
    timer = QElapsedTimer()
    timer.start()
    while not condition():
        assert timer.elapsed() < timeout_ms, "Timed out waiting for the GUI"
        QApplication.processEvents()


class FakeSteam:
    """Answers downloads from a dict; anything else is absent."""

    def __init__(self) -> None:
        self.answers: dict[str, tuple[str, bytes]] = {}
        self.asked: list[str] = []

    def fetch(self, url, done) -> None:
        self.asked.append(url)
        done(*self.answers.get(url, (ABSENT, b"")))


@pytest.fixture
def steam() -> FakeSteam:
    return FakeSteam()


@pytest.fixture
def store(qt_app, tmp_path, steam) -> PosterStore:
    made = PosterStore()
    made.folder = tmp_path / "posters"
    made.fetch = steam.fetch
    made.set_enabled(True)
    return made


def ask(store: PosterStore, app_id: str = "1001"):
    """Ask for a poster, let its download finish and ask again."""
    if store.pixmap(app_id, SIZE) is None:
        wait_until(lambda: not store.is_coming(app_id))
    return store.pixmap(app_id, SIZE)


def test_poster_is_downloaded_once_and_kept(store, steam) -> None:
    steam.answers[posters.poster_url("1001")] = (OK, image(600, 900))
    assert ask(store).size() == SIZE
    store.memory.clear()
    store.set_enabled(False)  # Saved posters need no download.
    assert ask(store).size() == SIZE
    assert len(steam.asked) == 1


def test_other_address_and_banner_come_from_the_lookup(store, steam) -> None:
    steam.answers[posters.lookup_url("1001")] = (
        OK, listing("1001", library_capsule="abc/poster.jpg", header="header.jpg"),
    )
    steam.answers[posters.IMAGE_URL + "steam/apps/1001/header.jpg"] = (OK, image(460, 215))
    pixmap = ask(store)
    assert (pixmap.width(), pixmap.height()) == (160, 74)
    assert len(steam.asked) == 4


def test_a_game_without_images_is_not_asked_for_again_until_later(store, steam) -> None:
    steam.answers[posters.lookup_url("1001")] = (OK, b'{"response": {}}')
    assert ask(store) is None
    asked = len(steam.asked)
    store.retry_failed()
    assert ask(store) is None
    assert len(steam.asked) == asked

    os.utime(store.folder / "1001.none", (0, 0))
    store.retry_failed()
    ask(store)
    assert len(steam.asked) > asked


@pytest.mark.parametrize("answer", [(FAILED, b""), (OK, b"<html>")])
def test_a_failed_lookup_is_tried_again_after_a_reload(store, steam, answer) -> None:
    steam.answers[posters.lookup_url("1001")] = answer
    assert ask(store) is None
    asked = len(steam.asked)
    assert ask(store) is None
    assert len(steam.asked) == asked
    steam.answers[posters.poster_url("1001")] = (OK, image(600, 900))
    store.retry_failed()
    assert ask(store) is not None


def test_nothing_is_downloaded_while_off_or_for_an_odd_id(store, steam) -> None:
    assert ask(store, "../1001") is None
    store.set_enabled(False)
    assert ask(store) is None
    QTest.qWait(80)
    assert steam.asked == []


def test_real_downloads_tell_absent_from_failed(qt_app) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response({"/ok": 200, "/absent": 404}.get(self.path, 500))
            self.end_headers()
            self.wfile.write(b"body")

        def log_message(self, *_args) -> None:
            pass

    # Threaded, because Qt may open a spare connection and leave it idle.
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        store = PosterStore()
        results = {}
        for path in ("ok", "absent", "broken"):
            store.fetch(
                f"http://127.0.0.1:{server.server_port}/{path}",
                lambda result, data, name=path: results.update({name: (result, data)}),
            )
        wait_until(lambda: len(results) == 3)
    finally:
        server.shutdown()
        server.server_close()
    assert results == {"ok": (OK, b"body"), "absent": (ABSENT, b""), "broken": (FAILED, b"")}


@pytest.fixture
def window(qt_app, message_boxes, tmp_path, steam):
    sources.save_source_path("steam", str(FIXTURES / "steam" / "library.csv"))
    main_window = MainWindow()
    tab = main_window.source_tabs["steam"]
    tab.posters.folder = tmp_path / "posters"
    tab.posters.fetch = steam.fetch
    main_window.tabs.setCurrentWidget(tab)
    main_window.show()
    yield main_window
    main_window.close()
    main_window.deleteLater()


def test_views_share_the_filter_and_the_selected_game(window) -> None:
    tab = window.source_tabs["steam"]
    tab.load_export()
    assert tab.games.views.currentWidget() is tab.games.table
    tab.posters_button.click()
    view = tab.poster_page.view
    assert tab.games.views.currentWidget() is tab.poster_page
    assert view.model().rowCount() == 4

    QApplication.processEvents()
    QTest.mouseClick(
        view.viewport(), Qt.LeftButton, pos=view.visualRect(view.model().index(2, 0)).center()
    )
    game = tab.games.row_at(view.currentIndex()).details()
    assert view.currentIndex().row() == 2
    assert tab.details.game is game
    tab.table_button.click()
    assert [index.row() for index in tab.games.table.selectionModel().selectedRows()] == [2]

    tab.posters_button.click()
    tab.games.filter_edit.setText("racer")
    assert view.model().rowCount() == 1


def test_the_poster_page_says_to_load_first(window) -> None:
    sources.app_settings().setValue(sources.POSTERS_SETTING, True)
    window.refresh_sources()
    tab = window.source_tabs["steam"]
    tab.posters_button.click()
    assert tab.poster_page.hint.isVisible()
    assert "Press Load" in tab.poster_page.hint.text()
    tab.load_export()
    assert tab.poster_page.hint.isHidden()


def test_the_chosen_view_is_remembered(window) -> None:
    window.source_tabs["steam"].posters_button.click()
    other = MainWindow()
    tab = other.source_tabs["steam"]
    assert tab.posters_button.isChecked()
    assert tab.games.views.currentWidget() is tab.poster_page


def test_posters_wait_for_the_setting(window, steam) -> None:
    tab = window.source_tabs["steam"]
    for game_id in ("1001", "1002", "1003", "1004"):
        steam.answers[posters.poster_url(game_id)] = (OK, image(600, 900))
    tab.load_export()
    tab.posters_button.click()
    QTest.qWait(80)
    assert steam.asked == []
    assert not tab.poster_page.hint.isHidden()
    assert tab.details.poster.isHidden()

    dialog = SettingsDialog(window, "steam", window.themes)
    page = next(page for page in dialog.source_pages.values() if page.source.key == "steam")
    assert not page.download_posters.isChecked()
    page.download_posters.setChecked(True)
    page.save()
    window.refresh_sources()
    assert tab.poster_page.hint.isHidden()
    wait_until(lambda: len(steam.asked) == 4 and not tab.posters.active)
    assert tab.details.poster.pixmap().height() == 300
