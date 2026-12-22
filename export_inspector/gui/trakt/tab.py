"""The Trakt tab: load an export and browse the history, movies, shows and lists."""

from __future__ import annotations

from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QTabWidget, QVBoxLayout, QWidget

from export_inspector.gui.sources import (
    SourceBar,
    merge_hours,
    merges_repeats,
    source_path,
    source_timezone,
)
from export_inspector.gui.trakt.view import Row, TableView
from export_inspector.trakt import details, formatting, search
from export_inspector.trakt.loader import load_export
from export_inspector.trakt.models import Export, ListEntry, Play
from export_inspector.trakt.repeats import merge_repeats
from export_inspector.trakt.titles import TitleSummary, summarize_titles


def saved_merge_hours() -> int:
    """Return the hours for ``merge_repeats``: 0 when hiding repeated plays is off."""
    return merge_hours() if merges_repeats() else 0


def sort_date(value: datetime | None) -> float:
    return value.timestamp() if value else 0.0


class TraktTab(QWidget):
    """Tab that loads a Trakt export and shows it as history, movies, shows and lists."""

    def __init__(self) -> None:
        super().__init__()
        self.loaded: Export | None = None  # as in the file
        self.export: Export | None = None  # as shown, with repeated plays merged
        self.merge_hours = saved_merge_hours()
        self.timezone = source_timezone("trakt")

        self.source_bar = SourceBar("trakt")
        self.source_bar.load_requested.connect(self.load_export)
        self.history = TableView(
            "History", ["Watched", "Type", "Title", "Episode", "Rating"], 3, 0, True
        )
        self.movies = TableView(
            "Movies", ["Title", "Year", "Plays", "Last watched", "Rating"], 0, 3, True
        )
        self.shows = TableView(
            "Shows",
            ["Title", "Year", "Episodes", "Plays", "First watched", "Last watched", "Rating"],
            0,
            5,
            True,
        )
        self.lists = TableView("Lists", ["List", "Rank", "Title", "Type", "Added"], 2, 0, False)

        views = QTabWidget()
        for view in (self.history, self.movies, self.shows, self.lists):
            views.addTab(view, view.name)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)
        root.addWidget(self.source_bar)
        root.addWidget(views, 1)

    def refresh_source(self) -> None:
        """Pick up changed source settings; a new path is used at the next Load."""
        self.source_bar.refresh()
        timezone = source_timezone("trakt")
        hours = saved_merge_hours()
        if (timezone, hours) != (self.timezone, self.merge_hours):
            self.timezone = timezone
            self.merge_hours = hours
            self.show_export()

    def load_export(self) -> None:
        """Load the export set in the source settings, warning in a dialog if loading fails."""
        input_path = source_path("trakt")
        if not input_path:
            QMessageBox.warning(
                self, "Missing input", "Set a Trakt export ZIP or folder in Source settings… first."
            )
            return
        try:
            self.loaded = load_export(Path(input_path))
        except (Exception, SystemExit) as exc:
            QMessageBox.critical(self, "Load failed", str(exc))
            return
        self.show_export()

    def show_export(self) -> None:
        """Fill the four views from the loaded export, if there is one."""
        if self.loaded is None:
            return
        self.export = merge_repeats(self.loaded, self.merge_hours)
        titles = summarize_titles(self.export)
        by_key = {title.item.key: title for title in titles}
        # Undated plays keep the order of the export below the dated ones.
        order = {play.id: rank for rank, play in enumerate(reversed(self.export.plays))}
        self.history.set_rows([self.play_row(play, order[play.id]) for play in self.export.plays])
        self.movies.set_rows([self.movie_row(t) for t in titles if t.item.kind == "movie"])
        self.shows.set_rows([self.show_row(t) for t in titles if t.item.kind == "show"])
        self.lists.set_rows(
            [
                self.list_row(entry, position, by_key.get(entry.item.key))
                for position, entry in enumerate(self.export.list_entries)
            ]
        )

    def date_cell(self, value: datetime | None, missing: str = "-") -> tuple[str, object]:
        return formatting.format_date(value, self.timezone, missing), sort_date(value)

    def play_row(self, play: Play, order: int) -> Row:
        item = play.item
        rating = self.export.rating_of(item.key)
        return Row(
            [
                (formatting.format_date(play.watched_at, self.timezone), order),
                (item.kind.capitalize(), item.kind),
                (formatting.format_title(item), item.title.lower()),
                (formatting.format_episode(item), formatting.format_episode(item).lower()),
                (formatting.format_rating(rating), rating or 0),
            ],
            search.play_search_blob(play, self.timezone),
            partial(details.play_details_text, self.export, play, self.timezone),
        )

    def movie_row(self, title: TitleSummary) -> Row:
        return self.title_row(
            title,
            [(str(len(title.plays)), len(title.plays)), self.date_cell(title.last_watched)],
        )

    def show_row(self, title: TitleSummary) -> Row:
        return self.title_row(
            title,
            [
                (formatting.format_progress(title), title.episodes_watched),
                (str(len(title.plays)), len(title.plays)),
                self.date_cell(title.first_watched),
                self.date_cell(title.last_watched),
            ],
        )

    def title_row(self, title: TitleSummary, middle: list[tuple[str, object]]) -> Row:
        item = title.item
        return Row(
            [
                (item.title, item.title.lower()),
                (str(item.year or "-"), item.year or 0),
                *middle,
                (formatting.format_rating(title.rating), title.rating or 0),
            ],
            search.title_search_blob(title, self.timezone),
            partial(details.title_details_text, self.export, title, self.timezone),
        )

    def list_row(self, entry: ListEntry, position: int, title: TitleSummary | None) -> Row:
        item = entry.item
        return Row(
            [
                (entry.list_name, position),
                (str(entry.rank), entry.rank),
                (formatting.format_item(item), item.title.lower()),
                (item.kind.capitalize(), item.kind),
                self.date_cell(entry.listed_at),
            ],
            search.list_entry_search_blob(entry, self.timezone),
            partial(details.list_entry_details_text, self.export, entry, title, self.timezone),
        )
