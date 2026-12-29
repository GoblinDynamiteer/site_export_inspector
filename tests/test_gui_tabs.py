"""Offscreen behaviour tests for the GUI tabs.

Each test loads synthetic fixtures through the real tab widgets and compares the visible
text (status labels, tables, detail panes) with a golden snapshot in ``tests/golden/``
(``pytest --update-golden`` rewrites them after an intended change).
Tabs are reached through ``MainWindow`` by title, so these tests keep working while the
tab classes move between modules.
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QElapsedTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QWidget

from export_inspector.gmail import sqlite_index
from export_inspector.gui import common, sources
from export_inspector.gui.appearance import (
    AppearanceSettings,
    apply_appearance,
    save_appearance,
)
from export_inspector.gui.chips import Chip
from export_inspector.gui.main_window import MainWindow
from tests.gui_snapshot import FIXTURES, Snapshot, each_row_detail

TAB_TITLES = ["Messenger", "Google Mail", "Untappd", "Runkeeper", "Trakt", "Steam"]

SECOND_GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="export-inspector-test" xmlns="http://www.topografix.com/GPX/1/1">
  <trk>
    <name>Running evening sample</name>
    <trkseg>
      <trkpt lat="59.3293" lon="18.0686"><ele>10.0</ele><time>2022-01-03T18:00:00Z</time></trkpt>
      <trkpt lat="59.3350" lon="18.0750"><ele>12.0</ele><time>2022-01-03T18:04:00Z</time></trkpt>
      <trkpt lat="59.3400" lon="18.0800"><ele>15.0</ele><time>2022-01-03T18:09:00Z</time></trkpt>
    </trkseg>
  </trk>
</gpx>
"""


@pytest.fixture
def window(qt_app, message_boxes):
    main_window = MainWindow()
    yield main_window
    main_window.close()
    main_window.deleteLater()


def tab(window, title: str) -> QWidget:
    tabs = window.tabs
    for index in range(tabs.count()):
        if tabs.tabText(index) == title:
            return tabs.widget(index)
    raise AssertionError(f"No tab titled {title!r}")


def module_of(widget: QWidget):
    """Return the module defining the widget's class, wherever it currently lives."""
    return sys.modules[type(widget).__module__]


def wait_until(condition, timeout_ms: int = 10000) -> None:
    timer = QElapsedTimer()
    timer.start()
    while not condition():
        assert timer.elapsed() < timeout_ms, "Timed out waiting for the GUI"
        QApplication.processEvents()


def test_main_window_has_all_tabs(window) -> None:
    tabs = window.tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == TAB_TITLES
    menus = [action.text() for action in window.menuBar().actions()]
    assert menus == ["File"]


def test_messenger_tab_loads_threads_and_filters(window, make_snapshot, tmp_path) -> None:
    source = tmp_path / "messenger"
    (source / "alice").mkdir(parents=True)
    (source / "carol").mkdir()
    shutil.copy(FIXTURES / "messenger" / "message_1.json", source / "alice" / "message_1.json")
    (source / "carol" / "message_1.json").write_text(
        json.dumps(
            {
                "participants": [{"name": "Carol Example"}, {"name": "Alice Example"}],
                "messages": [
                    {"sender_name": "Carol Example", "timestamp_ms": 1641200000000, "content": "Morning coffee?"},
                    {"sender_name": "Alice Example", "timestamp_ms": 1641240000000, "content": "Sorry, saw this late"},
                ],
            }
        ),
        encoding="utf-8",
    )
    messenger = tab(window, "Messenger")
    snapshot = make_snapshot("messenger", {str(tmp_path): "<TMP>"})

    sources.save_source_path("messenger", str(source))
    messenger.load_chat()
    snapshot.add("status", messenger.status_label.text())
    snapshot.add(
        "threads",
        "\n".join(messenger.thread_list.item(i).text() for i in range(messenger.thread_list.count())),
    )
    for row in range(messenger.thread_list.count()):
        messenger.thread_list.setCurrentRow(row)
        snapshot.add(f"thread {row} info", messenger.info_label.text())
        snapshot.add(f"thread {row} status", messenger.status_label.text())
        snapshot.add(f"thread {row} messages", messenger.viewer.toPlainText())

    messenger.thread_list.setCurrentRow(0)
    messenger.filter_edit.setText("confirmed")
    snapshot.add("filtered status", messenger.status_label.text())
    snapshot.add("filtered messages", messenger.viewer.toPlainText())
    snapshot.assert_matches()


