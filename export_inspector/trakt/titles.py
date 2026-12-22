"""Totals per movie and show: plays, dates, progress and rating."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from export_inspector.trakt.models import Export, Item, Play


@dataclass
class TitleSummary:
    """A movie or show that was watched or rated, with its plays (newest first).

    `item` is the movie or show itself.
    """

    item: Item
    rating: int | None = None
    plays: list[Play] = field(default_factory=list)

    @property
    def first_watched(self) -> datetime | None:
        """The oldest known date, or None if no play has a date."""
        return min((play.watched_at for play in self.plays if play.watched_at), default=None)

    @property
    def last_watched(self) -> datetime | None:
        """The newest known date, or None if no play has a date."""
        return max((play.watched_at for play in self.plays if play.watched_at), default=None)

    @property
    def episodes_watched(self) -> int:
        """Different episodes watched. Specials (season 0) don't count, as on Trakt."""
        return len(
            {(play.item.season, play.item.number) for play in self.plays if play.item.season}
        )


def title_item(item: Item) -> Item:
    """Return the movie or show that `item` belongs to."""
    if item.kind in ("movie", "show"):
        return item
    return Item(
        kind="show",
        title=item.title,
        year=item.year,
        trakt_id=item.title_id,
        title_id=item.title_id,
        aired_episodes=item.aired_episodes,
    )


def summarize_titles(export: Export) -> list[TitleSummary]:
    """Return one summary per watched or rated movie and show, sorted by title."""
    summaries: dict[tuple[str, int], TitleSummary] = {}
    # Rated titles first: their items also have the show's IMDb id, which episodes lack.
    for rating in export.ratings.values():
        if rating.item.kind in ("movie", "show"):
            summaries[rating.item.key] = TitleSummary(rating.item, rating.rating)
    for play in export.plays:
        key = play.item.title_key
        if key not in summaries:
            summaries[key] = TitleSummary(title_item(play.item))
        summaries[key].plays.append(play)
    return sorted(
        summaries.values(), key=lambda title: (title.item.title.lower(), title.item.year or 0)
    )
