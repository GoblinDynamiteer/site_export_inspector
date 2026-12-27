"""The Steam tab: load a library CSV, filter the games and show their details."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QComboBox, QMessageBox, QVBoxLayout, QWidget

from export_inspector.gui.sources import SourceBar, source_path
from export_inspector.gui.table_view import Row, TableView
from export_inspector.steam.details import game_details_text
from export_inspector.steam.formatting import format_flag, format_hours, format_number
from export_inspector.steam.loader import load_library
from export_inspector.steam.models import Game, Library
from export_inspector.steam.search import search_games

HEADERS = [
    "Game", "Hours", "Released", "Metascore", "User score", "SteamDB rating", "Reviews",
]
FLAG_FILTERS = {"platforms": "All platforms", "features": "All features", "tags": "All tags"}


def filter_combo() -> QComboBox:
    """Return a combo box that a long name doesn't make wider than the window allows."""
    combo = QComboBox()
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(16)
    combo.setMaxVisibleItems(25)
    return combo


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
        partial(game_details_text, game),
    )


class SteamTab(QWidget):
    """Tab that loads a Steam library CSV and shows the games in a filtered table."""

    def __init__(self) -> None:
        super().__init__()
        self.library = Library()
        self.source_bar = SourceBar("steam")
        self.source_bar.load_requested.connect(self.load_export)
        self.games = TableView("Games", HEADERS, 0, 1, True)

        self.played = filter_combo()
        for text, played in (("All games", None), ("Played", True), ("Not played", False)):
            self.played.addItem(text, played)
        self.played.setToolTip("Not played: the export has no hours for the game")
        self.flag_combos = {group: filter_combo() for group in FLAG_FILTERS}
        for combo in (self.played, *self.flag_combos.values()):
            self.games.add_filter(combo)
            combo.currentIndexChanged.connect(self.apply_filters)
        self.fill_flag_combos()

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)
        root.addWidget(self.source_bar)
        root.addWidget(self.games, 1)

    def refresh_source(self) -> None:
        """Pick up changed source settings; a new path is used at the next Load."""
        self.source_bar.refresh()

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
        self.fill_flag_combos()
        self.games.set_accepted(self.accepted_rows())
        self.games.set_rows([game_row(game) for game in self.library.games])

    def fill_flag_combos(self) -> None:
        """List the names in the library with their number of games, keeping the choices."""
        for group, all_text in FLAG_FILTERS.items():
            combo = self.flag_combos[group]
            chosen = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(all_text, None)
            for name, count in sorted(self.library.counts(group).items()):
                combo.addItem(f"{format_flag(group, name)} ({count})", name)
            combo.setCurrentIndex(max(0, combo.findData(chosen)) if chosen else 0)
            combo.blockSignals(False)

    def accepted_rows(self) -> set[int]:
        """Return the positions of the games that match the combo boxes."""
        flags = {
            group: [combo.currentData()]
            for group, combo in self.flag_combos.items()
            if combo.currentData()
        }
        found = search_games(self.library, played=self.played.currentData(), flags=flags)
        return {position for position, _game in found}

    def apply_filters(self) -> None:
        self.games.set_accepted(self.accepted_rows())
