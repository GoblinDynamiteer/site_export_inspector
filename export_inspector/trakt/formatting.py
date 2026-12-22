"""Text for Trakt items, dates, ratings and progress."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from export_inspector.trakt.models import Item
from export_inspector.trakt.titles import TitleSummary

UNKNOWN_DATE = "Unknown"


def format_date(value: datetime | None, timezone_name: str, missing: str = UNKNOWN_DATE) -> str:
    """Format a datetime in `timezone_name` as `YYYY-MM-DD HH:MM`, or return `missing`."""
    if value is None:
        return missing
    return value.astimezone(ZoneInfo(timezone_name)).strftime("%Y-%m-%d %H:%M")


def format_title(item: Item) -> str:
    """Return the movie's or show's title with its year."""
    return f"{item.title} ({item.year})" if item.year else item.title


def format_episode(item: Item) -> str:
    """Return e.g. `S01E02 Pilot`, `Season 1` for a season, or "" for movies and shows."""
    if item.kind == "season":
        return f"Season {item.season}"
    if item.kind != "episode":
        return ""
    code = f"S{item.season or 0:02d}E{item.number or 0:02d}"
    return f"{code} {item.episode_title}".rstrip()


def format_item(item: Item) -> str:
    """Return the title, followed by the episode or season if it is one."""
    return " ".join(filter(None, (format_title(item), format_episode(item))))


def format_rating(rating: int | None) -> str:
    """Return the rating, or "-" without one."""
    return "-" if rating is None else str(rating)


def format_progress(title: TitleSummary) -> str:
    """Return watched and aired episodes of a show, e.g. `5/10`."""
    aired = title.item.aired_episodes
    return f"{title.episodes_watched}/{'?' if aired is None else aired}"
