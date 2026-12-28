"""Load a Steam library CSV made by https://www.lorenzostanco.com/lab/steam/."""

from __future__ import annotations

import csv
import io
import math
import re
from pathlib import Path

from export_inspector.steam.columns import group_columns
from export_inspector.steam.models import GROUPS, Game, Library

TEXT_COLUMNS = {"game": "name", "id": "app_id", "last_played": "last_played", "release_date": "release_date"}
INT_COLUMNS = ("metascore", "userscore", "wilsonscore", "sdbrating", "userscore_count")
VALUE_COLUMNS = {*TEXT_COLUMNS, *INT_COLUMNS, "hours"}


def parse_number(value: str, decimal_comma: bool = False) -> float | None:
    """Return the number in a cell, or None if it has none.

    Accepts a decimal comma and thousands separators. A comma before exactly three digits
    separates thousands (``1,200``), unless the number starts with a zero (``0,125``) or
    ``decimal_comma`` says that a single comma is always a decimal comma.
    """
    if "," in value and "." in value:
        thousands = "," if value.rindex(",") < value.rindex(".") else "."
        value = value.replace(thousands, "")
    elif re.fullmatch(r"-?[1-9]\d{0,2}(,\d{3})+", value) and not (
        decimal_comma and value.count(",") == 1
    ):
        value = value.replace(",", "")
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def load_library(path: Path) -> Library:
    """Load the games of a CSV with commas or semicolons, whichever columns it includes.

    Raises SystemExit with a readable message if the file can't be read or is another CSV.
    """
    path = path.expanduser()
    if not path.is_file():
        raise SystemExit(f"File not found: {path}")
    try:
        text = path.read_text(encoding="utf-8-sig")
        first_line = text.partition("\n")[0]
        delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise SystemExit(f"Could not read {path}: {exc}") from exc
    headers = [header.strip().lower() for header in rows[0]] if rows else []
    if not {"game", "id"} <= set(headers):
        raise SystemExit(f"Not a Steam library CSV, it has no game and id columns: {path}")
    # Semicolons are for the regions that write decimals with a comma.
    return Library(parse_games(headers, rows[1:], decimal_comma=delimiter == ";"))


def parse_games(
    headers: list[str], rows: list[list[str]], decimal_comma: bool = False
) -> list[Game]:
    # By position, because a feature and a tag can have the same name.
    values = {name: headers.index(name) for name in VALUE_COLUMNS if name in headers}
    flags = [position for position in range(len(headers)) if position not in values.values()]
    groups = group_columns([headers[position] for position in flags])
    games = []
    for row in rows:
        cells = {name: row[at].strip() for name, at in values.items() if at < len(row)}
        if not cells.get("id"):
            continue
        ticked: dict[str, list[str]] = {group: [] for group in GROUPS}
        for position, group in zip(flags, groups):
            if position < len(row) and row[position].strip().lower() == "x":
                ticked[group].append(headers[position])
        numbers = {name: parse_number(cells.get(name, "")) for name in INT_COLUMNS}
        texts = {field: cells.get(name, "") for name, field in TEXT_COLUMNS.items()}
        texts["name"] = texts["name"] or f"App {texts['app_id']}"
        games.append(
            Game(
                **texts,
                hours=parse_number(cells.get("hours", ""), decimal_comma),
                **{name: None if n is None else round(n) for name, n in numbers.items()},
                **{group: tuple(found) for group, found in ticked.items()},
            )
        )
    return games
