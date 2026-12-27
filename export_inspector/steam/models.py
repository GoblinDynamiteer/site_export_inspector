"""Steam data classes: a game and a whole library."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

# The groups of yes/no columns, in the order of the export. Each is a field of `Game`.
GROUPS = ("platforms", "features", "vr", "accessibility", "languages", "tags")


@dataclass(frozen=True)
class Game:
    """One game. Values that the export leaves blank are None, or "" for dates.

    `app_id` identifies the game on Steam; several games can share a name. The groups hold
    the names of the columns that are ticked for the game.
    """

    app_id: str
    name: str
    hours: float | None = None
    last_played: str = ""
    metascore: int | None = None
    userscore: int | None = None
    wilsonscore: int | None = None
    sdbrating: int | None = None
    userscore_count: int | None = None
    release_date: str = ""
    platforms: tuple[str, ...] = ()
    features: tuple[str, ...] = ()
    vr: tuple[str, ...] = ()
    accessibility: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    @property
    def played(self) -> bool:
        """Whether the export has any hours for the game."""
        return bool(self.hours)


@dataclass
class Library:
    """A loaded export, with the games in the order of the file."""

    games: list[Game] = field(default_factory=list)

    def counts(self, group: str) -> Counter[str]:
        """Return how many games have each name of one of the `GROUPS`."""
        return Counter(name for game in self.games for name in getattr(game, group))
