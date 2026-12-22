"""Merge plays that Trakt logged more than once, such as a check-in and then "watched"."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from export_inspector.trakt.models import Export, Play

DEFAULT_MERGE_HOURS = 3


def merge_repeats(export: Export, hours: int) -> Export:
    """Return the export with plays of an item within `hours` of an earlier one merged into it.

    The earliest play stays and keeps the others in its `repeats`. The time counts from that
    play, so a chain of plays can't grow past `hours`. Undated plays are left alone, and 0 hours
    turns merging off.
    """
    if hours <= 0:
        return export
    window = timedelta(hours=hours)
    kept: dict[tuple[str, int], Play] = {}  # the latest kept play per item
    repeats: dict[int, list[Play]] = {}
    hidden: set[int] = set()
    for play in reversed(export.plays):  # oldest first
        if play.watched_at is None:
            continue
        first = kept.get(play.item.key)
        if first is not None and play.watched_at - first.watched_at <= window:
            repeats.setdefault(first.id, []).append(play)
            hidden.add(play.id)
        else:
            kept[play.item.key] = play
    plays = [
        replace(play, repeats=tuple(repeats[play.id])) if play.id in repeats else play
        for play in export.plays
        if play.id not in hidden
    ]
    return replace(export, plays=plays)
