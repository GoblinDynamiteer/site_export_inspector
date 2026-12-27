"""Text for Steam hours, scores and platforms."""

from __future__ import annotations

# The scores of a game by field, 0-100.
SCORE_TITLES = {
    "metascore": "Metascore",
    "userscore": "User score",
    "wilsonscore": "Wilson score",
    "sdbrating": "SteamDB rating",
}
PLATFORM_NAMES = {
    "win": "Windows",
    "mac": "macOS",
    "linux": "Linux",
    "steamos": "SteamOS",
    "steam deck": "Steam Deck",
    "steam machine": "Steam Machine",
    "steam frame": "Steam Frame",
}


def format_hours(hours: float | None) -> str:
    """Return e.g. `12.5 h`, minutes below one hour, or "-" for a game without hours."""
    if not hours:
        return "-"
    minutes = max(1, round(hours * 60))
    return f"{minutes} min" if minutes < 60 else f"{hours:.1f} h"


def format_number(value: int | None) -> str:
    """Return the number, or "-" without one."""
    return "-" if value is None else str(value)


def format_flag(group: str, name: str) -> str:
    """Return the name of a yes/no column to show; platforms get their usual spelling."""
    return PLATFORM_NAMES.get(name, name) if group == "platforms" else name


def format_flags(group: str, flags: tuple[str, ...]) -> str:
    """Return the names on one line, or "-" if there are none."""
    return ", ".join(format_flag(group, name) for name in flags) or "-"