def check_gmail_tab(gmail, snapshot: Snapshot) -> None:
    snapshot.add("status", gmail.status_label.text())
    snapshot.add_table("table", gmail.table)
    for row, text in enumerate(each_row_detail(gmail.table, gmail.detail_text)):
        snapshot.add(f"detail {row}", text)
    gmail.filter_edit.setText("coffee")
    snapshot.add("filtered status", gmail.status_label.text())
    snapshot.add_table("filtered table", gmail.table)
    gmail.filter_edit.setText("")


def test_gmail_tab_loads_mbox(window, make_snapshot) -> None:
    gmail = tab(window, "Google Mail")
    snapshot = make_snapshot("gmail_mbox")

    sources.save_source_path("google_mail", str(FIXTURES / "gmail" / "sample.mbox"))
    gmail.load_mail()
    check_gmail_tab(gmail, snapshot)
    snapshot.assert_matches()


def test_gmail_tab_loads_sqlite_index(window, make_snapshot, tmp_path) -> None:
    mbox_path = FIXTURES / "gmail" / "sample.mbox"
    index_path = tmp_path / "index.sqlite"
    conn = sqlite_index.open_database(index_path, force=False)
    count, stats = sqlite_index.index_mbox(mbox_path, conn, max_body_chars=4000, show_progress=False)
    sqlite_index.write_index_metadata(conn, mbox_path, count, 4000, stats)
    conn.commit()
    conn.close()
    gmail = tab(window, "Google Mail")
    snapshot = make_snapshot("gmail_sqlite", {str(tmp_path): "<TMP>"})

    sources.save_source_path("google_mail", str(index_path))
    gmail.load_mail()
    check_gmail_tab(gmail, snapshot)
    snapshot.assert_matches()


def test_gmail_convert_widget_indexes_and_loads(window, message_boxes, monkeypatch, tmp_path) -> None:
    gmail = tab(window, "Google Mail")
    index_path = tmp_path / "converted.sqlite"
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(index_path), "")
    )
    sources.save_source_path("google_mail", str(FIXTURES / "gmail" / "sample.mbox"))

    gmail.open_convert_widget()
    widget = gmail.convert_widget
    assert widget.path_edit.text() == str(FIXTURES / "gmail" / "sample.mbox")
    widget.convert()
    wait_until(lambda: widget.conversion_thread is None and not widget.isVisible())

    assert index_path.exists()
    assert sources.source_path("google_mail") == str(index_path)
    assert gmail.source_bar.label.toolTip() == str(index_path)
    assert gmail.status_label.text() == "2/2"
    assert message_boxes == [
        ("information", "Conversion complete", f"Indexed 2 messages into:\n{index_path}")
    ]


def test_untappd_tab_loads_all_views(window, make_snapshot) -> None:
    untappd_tab = tab(window, "Untappd")
    snapshot = make_snapshot("untappd")

    sources.save_source_path("untappd", str(FIXTURES / "untappd" / "checkins_multi.json"))
    untappd_tab.load_export()
    snapshot.add("status", untappd_tab.status_label.text())
    views = [
        ("check-ins", untappd_tab.table, untappd_tab.detail_text, untappd_tab.filter_edit),
        ("beers", untappd_tab.beer_table, untappd_tab.beer_detail_text, untappd_tab.beer_filter_edit),
        ("breweries", untappd_tab.brewery_table, untappd_tab.brewery_detail_text, untappd_tab.brewery_filter_edit),
        ("venues", untappd_tab.venue_table, untappd_tab.venue_detail_text, untappd_tab.venue_filter_edit),
    ]
    for name, table, detail, _filter in views:
        snapshot.add_table(f"{name} table", table)
        for row, text in enumerate(each_row_detail(table, detail)):
            snapshot.add(f"{name} detail {row}", text)
    for name, table, _detail, filter_edit in views:
        filter_edit.setText("stout")
        snapshot.add_table(f"{name} filtered 'stout'", table)
        filter_edit.setText("")
    snapshot.add("status after filters", untappd_tab.status_label.text())
    snapshot.assert_matches()


