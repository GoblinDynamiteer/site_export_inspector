"""GUI startup: create the QApplication, apply the saved appearance and show the window."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from export_inspector.gui.appearance import apply_appearance, load_appearance, system_font
from export_inspector.gui.main_window import MainWindow
from export_inspector.gui.source_pages import FirstStartDialog
from export_inspector.gui.sources import is_new_user


def main() -> None:
    """Run the GUI, asking a new user for their sources first.

    Runs until the window closes, then exit the process with Qt's exit code.
    """
    app = QApplication(sys.argv)
    system_font()
    apply_appearance(load_appearance())
    if is_new_user():
        FirstStartDialog().exec()
    window = MainWindow()
    apply_appearance(load_appearance())
    window.show()
    sys.exit(app.exec())
