"""The export sources: which ones are on, where their data is, and the bar each tab shows.

The settings live in ``QSettings`` under ``<source key>/…`` and are edited in
File > Settings. Tabs only read them. Imports nothing from the GUI except ``common``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from export_inspector.gmail.sqlite_index import DEFAULT_MAX_BODY_CHARS
from export_inspector.gui.common import (
    DEFAULT_TIMEZONE,
    app_settings,
    dialog_start_path,
    settings_text,
)
from export_inspector.trakt.repeats import DEFAULT_MERGE_HOURS

INDEX_OUTPUT_SETTING = "google_mail/index_output"
INDEX_MAX_BODY_SETTING = "google_mail/index_max_body"
CONVERT_MBOX_SETTING = "google_mail/convert_mbox_path"
MAP_ZOOM_SETTING = "runkeeper/map_follows_text_size"
INDEX_MAX_BODY_RANGE = (1000, 1_000_000)
MERGE_REPEATS_SETTING = "trakt/merge_repeats"
MERGE_HOURS_SETTING = "trakt/merge_hours"
MERGE_HOURS_RANGE = (1, 48)
POSTERS_SETTING = "steam/download_posters"


@dataclass(frozen=True)
class Source:
    """One export source: its settings key, tab title and how to pick its input."""

    key: str
    title: str
    description: str
    path_hint: str
    file_button: str
    file_filter: str
    folder_button: str = ""
    has_timezone: bool = True


SOURCES = (
    Source(
        "messenger",
        "Messenger",
        "Facebook Messenger chats, as JSON",
        "JSON file or folder with message_*.json files",
        "Browse File…",
        "JSON Files (*.json)",
        "Browse Folder…",
    ),
    Source(
        "google_mail",
        "Google Mail",
        "Gmail from Google Takeout, as mbox or SQLite",
        "Mailbox .mbox or SQLite index",
        "Browse…",
        "Mailbox files (*.mbox *.sqlite *.db *.sqlite3);;All files (*)",
    ),
    Source(
        "untappd",
        "Untappd",
        "Beer check-ins, as JSON",
        "Untappd export JSON",
        "Browse…",
        "JSON Files (*.json)",
        has_timezone=False,
    ),
    Source(
        "runkeeper",
        "Runkeeper",
        "Activities and routes, as ZIP",
        "Runkeeper ZIP export or folder of ZIPs",
        "Browse ZIP…",
        "ZIP Files (*.zip)",
        "Browse Folder…",
    ),
    Source(
        "trakt",
        "Trakt",
        "Watched movies and shows, as ZIP",
        "Trakt ZIP export or its extracted folder",
        "Browse ZIP…",
        "ZIP Files (*.zip)",
        "Browse Folder…",
    ),
    Source(
        "steam",
        "Steam",
        "Games and hours, as CSV",
        "Steam library CSV",
        "Browse…",
        "CSV Files (*.csv)",
        has_timezone=False,
    ),
)


def save_or_clear(key: str, value: str) -> None:
    """Save ``value`` stripped under ``key``; a blank value removes the setting."""
    value = value.strip()
    if value:
        app_settings().setValue(key, value)
    else:
        app_settings().remove(key)


def is_enabled(key: str) -> bool:
    """Return whether the source has a tab. Sources are on until turned off."""
    return bool(app_settings().value(f"{key}/enabled", True, type=bool))


def save_enabled(key: str, enabled: bool) -> None:
    """Turn a source on or off; its other settings are kept."""
    app_settings().setValue(f"{key}/enabled", enabled)


def save_enabled_sources(keys: Iterable[str]) -> None:
    """Turn on exactly the sources in ``keys`` and turn the others off."""
    chosen = set(keys)
    for source in SOURCES:
        save_enabled(source.key, source.key in chosen)


def source_path(key: str) -> str:
    """Return the saved input path of a source, or ""."""
    return settings_text(f"{key}/input_path").strip()


def save_source_path(key: str, path: str) -> None:
    """Save the input path of a source; a blank path removes it."""
    save_or_clear(f"{key}/input_path", path)


def is_valid_timezone(name: str) -> bool:
    """Return whether ``name`` is a timezone Python can load, such as Europe/Stockholm."""
    try:
        ZoneInfo(name)
    except Exception:  # ZoneInfoNotFoundError, ValueError or OSError, depending on the name
        return False
    return True


def source_timezone(key: str) -> str:
    """Return the timezone of a source; the default if none, or an unusable one, is saved."""
    name = settings_text(f"{key}/timezone").strip()
    return name if name and is_valid_timezone(name) else DEFAULT_TIMEZONE


def save_source_timezone(key: str, name: str) -> None:
    """Save the timezone of a source; a blank name goes back to the default."""
    save_or_clear(f"{key}/timezone", name)


def map_follows_text_size() -> bool:
    """Return whether the Runkeeper map zooms with the text size (the default)."""
    return bool(app_settings().value(MAP_ZOOM_SETTING, True, type=bool))


def merges_repeats() -> bool:
    """Return whether Trakt plays that were logged again soon after are hidden (the default)."""
    return bool(app_settings().value(MERGE_REPEATS_SETTING, True, type=bool))


def merge_hours() -> int:
    """Return within how many hours a Trakt play counts as logged again, also while that is off."""
    low, high = MERGE_HOURS_RANGE
    try:
        value = int(settings_text(MERGE_HOURS_SETTING, str(DEFAULT_MERGE_HOURS)))
    except ValueError:
        return DEFAULT_MERGE_HOURS
    return max(low, min(high, value))


def downloads_posters() -> bool:
    """Return whether the Steam tab may download posters. Off until turned on, as it tells
    Steam's servers which games are shown."""
    return bool(app_settings().value(POSTERS_SETTING, False, type=bool))


