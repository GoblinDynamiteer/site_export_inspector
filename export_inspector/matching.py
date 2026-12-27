"""Text matching shared by the export sources."""

from __future__ import annotations


def matches_query(blob: str, query: str) -> bool:
    """Return whether the text holds every word of the query, ignoring case."""
    lowered = blob.lower()
    return all(term in lowered for term in query.lower().split())
