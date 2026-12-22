"""Load a Trakt export: the ZIP, or a folder with its extracted JSON files.

Only the history, ratings and list files are read. `user-settings.json` holds an account
token and is never opened.
"""

from __future__ import annotations

import json
import re
import zipfile
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from export_inspector.trakt.models import Export, Item, ListEntry, Play, Rating

# Long files are split in pages: name-1.json, name-2.json, …
FILE_PATTERN = re.compile(
    r"(?P<name>watched-history|ratings-(?:movies|shows|seasons|episodes)|lists-.+?)"
    r"(?:-(?P<page>\d+))?\.json"
)
# About the user's lists, not their entries.
LIST_INFO_FILES = {"lists-lists", "lists-collaborations"}
# Trakt dates a play without a known date to the start of 1970.
UNKNOWN_DATE_YEAR = 1970


def load_export(path: Path) -> Export:
    """Load the history, ratings and lists from an export ZIP or its extracted folder.

    Entries without a usable item are skipped. Raises SystemExit when the path is missing,
    isn't a Trakt export or has a file that can't be read.
    """
    path = path.expanduser()
    if not path.exists():
        raise SystemExit(f"Path not found: {path}")
    if path.is_dir():
        files = {item.name: item.read_bytes for item in path.glob("*.json")}
        return build_export(files, path)
    try:
        with zipfile.ZipFile(path) as archive:
            files = {
                Path(name).name: (lambda name=name: archive.read(name))
                for name in archive.namelist()
            }
            return build_export(files, path)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise SystemExit(f"Could not read the ZIP file {path}: {exc}") from exc


def build_export(files: dict[str, Callable[[], bytes]], path: Path) -> Export:
    """Build the export from file names and functions that read them."""
    wanted = []
    for file_name in files:
        match = FILE_PATTERN.fullmatch(file_name)
        if match and match["name"] not in LIST_INFO_FILES:
            wanted.append((match["name"], int(match["page"] or 0), file_name))
    if not wanted:
        raise SystemExit(f"No Trakt export files found in: {path}")

    export = Export()
    plays: dict[int, Play] = {}
    for name, _page, file_name in sorted(wanted):
        for entry in read_entries(files[file_name], file_name):
            item = parse_item(entry)
            if item is None:
                continue
            if name == "watched-history":
                play = parse_play(entry, item)
                plays[play.id] = play
            elif name.startswith("ratings-"):
                rating = as_int(entry.get("rating"))
                if rating is not None:
                    rated_at = parse_datetime(entry.get("rated_at"))
                    export.ratings[item.key] = Rating(item, rating, rated_at)
            else:
                export.list_entries.append(parse_list_entry(entry, item, name[len("lists-") :]))
    export.plays = sorted(plays.values(), key=play_sort_value, reverse=True)
    export.list_entries.sort(key=lambda entry: (entry.list_name, entry.rank))
    return export


def read_entries(read: Callable[[], bytes], file_name: str) -> list[dict]:
    try:
        data = json.loads(read())
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Could not read {file_name}: {exc}") from exc
    if not isinstance(data, list):
        return []
    return [entry for entry in data if isinstance(entry, dict)]


def play_sort_value(play: Play) -> tuple[float, int]:
    """Sort by date and then id; undated plays count as the oldest."""
    return (play.watched_at.timestamp() if play.watched_at else 0.0), play.id


def parse_datetime(value: object) -> datetime | None:
    """Parse a Trakt UTC timestamp. Returns None for a missing, bad or unknown (1970) date."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return None if parsed.year <= UNKNOWN_DATE_YEAR else parsed


def as_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def part(entry: dict, name: str) -> dict:
    value = entry.get(name)
    return value if isinstance(value, dict) else {}


def parse_item(entry: dict) -> Item | None:
    """Return the entry's movie, show, season or episode, or None if it has none."""
    kind = entry.get("type")
    if kind not in ("movie", "show", "season", "episode"):
        return None
    own = part(entry, kind)
    title = own if kind in ("movie", "show") else part(entry, "show")
    trakt_id = as_int(part(own, "ids").get("trakt"))
    title_id = as_int(part(title, "ids").get("trakt"))
    if trakt_id is None or title_id is None:
        return None
    return Item(
        kind=kind,
        title=str(title.get("title") or "(no title)"),
        year=as_int(title.get("year")),
        trakt_id=trakt_id,
        title_id=title_id,
        season=as_int(own.get("season" if kind == "episode" else "number")),
        number=as_int(own.get("number")) if kind == "episode" else None,
        episode_title=str(own.get("title") or "") if kind == "episode" else "",
        aired_episodes=as_int(title.get("aired_episodes")),
        imdb_id=str(part(own, "ids").get("imdb") or ""),
    )


def parse_play(entry: dict, item: Item) -> Play:
    return Play(
        id=as_int(entry.get("id")) or 0,
        item=item,
        watched_at=parse_datetime(entry.get("watched_at")),
        action=str(entry.get("action") or ""),
    )


def parse_list_entry(entry: dict, item: Item, list_name: str) -> ListEntry:
    return ListEntry(
        list_name=list_name,
        item=item,
        rank=as_int(entry.get("rank")) or 0,
        listed_at=parse_datetime(entry.get("listed_at")),
        notes=str(entry.get("notes") or ""),
    )