def test_runkeeper_tab_loads_activities_and_map(window, make_snapshot, monkeypatch, tmp_path) -> None:
    zip_path = tmp_path / "runkeeper-export.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.write(FIXTURES / "runkeeper" / "activity.gpx", "activity.gpx")
        archive.writestr("evening.gpx", SECOND_GPX)
        archive.write(FIXTURES / "runkeeper" / "measurements.csv", "measurements.csv")
        archive.write(FIXTURES / "runkeeper" / "photos.csv", "photos.csv")
    runkeeper_tab = tab(window, "Runkeeper")
    snapshot = make_snapshot("runkeeper", {str(tmp_path): "<TMP>"})

    class FakeWebView(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.html = ""
            self.base_url = None
            self.zoom = 1.0
            self.loadFinished = SimpleNamespace(connect=lambda _slot: None)

        def setZoomFactor(self, zoom: float) -> None:
            self.zoom = zoom

        def setHtml(self, html: str, base_url=None) -> None:
            self.html = html
            self.base_url = base_url

    monkeypatch.setattr(module_of(runkeeper_tab), "QWebEngineView", FakeWebView)

    sources.save_source_path("runkeeper", str(zip_path))
    runkeeper_tab.load_export()
    snapshot.add("status", runkeeper_tab.status_label.text())
    snapshot.add_table("table", runkeeper_tab.table)
    for row, text in enumerate(each_row_detail(runkeeper_tab.table, runkeeper_tab.detail_text)):
        snapshot.add(f"detail {row}", text)
    runkeeper_tab.filter_edit.setText("evening")
    snapshot.add("filtered status", runkeeper_tab.status_label.text())
    snapshot.add_table("filtered table", runkeeper_tab.table)

    runkeeper_tab.table.selectRow(0)
    assert runkeeper_tab.show_map_button.isEnabled()
    runkeeper_tab.show_map()
    view = runkeeper_tab.map_view
    assert isinstance(view, FakeWebView)
    assert view.base_url.toString() == "https://carto.com/"
    assert "basemaps.cartocdn.com" in view.html
    assert "tile.openstreetmap.org" not in view.html
    assert "?key=" not in view.html
    assert not runkeeper_tab.map_hint.isHidden()
    snapshot.add("map html", view.html)
    snapshot.assert_matches()

    common.save_map_tile_key("key with/odd&chars")
    runkeeper_tab.show_map()
    assert (
        '"https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png?key=key%20with%2Fodd%26chars"'
        in view.html
    )
    assert runkeeper_tab.map_hint.isHidden()

    window.step_text_scale(20)
    assert view.zoom == 1.2
    assert view.minimumHeight() == 384
    common.app_settings().setValue(sources.MAP_ZOOM_SETTING, False)
    window.refresh_look()
    assert view.zoom == 1.0

    nord = next(theme for theme in window.themes.themes() if theme.name == "Nord")
    window.themes.choose(nord)
    try:
        assert "/dark_all/" in view.html
        window.themes.choose(None)
        assert "/light_all/" in view.html
        runkeeper_tab.clear_map()
        window.themes.choose(nord)
        assert "leaflet" not in view.html
    finally:
        window.themes.choose(None)


def test_trakt_tab_loads_all_views(window, make_snapshot) -> None:
    trakt_tab = tab(window, "Trakt")
    snapshot = make_snapshot("trakt")

    sources.save_source_path("trakt", str(FIXTURES / "trakt"))
    trakt_tab.load_export()
    views = (trakt_tab.history, trakt_tab.movies, trakt_tab.shows, trakt_tab.lists)
    for view in views:
        snapshot.add(f"{view.name} status", view.status_label.text())
        snapshot.add_table(f"{view.name} table", view.table)
        for row, text in enumerate(each_row_detail(view.table, view.detail_text)):
            snapshot.add(f"{view.name} detail {row}", text)
    for view in views:
        view.filter_edit.setText("example")
        snapshot.add(f"{view.name} filtered 'example' status", view.status_label.text())
        snapshot.add_table(f"{view.name} filtered 'example'", view.table)
    snapshot.assert_matches()

    # A new timezone changes the loaded dates and keeps the filter.
    trakt_tab.history.filter_edit.setText("pilot")
    sources.save_source_timezone("trakt", "UTC")
    window.refresh_sources()
    assert trakt_tab.history.status_label.text() == "2/8"
    assert trakt_tab.history.proxy.index(0, 0).data() == "2026-03-01 23:30"
    assert "Watched: 2026-03-01 23:30" in trakt_tab.history.detail_text.toPlainText()


def choose(combo, text: str) -> None:
    """Pick an entry like a user, who also triggers ``activated``."""
    index = combo.findText(text)
    assert index >= 0, [combo.itemText(i) for i in range(combo.count())]
    combo.setCurrentIndex(index)
    combo.activated.emit(index)


def chips(widget) -> list[Chip]:
    """Return the chips in layout order; replaced ones wait for deletion and are hidden."""
    return [chip for chip in widget.findChildren(Chip) if not chip.isHidden()]


def game_details(details) -> str:
    """Return a game's details as text: the heading's HTML, then the titles and chips."""
    lines = [details.heading.text()]
    for row in range(details.rows.rowCount()):
        cell = details.rows.itemAtPosition(row, 0)
        if cell is not None:
            names = [
                f"({chip.label})" if not chip.isEnabled() else chip.label
                for chip in chips(details.rows.itemAtPosition(row, 1).widget())
            ]
            lines.append(f"{cell.widget().text()}: {' | '.join(names)}")
    return "\n".join(lines)


@pytest.fixture
def steam_tab(window):
    widget = tab(window, "Steam")
    sources.save_source_path("steam", str(FIXTURES / "steam" / "library.csv"))
    widget.load_export()
    return widget


def test_steam_tab_loads_and_filters_games(steam_tab, make_snapshot) -> None:
    games = steam_tab.games
    snapshot = make_snapshot("steam")
    snapshot.add("status", games.status_label.text())
    snapshot.add_table("table", games.table)
    for row in range(games.proxy.rowCount()):
        games.table.selectRow(row)
        snapshot.add(f"detail {row}", game_details(steam_tab.details))
    for group, picker in steam_tab.pickers.items():
        names = [picker.itemText(index) for index in range(picker.count())]
        snapshot.add(f"{group} choices", "\n".join(names))
    choose(steam_tab.played, "Not played")
    snapshot.add_table("not played", games.table)
    games.filter_edit.setText("quest")
    snapshot.add("not played 'quest' status", games.status_label.text())
    snapshot.add_table("not played 'quest'", games.table)
    snapshot.assert_matches()


def test_steam_detail_chips_toggle_filters(steam_tab) -> None:
    status = steam_tab.games.status_label
    details = steam_tab.details
    assert steam_tab.active_filters.isHidden()

    # The selected game, Example Quest, stays selected because it matches its own chips.
    details.chips[("languages", "swedish")].click()
    details.chips[("metascore", 81)].click()
    assert status.text() == "1/4"
    assert [chip.label for chip in chips(steam_tab.active_filters)] == [
        "swedish  ✕", "Metascore ≥ 81  ✕", "Clear all",
    ]
    assert details.chips[("metascore", 81)].isChecked()

    details.chips[("languages", "swedish")].click()
    chips(steam_tab.active_filters)[0].click()
    assert (status.text(), steam_tab.filters) == ("4/4", [])
    assert steam_tab.active_filters.isHidden()
    assert not any(chip.isChecked() for chip in details.chips.values())


def test_steam_details_reuse_their_rows(steam_tab) -> None:
    table = steam_tab.games.table
    for _ in range(5):
        for row in range(4):
            table.selectRow(row)
    # Scores and at most the six groups; Qt counts one row for an empty grid.
    assert steam_tab.details.rows.rowCount() <= 8


def test_steam_chips_wrap_without_being_cut_off(window, steam_tab) -> None:
    window.resize(1100, 800)
    window.tabs.setCurrentWidget(steam_tab)
    window.show()
    QApplication.processEvents()
    game = replace(steam_tab.library.games[0], tags=tuple(f"example tag {n}" for n in range(40)))
    steam_tab.details.show_details(game)  # without running the event loop, so no flicker
    tags = [steam_tab.details.chips[("tags", name)] for name in game.tags]
    assert len({chip.y() for chip in tags}) > 1
    for chip in steam_tab.details.chips.values():
        assert chip.parentWidget().rect().contains(chip.geometry())


def test_steam_score_filter_is_a_minimum_and_there_is_one_per_score(steam_tab) -> None:
    status = steam_tab.games.status_label
    steam_tab.add_filter(("userscore", 75))
    assert status.text() == "2/4"
    steam_tab.add_filter(("userscore", 55))
    assert (status.text(), steam_tab.filters) == ("3/4", [("userscore", 55)])


def test_steam_pickers_add_filters_and_an_empty_result_recovers(steam_tab) -> None:
    status = steam_tab.games.status_label
    choose(steam_tab.pickers["tags"], "co-op (1)")
    assert steam_tab.pickers["tags"].currentText() == "Tag…"
    assert status.text() == "1/4"
    assert "Sample Puzzler, Deluxe" in steam_tab.details.heading.text()
    # The same name as a feature is another filter.
    assert steam_tab.details.chips[("tags", "co-op")].isChecked()
    assert not steam_tab.details.chips[("features", "co-op")].isChecked()

    choose(steam_tab.pickers["platforms"], "macOS (1)")
    assert status.text() == "0/4"
    assert steam_tab.details.heading.text() == ""
    chips(steam_tab.active_filters)[-1].click()
    assert status.text() == "4/4"
    assert steam_tab.details.heading.text()


@pytest.mark.parametrize("key", ["Up", "Down", "Home", "End", "PageUp", "PageDown", "A"])
def test_steam_picker_keys_open_the_list_instead_of_filtering(window, steam_tab, key) -> None:
    window.show()
    window.tabs.setCurrentWidget(steam_tab)
    picker = steam_tab.pickers["tags"]
    QTest.keyClick(picker, getattr(Qt, f"Key_{key}"))
    assert picker.view().isVisible()
    assert steam_tab.filters == []
    picker.hidePopup()


def test_steam_details_follow_the_detail_text_size(steam_tab) -> None:
    def chip():
        return steam_tab.details.chips[("tags", "action")]

    before = chip().sizeHint().height()
    family = chip().font().family()
    try:
        apply_appearance(AppearanceSettings(detail_family="Monospace", detail_point_size=30))
        assert (chip().font().pointSize(), chip().font().family()) == (30, family)
        assert chip().sizeHint().height() > before
        steam_tab.details.show_details(steam_tab.library.games[0])  # new chips too
        assert chip().font().pointSize() == 30
    finally:
        apply_appearance(AppearanceSettings())


@pytest.mark.parametrize("theme_first", [True, False])
def test_steam_details_follow_the_detail_text_size_with_a_theme(
    window, steam_tab, theme_first
) -> None:
    def sizes() -> set[int]:
        details = steam_tab.details
        labels = [label for label in details.widget().findChildren(QLabel) if label.text()]
        assert labels and details.chips
        return {widget.font().pointSize() for widget in (*labels, *details.chips.values())}

    window.show()
    window.tabs.setCurrentWidget(steam_tab)
    steps = [
        lambda: window.themes.choose(window.themes.themes()[0]),
        lambda: apply_appearance(AppearanceSettings(detail_point_size=20)),
    ]
    # Choosing a theme applies the saved settings again.
    save_appearance(AppearanceSettings(detail_point_size=20))
    try:
        for step in steps if theme_first else reversed(steps):
            step()
            QApplication.processEvents()
        assert sizes() == {20}
        steam_tab.details.show_details(steam_tab.library.games[0])
        QApplication.processEvents()
        assert sizes() == {20}
        apply_appearance(AppearanceSettings(detail_point_size=14))
        QApplication.processEvents()
        assert sizes() == {14}
    finally:
        window.themes.choose(None)
        save_appearance(AppearanceSettings())
        apply_appearance(AppearanceSettings())


def test_steam_details_scroll_sideways_only_when_a_chip_is_too_wide(window, steam_tab) -> None:
    window.resize(1000, 700)
    window.show()
    window.tabs.setCurrentWidget(steam_tab)
    QApplication.processEvents()
    bar = steam_tab.details.horizontalScrollBar()
    assert bar.maximum() == 0
    try:
        apply_appearance(AppearanceSettings(detail_point_size=72))
        QApplication.processEvents()
        page = steam_tab.details.widget()
        assert bar.isVisible()
        assert bar.maximum() == page.width() - steam_tab.details.viewport().width()
    finally:
        apply_appearance(AppearanceSettings())


def test_steam_tab_keeps_filters_that_still_exist_after_a_reload(steam_tab, tmp_path) -> None:
    choose(steam_tab.pickers["tags"], "action (1)")
    choose(steam_tab.pickers["platforms"], "Linux (1)")

    path = tmp_path / "library.csv"
    path.write_text("game,id,win,english,action\nOne,1,x,x,x\nTwo,2,x,x,\n", encoding="utf-8")
    sources.save_source_path("steam", str(path))
    steam_tab.load_export()
    assert steam_tab.filters == [("tags", "action")]
    assert steam_tab.games.status_label.text() == "1/2"
    assert ">One<" in steam_tab.details.heading.text()


@pytest.mark.parametrize(
    ("key", "title", "load"),
    [
        ("messenger", "Messenger", "load_chat"),
        ("google_mail", "Google Mail", "load_mail"),
        ("untappd", "Untappd", "load_export"),
        ("runkeeper", "Runkeeper", "load_export"),
        ("trakt", "Trakt", "load_export"),
        ("steam", "Steam", "load_export"),
    ],
)
def test_loading_a_missing_path_shows_an_error(window, monkeypatch, tmp_path, key, title, load) -> None:
    """A missing input file must show a dialog, not exit the app (loaders raise SystemExit)."""

    errors: list[str] = []
    for kind in ("critical", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda _parent, _title, text, *a, **k: errors.append(text))
    widget = tab(window, title)
    missing = tmp_path / "missing-export"
    sources.save_source_path(key, str(missing))
    getattr(widget, load)()
    assert len(errors) == 1
    assert str(missing) in errors[0]
