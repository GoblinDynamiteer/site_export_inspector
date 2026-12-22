"""Trakt exports: models, loading, per-title totals, search, detail texts and the CLI.

Importing the package doesn't load the CLI; that is `export_inspector.trakt.cli`.
"""

from __future__ import annotations

from export_inspector.trakt.loader import load_export
from export_inspector.trakt.models import Export, Item, ListEntry, Play, Rating
from export_inspector.trakt.titles import TitleSummary, summarize_titles

__all__ = [
    "Export",
    "Item",
    "ListEntry",
    "Play",
    "Rating",
    "TitleSummary",
    "load_export",
    "summarize_titles",
]
