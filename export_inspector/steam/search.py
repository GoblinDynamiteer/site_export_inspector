"""Filter, sort and look up Steam games."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from export_inspector.matching import matches_query
from export_inspector.steam.models import Game, Library

# Sort value and whether the highest comes first. Games without a value come last.
SORTS = {
    "name": (lambda game: game.name.lower(), False),
    "hours": (lambda game: game.hours, True),
    "released": (lambda game: game.release_date or None, True),
    "metascore": (lambda game: game.metascore, True),
    "userscore": (lambda game: game.userscore, True),
    "rating": (lambda game: game.sdbrating, True),
}


def search_games(
    library: Library,
    query: str = "",
    played: bool | None = None,
    flags: Mapping[str, Sequence[str]] | None = None,
    minimums: Mapping[str, int] | None = None,
) -> list[tuple[int, Game]]:
    """Return matching games with their position in `library.games`.

    `query` words must all be in the name. `flags` maps a group, such as `tags`, to names
    that the game must all have. `minimums` maps a score, such as `metascore`, to the lowest
    value to include; games without that score don't match.
    """
    wanted = {group: set(names) for group, names in (flags or {}).items()}
    return [
        (position, game)
        for position, game in enumerate(library.games)
        if (played is None or game.played == played)
        and all(names <= set(getattr(game, group)) for group, names in wanted.items())
        and all(
            (value := getattr(game, score)) is not None and value >= lowest
            for score, lowest in (minimums or {}).items()
        )
        and matches_query(game.name, query)
    ]


def sort_games(games: list[Game], sort: str) -> list[Game]:
    """Return the games in one of the `SORTS`."""
    value, descending = SORTS[sort]
    with_value = [game for game in games if value(game) is not None]
    without = [game for game in games if value(game) is None]
    return sorted(with_value, key=value, reverse=descending) + without


def find_games(library: Library, target: str) -> list[Game]:
    """Return the game with this app ID, else those with this exact name, else with its words."""
    target = target.strip()
    if not target:
        return []
    return (
        [game for game in library.games if game.app_id == target]
        or [game for game in library.games if game.name.lower() == target.lower()]
        or [game for game in library.games if matches_query(game.name, target)]
    )