def index_max_body() -> int:
    """Return how many body characters per mail a new Gmail index stores."""
    low, high = INDEX_MAX_BODY_RANGE
    try:
        value = int(settings_text(INDEX_MAX_BODY_SETTING, str(DEFAULT_MAX_BODY_CHARS)))
    except ValueError:
        return DEFAULT_MAX_BODY_CHARS
    return max(low, min(high, value))


def index_output_start() -> str:
    """Return what the "Save SQLite index" dialog proposes: the saved file if its folder exists."""
    saved = settings_text(INDEX_OUTPUT_SETTING).strip()
    if saved:
        path = Path(saved).expanduser()
        if path.parent.exists() and not path.is_dir():
            return str(path)
    return dialog_start_path(INDEX_OUTPUT_SETTING, "gmail_index.sqlite")


def is_new_user() -> bool:
    """Return whether the app has no saved settings at all, so the first start screen fits."""
    settings = app_settings()
    settings.setFallbacksEnabled(False)
    return not settings.allKeys()


class ElidedLabel(QLabel):
    """One-line label that shortens long text in the middle instead of widening the window."""

    def __init__(self) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        text = self.fontMetrics().elidedText(self.text(), Qt.ElideMiddle, self.width())
        painter.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, text)


class SourceBar(QWidget):
    """The line on top of a tab: the source's path and timezone, Source settings… and Load."""

    settings_requested = Signal(str)
    load_requested = Signal()

    def __init__(self, key: str) -> None:
        super().__init__()
        self.source = next(source for source in SOURCES if source.key == key)
        self.label = ElidedLabel()
        self.label.setTextFormat(Qt.PlainText)
        settings_button = QPushButton("Source settings…")
        settings_button.clicked.connect(lambda: self.settings_requested.emit(key))
        self.load_button = QPushButton("Load")
        self.load_button.clicked.connect(lambda: self.load_requested.emit())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label, 1)
        layout.addWidget(settings_button)
        layout.addWidget(self.load_button)
        self.refresh()

    def refresh(self) -> None:
        """Show the saved path and timezone."""
        path = source_path(self.source.key)
        text = path or "No path set. Add one in Source settings…"
        if path and self.source.has_timezone:
            text += f" · {source_timezone(self.source.key)}"
        self.label.setText(text)
        self.label.setToolTip(path)
