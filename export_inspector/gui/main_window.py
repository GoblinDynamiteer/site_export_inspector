"""The main window: one tab per export source, plus the File/Tools menus and shortcuts."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gui.appearance import (
    TEXT_SCALE_DEFAULT,
    TEXT_SCALE_MAX,
    TEXT_SCALE_MIN,
    TEXT_SCALE_STEP,
    apply_appearance,
    load_appearance,
    save_appearance,
)
from export_inspector.gui.mail.tab import GoogleMailTab
from export_inspector.gui.messenger.tab import MessengerTab
from export_inspector.gui.runkeeper.tab import RunkeeperTab
from export_inspector.gui.settings_dialog import SettingsDialog
from export_inspector.gui.sources import SOURCES, is_enabled
from export_inspector.gui.untappd.tab import UntappdTab

TAB_CLASSES = {
    "messenger": MessengerTab,
    "google_mail": GoogleMailTab,
    "untappd": UntappdTab,
    "runkeeper": RunkeeperTab,
}


class MainWindow(QMainWindow):
    """Top-level window with one tab per export source that is turned on, the File (Settings, Quit), Tools (Gmail → Convert mbox) and About menus, and the
    Ctrl++ / Ctrl+- / Ctrl+0 text scale shortcuts."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Export Inspector")
        self.resize(1400, 920)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        # Created when first turned on, and kept with their data when turned off.
        self.source_tabs: dict[str, QWidget] = {}
        self.stack = QStackedWidget()
        self.stack.addWidget(self.tabs)
        self.stack.addWidget(self.build_empty_page())
        self.setCentralWidget(self.stack)

        file_menu = self.menuBar().addMenu("File")
        settings_action = QAction("Settings…", self)
        settings_action.setShortcut("Ctrl+,")
        settings_action.triggered.connect(lambda: self.show_settings())
        file_menu.addAction(settings_action)
        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(QApplication.quit)
        file_menu.addAction(quit_action)

        self.tools_menu = self.menuBar().addMenu("Tools")
        gmail_menu = self.tools_menu.addMenu("Gmail")
        convert_mbox_action = QAction("Convert mbox", self)
        convert_mbox_action.triggered.connect(
            lambda: self.source_tabs["google_mail"].open_convert_widget()
        )
        gmail_menu.addAction(convert_mbox_action)

        about = QAction("About", self)
        about.triggered.connect(self.show_about)
        self.menuBar().addAction(about)

        for shortcuts, delta in (
            ([QKeySequence(QKeySequence.ZoomIn), QKeySequence("Ctrl+=")], TEXT_SCALE_STEP),
            ([QKeySequence(QKeySequence.ZoomOut)], -TEXT_SCALE_STEP),
            ([QKeySequence("Ctrl+0")], 0),
        ):
            action = QAction(self)
            action.setShortcuts(shortcuts)
            action.triggered.connect(lambda _checked=False, d=delta: self.step_text_scale(d))
            self.addAction(action)

        self.refresh_sources()

    def build_empty_page(self) -> QWidget:
        """Return the page shown when every source is turned off."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        layout.addWidget(QLabel("All sources are turned off."), alignment=Qt.AlignCenter)
        button = QPushButton("Choose sources…")
        button.clicked.connect(lambda: self.show_settings(SOURCES[0].key))
        layout.addWidget(button, alignment=Qt.AlignCenter)
        layout.addStretch(1)
        return page

    def refresh_sources(self) -> None:
        """Show the tabs of the sources that are on, with their saved settings."""
        current = self.tabs.currentWidget()
        position = 0
        for source in SOURCES:
            tab = self.source_tabs.get(source.key)
            index = self.tabs.indexOf(tab) if tab is not None else -1
            if not is_enabled(source.key):
                if index >= 0:
                    self.tabs.removeTab(index)
                continue
            if tab is None:
                tab = TAB_CLASSES[source.key]()
                tab.source_bar.settings_requested.connect(self.show_settings)
                self.source_tabs[source.key] = tab
            else:
                tab.refresh_source()
            if index < 0:
                self.tabs.insertTab(position, tab, source.title)
            position += 1
        if current is not None and self.tabs.indexOf(current) >= 0:
            self.tabs.setCurrentWidget(current)
        self.stack.setCurrentIndex(0 if self.tabs.count() else 1)
        # The Gmail converter is the only tool so far.
        self.tools_menu.menuAction().setVisible(is_enabled("google_mail"))

    def show_settings(self, source_key: str | None = None) -> None:
        """Open the Settings window, on the page of ``source_key`` if given."""
        dialog = SettingsDialog(self, source_key)
        dialog.sources_changed.connect(self.refresh_sources)
        dialog.exec()

    def step_text_scale(self, delta: int) -> None:
        """Change the saved text scale by ``delta`` percent (0 resets it) and apply it."""
        appearance = load_appearance()
        if delta:
            scale = max(TEXT_SCALE_MIN, min(TEXT_SCALE_MAX, appearance.text_scale + delta))
        else:
            scale = TEXT_SCALE_DEFAULT
        appearance = replace(appearance, text_scale=scale)
        save_appearance(appearance)
        apply_appearance(appearance)

    def show_about(self) -> None:
        QMessageBox.information(
            self,
            "About Export Inspector",
            "Unified desktop wrapper around the Messenger, Google Mail, Untappd, and Runkeeper export tools.",
        )
