"""The detail text of a Steam game, shared by the CLI and the GUI."""

from __future__ import annotations

from export_inspector.steam.formatting import format_flags, format_hours, format_number
from export_inspector.steam.models import Game

GROUP_TITLES = {
    "platforms": "Platforms",
    "features": "Features",
    "vr": "VR",
    "accessibility": "Accessibility",
    "languages": "Languages",
    "tags": "Tags",
}


def game_details_text(game: Game) -> str:
    """Return everything the export has about a game."""
    reviews = "" if game.userscore_count is None else f" ({game.userscore_count} reviews)"
    lines = [
        f"Game: {game.name}",
        f"Hours: {format_hours(game.hours)}",
        *([f"Last played: {game.last_played}"] if game.last_played else []),
        f"Released: {game.release_date or '-'}",
        f"Metascore: {format_number(game.metascore)}",
        f"User score: {format_number(game.userscore)}{reviews}",
        f"Wilson score: {format_number(game.wilsonscore)}",
        f"SteamDB rating: {format_number(game.sdbrating)}",
        f"Steam: https://store.steampowered.com/app/{game.app_id}/",
    ]
    for group, title in GROUP_TITLES.items():
        flags = getattr(game, group)
        if flags:
            lines += ["", f"{title}: {format_flags(group, flags)}"]
    return "\n".join(lines)
