"""Trakt data classes: items, plays, ratings, list entries and a whole export."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Item:
    """A movie, show, season or episode.

    `title` and `year` are the show's for seasons and episodes. `trakt_id` identifies the
    item within its `kind`, and `title_id` the movie or show it belongs to.
    """

    kind: str
    title: str
    year: int | None
    trakt_id: int
    title_id: int
    season: int | None = None
    number: int | None = None
    episode_title: str = ""
    aired_episodes: int | None = None
    imdb_id: str = ""

    @property
    def key(self) -> tuple[str, int]:
        """Identifies the item itself, for matching plays, ratings and list entries."""
        return self.kind, self.trakt_id

    @property
    def title_key(self) -> tuple[str, int]:
        """Identifies the item's movie or show."""
        return ("movie" if self.kind == "movie" else "show"), self.title_id


@dataclass(frozen=True)
class Play:
    """One entry of the watched history. `watched_at` is None when Trakt has no date.

    `repeats` holds later entries of the same item that `merge_repeats` counted as this play.
    """

    id: int
    item: Item
    watched_at: datetime | None
    action: str
    repeats: tuple[Play, ...] = ()


@dataclass(frozen=True)
class Rating:
    """The user's rating (1-10) of an item."""

    item: Item
    rating: int
    rated_at: datetime | None


@dataclass(frozen=True)
class ListEntry:
    """An item on one of the user's lists, such as `watchlist` or `favorites`."""

    list_name: str
    item: Item
    rank: int
    listed_at: datetime | None
    notes: str


@dataclass
class Export:
    """A loaded export. `plays` is newest first, with undated plays last."""

    plays: list[Play] = field(default_factory=list)
    ratings: dict[tuple[str, int], Rating] = field(default_factory=dict)
    list_entries: list[ListEntry] = field(default_factory=list)

    def rating_of(self, key: tuple[str, int]) -> int | None:
        """Return the user's rating of the item or title `key`, or None."""
        rating = self.ratings.get(key)
        return rating.rating if rating else None

    def list_names(self) -> list[str]:
        """Return the names of the lists that have entries, sorted."""
        return sorted({entry.list_name for entry in self.list_entries})
