"""The Steam tab: load a library CSV, filter the games and show their details."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gui.chips import Chip, FlowLayout, clear_layout
from export_inspector.gui.common import app_settings, settings_text
from export_inspector.gui.sources import SourceBar, downloads_posters, source_path
from export_inspector.gui.steam.details import Filter, GameDetails
from export_inspector.gui.steam.posters import PosterPage, PosterStore
from export_inspector.gui.table_view import Row, TableView
from export_inspector.steam.formatting import (
    SCORE_TITLES,
    format_flag,
    format_hours,
    format_number,
)
from export_inspector.steam.loader import load_library
from export_inspector.steam.models import GROUPS, Game, Library
from export_inspector.steam.search import search_games

HEADERS = [
    "Game", "Hours", "Released", "Metascore", "User score", "SteamDB rating", "Reviews",
]
FLAG_PICKERS = {
    "platforms": "Platform…",
    "features": "Feature…",
    "languages": "Language…",
    "tags": "Tag…",
}
VIEW_SETTING = "steam/view"
LIST_KEYS = (
    Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown,
)


def compact(combo: QComboBox) -> QComboBox:
    """Keep a long name from making the combo box, and so the window, wider."""
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(12)
    combo.setMaxVisibleItems(25)
    return combo


class FlagPicker(QComboBox):
    """Adds a filter for the chosen name, then shows its title again."""

    picked = Signal(object)

    def __init__(self, group: str) -> None:
        super().__init__()
        self.group = group
        compact(self)
        self.set_names({})
        self.activated.connect(self.pick)

    def set_names(self, counts: dict[str, int]) -> None:
        """List the names with their number of games."""
        self.clear()
        self.addItem(FLAG_PICKERS[self.group])
        for name, count in sorted(counts.items()):
            self.addItem(f"{format_flag(self.group, name)} ({count})", name)

    def pick(self, index: int) -> None:
        name = self.itemData(index)
        self.setCurrentIndex(0)
        if name:
            self.picked.emit((self.group, name))

    def wheelEvent(self, event) -> None:
        event.ignore()  # Scrolling past would add filters.

    def keyPressEvent(self, event) -> None:
        # Likewise for keys that change a closed combo box: open the list first.
        if event.key() in LIST_KEYS or event.text().strip():
            self.showPopup()
        else:
            super().keyPressEvent(event)


class ActiveFilters(QWidget):
    """The filters that are on, as chips that remove them. Hidden when there are none."""

    removed = Signal(object)
    cleared = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.flow = FlowLayout(self)
        self.show_filters([])

    def show_filters(self, filters: list[Filter]) -> None:
        clear_layout(self.flow)
        for item in filters:
            chip = Chip(f"{filter_text(item)}  ✕", True)
            chip.setToolTip("Remove this filter")
            chip.clicked.connect(lambda _checked, chosen=item: self.removed.emit(chosen))
            self.flow.addWidget(chip)
        if len(filters) > 1:
            clear = Chip("Clear all")
            clear.clicked.connect(lambda: self.cleared.emit())
            self.flow.addWidget(clear)
        self.setVisible(bool(filters))


def filter_text(item: Filter) -> str:
    field, value = item
    if field in SCORE_TITLES:
        return f"{SCORE_TITLES[field]} ≥ {value}"
    return format_flag(field, value)


def number_cell(value: int | None) -> tuple[str, object]:
    return format_number(value), -1 if value is None else value


def game_row(game: Game) -> Row:
    return Row(
        [
            (game.name, game.name.lower()),
            (format_hours(game.hours), game.hours or 0.0),
            (game.release_date or "-", game.release_date),
            number_cell(game.metascore),
            number_cell(game.userscore),
            number_cell(game.sdbrating),
            number_cell(game.userscore_count),
        ],
        game.name,
        lambda: game,
    )


class SteamTab(QWidget):
    """Tab that loads a Steam library CSV and shows the games in a filtered table or poster grid."""

    def __init__(self) -> None:
        super().__init__()
        self.library = Library()
        self.filters: list[Filter] = []
        self.source_bar = SourceBar("steam")
        self.source_bar.load_requested.connect(self.load_export)
        self.posters = PosterStore(self)
        self.details = GameDetails(self.posters)
        self.details.filter_toggled.connect(self.toggle_filter)
        self.games = TableView("Games", HEADERS, 0, 1, True, self.details)

        self.played = compact(QComboBox())
        for text, played in (("All games", None), ("Played", True), ("Not played", False)):
            self.played.addItem(text, played)
        self.played.setToolTip("Not played: the export has no hours for the game")
        self.played.currentIndexChanged.connect(self.apply_filters)
        self.games.add_filter(self.played)
        self.pickers = {group: FlagPicker(group) for group in FLAG_PICKERS}
        for picker in self.pickers.values():
            picker.picked.connect(self.add_filter)
            self.games.add_filter(picker)
        self.active_filters = ActiveFilters()
        self.active_filters.removed.connect(self.toggle_filter)
        self.active_filters.cleared.connect(self.clear_filters)
        self.games.add_filter_row(self.active_filters)

        self.poster_page = PosterPage(
            self.posters, lambda index: self.games.row_at(index).details()
        )
        self.poster_page.settings_requested.connect(
            lambda: self.source_bar.settings_requested.emit("steam")
        )
        self.games.add_view(self.poster_page, self.poster_page.view)
        self.table_button = QPushButton("Table")
        self.posters_button = QPushButton("Posters")
        view_buttons = QButtonGroup(self)
        for button in (self.table_button, self.posters_button):
            button.setCheckable(True)
            view_buttons.addButton(button)
            self.games.add_filter(button)
        saved_view = settings_text(VIEW_SETTING)
        (self.posters_button if saved_view == "posters" else self.table_button).setChecked(True)
        view_buttons.buttonClicked.connect(self.choose_view)
        self.show_view()
        self.refresh_posters()

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)
        root.addWidget(self.source_bar)
        root.addWidget(self.games, 1)

    def refresh_source(self) -> None:
        """Pick up changed source settings; a new path is used at the next Load."""
        self.source_bar.refresh()
        self.refresh_posters()

    def refresh_posters(self) -> None:
        """Follow the download setting, and try failed downloads again."""
        enabled = downloads_posters()
        self.posters.set_enabled(enabled)
        self.posters.retry_failed()
        self.poster_page.update_hint(bool(self.library.games), enabled)
        self.poster_page.view.viewport().update()
        self.details.show_poster()

    def choose_view(self) -> None:
        """Show the view of the pressed button, also the next time the app starts."""
        app_settings().setValue(VIEW_SETTING, "posters" if self.posters_button.isChecked() else "table")
        self.show_view()

    def show_view(self) -> None:
        """Show the games as a table or as posters, as the buttons say."""
        if self.posters_button.isChecked():
            self.games.show_view(self.poster_page, self.poster_page.view)
        else:
            self.games.show_view(self.games.table, self.games.table)

    def load_export(self) -> None:
        """Load the CSV set in the source settings, warning in a dialog if loading fails."""
        input_path = source_path("steam")
        if not input_path:
            QMessageBox.warning(
                self, "Missing input", "Set a Steam library CSV in Source settings… first."
            )
            return
        try:
            self.library = load_library(Path(input_path))
        except (Exception, SystemExit) as exc:
            QMessageBox.critical(self, "Load failed", str(exc))
            return
        self.refresh_posters()
        counts = {group: self.library.counts(group) for group in GROUPS}
        for group, picker in self.pickers.items():
            picker.set_names(counts[group])
        # A filter on a name that is gone could never match.
        self.filters = [
            (field, value)
            for field, value in self.filters
            if field in SCORE_TITLES or value in counts[field]
        ]
        self.games.set_rows([])
        self.apply_filters()
        self.games.set_rows([game_row(game) for game in self.library.games])

    def add_filter(self, item: Filter) -> None:
        """Turn a filter on. A score has one lowest value, so a new one replaces it."""
        if item not in self.filters:
            if item[0] in SCORE_TITLES:
                self.filters = [other for other in self.filters if other[0] != item[0]]
            self.filters.append(item)
            self.apply_filters()

    def toggle_filter(self, item: Filter) -> None:
        """Turn a filter on, or off if it is on."""
        if item in self.filters:
            self.filters.remove(item)
            self.apply_filters()
        else:
            self.add_filter(item)

    def clear_filters(self) -> None:
        """Remove the chip filters; the name and played filters stay."""
        self.filters = []
        self.apply_filters()

    def apply_filters(self) -> None:
        """Show the games that match, and the filters that are on."""
        flags: dict[str, list[str]] = {}
        minimums: dict[str, int] = {}
        for field, value in self.filters:
            if field in SCORE_TITLES:
                minimums[field] = value
            else:
                flags.setdefault(field, []).append(value)
        found = search_games(
            self.library, played=self.played.currentData(), flags=flags, minimums=minimums
        )
        self.active_filters.show_filters(self.filters)
        self.details.set_active(set(self.filters))
        self.games.set_accepted({position for position, _game in found})
