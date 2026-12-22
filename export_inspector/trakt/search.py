"""Filter Trakt plays, titles and list entries."""

from __future__ import annotations

from datetime import datetime

from export_inspector.trakt.formatting import format_date, format_item, format_title
from export_inspector.trakt.models import Export, ListEntry, Play
from export_inspector.trakt.titles import TitleSummary


def matches_query(blob: str, query: str) -> bool:
    """Return whether the text holds every word of the query, ignoring case."""
    lowered = blob.lower()
    return all(term in lowered for term in query.lower().split())


def play_search_blob(play: Play, timezone_name: str) -> str:
    """Return the text that a filter on the history searches."""
    return " ".join(
        (format_item(play.item), play.item.kind, format_date(play.watched_at, timezone_name))
    )


def title_search_blob(title: TitleSummary, timezone_name: str) -> str:
    """Return the text that a filter on movies or shows searches."""
    return " ".join(
        (format_title(title.item), title.item.kind, format_date(title.last_watched, timezone_name))
    )


def list_entry_search_blob(entry: ListEntry, timezone_name: str) -> str:
    """Return the text that a filter on the lists searches."""
    return " ".join(
        (
            format_item(entry.item),
            entry.item.kind,
            entry.list_name,
            entry.notes,
            format_date(entry.listed_at, timezone_name),
        )
    )


def search_plays(
    export: Export,
    query: str,
    timezone_name: str,
    kind: str | None = None,
    after: datetime | None = None,
    before: datetime | None = None,
    min_rating: int | None = None,
) -> list[tuple[int, Play]]:
    """Return matching plays with their 1-based position in the whole history.

    `after` is inclusive and `before` exclusive. Plays without a date never match a date
    filter. `min_rating` looks at the rating of the movie or episode itself.
    """
    found = []
    for index, play in enumerate(export.plays, start=1):
        if kind and play.item.kind != kind:
            continue
        if (after or before) and play.watched_at is None:
            continue
        if after and play.watched_at < after:
            continue
        if before and play.watched_at >= before:
            continue
        if min_rating is not None and (export.rating_of(play.item.key) or 0) < min_rating:
            continue
        if matches_query(play_search_blob(play, timezone_name), query):
            found.append((index, play))
    return found


def find_titles(titles: list[TitleSummary], query: str) -> list[TitleSummary]:
    """Return the titles that hold every word; only exact titles if there are any."""
    exact = [title for title in titles if title.item.title.lower() == query.strip().lower()]
    return exact or [title for title in titles if matches_query(format_title(title.item), query)]
