"""Tests for turning export sources on and off, their settings and the first start screen."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QMessageBox

from export_inspector.gui import app as gui_app
from export_inspector.gui import common, sources
from export_inspector.gui.main_window import MainWindow
from export_inspector.gui.settings_dialog import SettingsDialog
from export_inspector.gui.source_pages import FirstStartDialog
from tests.gui_snapshot import FIXTURES


def titles(window) -> list[str]:
    return [window.tabs.tabText(i) for i in range(window.tabs.count())]


@pytest.fixture
def window(qt_app, message_boxes):
    main_window = MainWindow()
    yield main_window
    main_window.close()
    main_window.deleteLater()


def test_sources_are_on_by_default_and_remembered(qt_app) -> None:
    assert all(sources.is_enabled(source.key) for source in sources.SOURCES)
    sources.save_enabled_sources(["untappd"])
    assert [s.key for s in sources.SOURCES if sources.is_enabled(s.key)] == ["untappd"]


def test_disabled_source_has_no_tab_and_is_not_created(qt_app) -> None:
    sources.save_enabled("runkeeper", False)
    window = MainWindow()
    assert titles(window) == ["Messenger", "Google Mail", "Untappd", "Trakt", "Steam"]
    assert "runkeeper" not in window.source_tabs


def test_toggling_keeps_order_loaded_data_and_current_tab(window) -> None:
    sources.save_source_path("untappd", str(FIXTURES / "untappd" / "checkins_multi.json"))
    untappd_tab = window.source_tabs["untappd"]
    untappd_tab.load_export()
    status = untappd_tab.status_label.text()
    window.tabs.setCurrentWidget(window.source_tabs["runkeeper"])

    sources.save_enabled("untappd", False)
    sources.save_enabled("google_mail", False)
    window.refresh_sources()
    assert titles(window) == ["Messenger", "Runkeeper", "Trakt", "Steam"]
    assert window.tabs.currentWidget() is window.source_tabs["runkeeper"]

    sources.save_enabled_sources(source.key for source in sources.SOURCES)
    window.refresh_sources()
    assert titles(window) == ["Messenger", "Google Mail", "Untappd", "Runkeeper", "Trakt", "Steam"]
    assert window.source_tabs["untappd"] is untappd_tab
    assert untappd_tab.status_label.text() == status != "0/0"


def test_all_sources_off_shows_the_empty_page(window) -> None:
    sources.save_enabled_sources([])
    window.refresh_sources()
    assert window.stack.currentIndex() == 1
    sources.save_enabled("messenger", True)
    window.refresh_sources()
    assert window.stack.currentIndex() == 0


def test_settings_dialog_saves_source_settings(window) -> None:
    dialog = SettingsDialog(window, "google_mail")
    dialog.sources_changed.connect(window.refresh_sources)
    page = dialog.source_pages["google_mail"]
    assert dialog.categories.currentItem().text() == "Google Mail"
    assert dialog.preview_box.isHidden()

    page.path.setText("/data/mail.sqlite")
    page.timezone.setCurrentText("UTC")
    page.index_file.setText("/data/index.sqlite")
    page.index_max_body.setValue(5000)
    assert sources.source_path("google_mail") == ""

    dialog.apply()
    assert sources.source_path("google_mail") == "/data/mail.sqlite"
    assert sources.source_timezone("google_mail") == "UTC"
    assert sources.source_timezone("runkeeper") == common.DEFAULT_TIMEZONE
    assert common.settings_text("google_mail/index_output") == "/data/index.sqlite"
    assert sources.index_max_body() == 5000
    bar = window.source_tabs["google_mail"].source_bar
    assert bar.label.text() == "/data/mail.sqlite · UTC"

    page.path.setText("")
    dialog.apply()
    assert sources.source_path("google_mail") == ""


def test_list_checkbox_and_page_checkbox_follow_each_other(window) -> None:
    dialog = SettingsDialog(window)
    dialog.sources_changed.connect(window.refresh_sources)
    item = next(
        dialog.categories.item(i)
        for i in range(dialog.categories.count())
        if dialog.categories.item(i).text() == "Untappd"
    )
    page = dialog.source_pages["untappd"]

    item.setCheckState(Qt.Unchecked)
    assert not page.enabled.isChecked()
    assert not page.fields.isEnabled()
    assert dialog.categories.currentItem() is item
    page.enabled.setChecked(True)
    assert item.checkState() == Qt.Checked

    page.enabled.setChecked(False)
    assert "Untappd" in titles(window)
    dialog.apply()
    assert titles(window) == ["Messenger", "Google Mail", "Runkeeper", "Trakt", "Steam"]


def test_unknown_timezone_is_refused(window, monkeypatch) -> None:
    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: warnings.append(text))
    dialog = SettingsDialog(window)
    dialog.source_pages["messenger"].path.setText("/data/messenger")
    dialog.source_pages["runkeeper"].timezone.setCurrentText("Mars/Base")
    assert dialog.apply() is False
    assert warnings == ["Unknown timezone: Mars/Base"]
    assert dialog.categories.currentItem().text() == "Runkeeper"
    assert sources.source_path("messenger") == ""


def test_unusable_saved_timezone_falls_back(qt_app) -> None:
    sources.save_source_timezone("messenger", "Mars/Base")
    assert sources.source_timezone("messenger") == common.DEFAULT_TIMEZONE


def test_timezone_change_updates_loaded_messages(window) -> None:
    sources.save_source_path("messenger", str(FIXTURES / "messenger"))
    messenger = window.source_tabs["messenger"]
    messenger.load_chat()
    before = messenger.viewer.toPlainText()
    sources.save_source_timezone("messenger", "Asia/Tokyo")
    window.refresh_sources()
    assert before and messenger.viewer.toPlainText() != before


def test_threads_load_from_the_loaded_path_after_the_setting_changes(window) -> None:
    sources.save_source_path("messenger", str(FIXTURES / "messenger"))
    messenger = window.source_tabs["messenger"]
    messenger.load_chat()
    sources.save_source_path("messenger", "/data/elsewhere")
    window.refresh_sources()
    messenger.select_thread(0)
    assert messenger.messages


def test_index_dialog_proposes_the_saved_file(qt_app, tmp_path) -> None:
    assert sources.index_output_start() == "gmail_index.sqlite"
    common.remember_text(sources.INDEX_OUTPUT_SETTING, str(tmp_path / "mail.sqlite"))
    assert sources.index_output_start() == str(tmp_path / "mail.sqlite")


def test_first_start_saves_the_choice(qt_app) -> None:
    dialog = FirstStartDialog()
    assert not dialog.continue_button.isEnabled()
    dialog.checkboxes["runkeeper"].setChecked(True)
    assert dialog.continue_button.isEnabled()
    assert sources.is_new_user()
    dialog.accept()
    assert not sources.is_new_user()
    window = MainWindow()
    assert titles(window) == ["Runkeeper"]


@pytest.mark.parametrize(("saved", "asked"), [({}, 1), ({"untappd/input_path": "/data/x.json"}, 0)])
def test_only_new_users_get_the_first_start_screen(qt_app, monkeypatch, saved, asked) -> None:
    for key, value in saved.items():
        common.remember_text(key, value)
    shown: list[int] = []
    monkeypatch.setattr(gui_app, "QApplication", lambda _argv: qt_app)
    monkeypatch.setattr(qt_app, "exec", lambda: 0, raising=False)
    monkeypatch.setattr(FirstStartDialog, "exec", lambda _self: shown.append(1))
    with pytest.raises(SystemExit):
        gui_app.main()
    assert len(shown) == asked


def test_convert_button_saves_closes_and_opens_the_converter(window, monkeypatch) -> None:
    def click_convert(dialog) -> int:
        page = dialog.source_pages["google_mail"]
        page.path.setText("/data/mail.mbox")
        page.convert_button.click()
        return dialog.result()

    monkeypatch.setattr(SettingsDialog, "exec", click_convert)
    window.show_settings("google_mail")
    assert sources.source_path("google_mail") == "/data/mail.mbox"
    converter = window.source_tabs["google_mail"].convert_widget
    assert converter.isVisible()
    assert converter.path_edit.text() == "/data/mail.mbox"


def test_convert_button_stays_open_on_an_unknown_timezone(window, monkeypatch) -> None:
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: None)
    dialog = SettingsDialog(window, "google_mail")
    page = dialog.source_pages["google_mail"]
    page.timezone.setCurrentText("Mars/Base")
    page.convert_button.click()
    assert dialog.result() != SettingsDialog.Accepted
    page.timezone.setCurrentText("UTC")
    dialog.accept()
    assert not dialog.convert_mbox


def test_forgetting_paths_waits_for_apply(window) -> None:
    sources.save_source_path("untappd", "/data/checkins.json")
    sources.save_source_timezone("runkeeper", "UTC")
    common.remember_text(sources.INDEX_OUTPUT_SETTING, "/data/index.sqlite")
    common.remember_text(sources.CONVERT_MBOX_SETTING, "/data/mail.mbox")
    dialog = SettingsDialog(window)
    dialog.forget_paths()
    assert sources.source_path("untappd") == "/data/checkins.json"

    dialog.apply()
    assert sources.source_path("untappd") == ""
    assert common.settings_text(sources.INDEX_OUTPUT_SETTING) == ""
    assert common.settings_text(sources.CONVERT_MBOX_SETTING) == ""
    assert sources.source_timezone("runkeeper") == "UTC"


def test_theme_is_remembered_and_keeps_the_text_size(window, qt_app) -> None:
    window.show()
    window.step_text_scale(50)
    qt_app.processEvents()
    size = qt_app.font().pointSizeF()
    theme = window.themes.themes()[0]
    window.themes.choose(theme)
    try:
        qt_app.processEvents()
        assert window.tabs.font().pointSizeF() == size
        window.step_text_scale(50)
        qt_app.processEvents()
        assert window.tabs.font().pointSizeF() == qt_app.font().pointSizeF() > size
        window.themes.choose(None)
        common.app_settings().setValue("theme", theme.id)
        again = MainWindow()
        assert again.themes.current == theme
        again.themes.choose(None)
    finally:
        window.themes.choose(None)


def test_theme_picker_opens_on_top_of_the_modal_settings(window, qt_app, monkeypatch) -> None:
    theme = window.themes.themes()[0]
    seen: list[str] = []

    def use_dialog(dialog) -> int:
        dialog.setModal(True)
        dialog.show()
        seen.append(dialog.theme_name.text())
        dialog.theme_button.click()
        picker = next(w for w in qt_app.topLevelWidgets() if w.isVisible() and w.parentWidget() is dialog)
        assert qt_app.activeModalWidget() is dialog
        picker.close()
        window.themes.choose(theme)
        seen.append(dialog.theme_name.text())
        dialog.reject()
        return 0

    monkeypatch.setattr(SettingsDialog, "exec", use_dialog)
    try:
        window.show_settings()
        window.themes.choose(None)
        qt_app.sendPostedEvents(None, QEvent.DeferredDelete)
        window.show_settings()
    finally:
        window.themes.choose(None)
    assert seen == ["System", theme.name] * 2


def test_repeated_trakt_plays_are_hidden_as_set_in_settings(window, tmp_path) -> None:
    movie = {"title": "Example Heist", "year": 2015, "ids": {"trakt": 11}}
    plays = [
        {"id": n, "type": "movie", "action": "watch", "movie": movie, "watched_at": f"2026-01-01T{t}:00.000Z"}
        for n, t in enumerate(("10:00", "10:45", "14:00"))
    ]
    (tmp_path / "watched-history-1.json").write_text(json.dumps(plays), encoding="utf-8")
    sources.save_source_path("trakt", str(tmp_path))
    trakt_tab = window.source_tabs["trakt"]
    trakt_tab.load_export()
    status = trakt_tab.history.status_label
    assert status.text() == "2/2"

    dialog = SettingsDialog(window)
    dialog.sources_changed.connect(window.refresh_sources)
    page = dialog.source_pages["trakt"]
    assert page.merge_repeats.isChecked()
    assert (page.merge_hours.value(), page.merge_hours.isEnabled()) == (3, True)
    page.merge_hours.setValue(5)
    dialog.apply()
    assert status.text() == "1/1"

    page.merge_repeats.setChecked(False)
    assert not page.merge_hours.isEnabled()
    dialog.apply()
    assert status.text() == "3/3"
    # The hours are remembered while it is off.
    page = SettingsDialog(window).source_pages["trakt"]
    assert not page.merge_repeats.isChecked()
    assert (page.merge_hours.value(), page.merge_hours.isEnabled()) == (5, False)
