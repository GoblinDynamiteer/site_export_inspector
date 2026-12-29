"""Tests for the Steam package and its CLI, with synthetic data."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import pytest

from export_inspector.steam import columns, details, formatting, loader, models, posters, search

FIXTURE = Path(__file__).parent / "fixtures" / "steam" / "library.csv"
# Names per group as in an export: sorted within a group, and three tags named as features.
GROUP_HEADERS = {
    "platforms": ["win", "mac", "linux", "steam deck"],
    "features": ["co-op", "early access", "mature", "single-player", "steam cloud"],
    "vr": ["vr any", "vr only"],
    "accessibility": ["save anytime", "stereo sound"],
    "languages": ["english", "swedish"],
    "tags": ["1980s", "action", "co-op", "early access", "mature", "vr only", "zombies"],
}


@pytest.fixture
def library() -> models.Library:
    return loader.load_library(FIXTURE)


def run_cli(*args: str, module: str = "export_inspector.steam") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-W", "error::RuntimeWarning", "-m", module, *args],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "module", [models, columns, loader, formatting, search, details, posters], ids=lambda m: m.__name__
)
def test_domain_modules_do_not_import_the_cli_or_qt(module) -> None:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module if isinstance(node, ast.ImportFrom) else alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert not {name for name in imported if name and name.startswith("PySide6")}
    assert "export_inspector.steam.cli" not in imported


def test_loads_values_and_leaves_blanks_empty(library) -> None:
    quest, puzzler, bare, racer = library.games
    assert (quest.app_id, quest.name, quest.hours) == ("1001", "Example Quest", 12.5)
    assert (quest.metascore, quest.userscore_count) == (81, 1200)
    assert puzzler.name == "Sample Puzzler, Deluxe"
    assert puzzler.metascore is None
    assert (bare.hours, bare.release_date, bare.userscore) == (None, "", None)
    assert [game.played for game in library.games] == [True, True, False, False]
    assert racer.vr == ("vr any", "vr supported")


def test_a_feature_and_a_tag_with_the_same_name_stay_apart(library) -> None:
    _, puzzler, _, racer = library.games
    assert puzzler.features == ("co-op", "single-player")
    assert puzzler.tags == ("co-op", "puzzle", "sample, with comma")
    assert library.counts("features")["early access"] == 1
    assert (racer.features, racer.tags) == (("early access",), ("early access",))


@pytest.mark.parametrize(
    "included",
    [chosen for size in range(1, 7) for chosen in combinations(GROUP_HEADERS, size)],
    ids="-".join,
)
def test_columns_are_grouped_whichever_groups_are_included(included) -> None:
    headers = [name for group in included for name in GROUP_HEADERS[group]]
    expected = [group for group in included for _ in GROUP_HEADERS[group]]
    assert columns.group_columns(headers) == expected


def test_a_new_column_stays_in_the_group_around_it() -> None:
    headers = ["win", "co-op", "new feature", "single-player", "english", "action"]
    assert columns.group_columns(headers) == [
        "platforms", "features", "features", "features", "languages", "tags",
    ]


def test_semicolons_bom_and_missing_columns(tmp_path) -> None:
    path = tmp_path / "library.csv"
    text = 'game;id;hours;win;action\r\n"One; Two";1;1,5;x;\r\n;2;;;x\r\n\r\n'
    path.write_bytes(text.encode("utf-8-sig"))
    first, second = loader.load_library(path).games
    assert first == models.Game("1", "One; Two", hours=1.5, platforms=("win",))
    assert second == models.Game("2", "App 2", tags=("action",))


def test_a_tag_named_as_a_platform_does_not_move_other_tags() -> None:
    headers = ["single-player", "english", "action", "indie", "steam machine", "zombies"]
    assert columns.group_columns(headers) == ["features", "languages", *["tags"] * 4]


def test_a_name_that_can_be_a_tag_is_one_when_its_other_group_is_left_out() -> None:
    headers = ["win", "mac", "co-op", "early access", "puzzle"]
    assert columns.group_columns(headers) == ["platforms", "platforms", *["tags"] * 3]
    assert columns.group_columns(["co-op", "puzzle"]) == ["tags", "tags"]


def test_semicolon_files_have_decimal_commas_in_the_hours(tmp_path) -> None:
    path = tmp_path / "library.csv"
    path.write_text("game;id;hours;userscore_count\nOne;1;1,125;1,200\nTwo;2;1.234,5;7\n")
    games = loader.load_library(path).games
    assert [(game.hours, game.userscore_count) for game in games] == [(1.125, 1200), (1234.5, 7)]


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("12.5", 12.5), ("12,5", 12.5), ("0,125", 0.125), ("1,200", 1200), ("1,234,567", 1234567),
        ("1,234.5", 1234.5), ("1.234,5", 1234.5), ("399299", 399299),
        ("", None), ("-", None), ("nan", None), ("inf", None), ("1e999", None),
    ],
)
def test_parse_number(text, number) -> None:
    assert loader.parse_number(text) == number


def test_unusable_inputs_raise_system_exit(tmp_path) -> None:
    with pytest.raises(SystemExit, match="File not found"):
        loader.load_library(tmp_path / "missing.csv")
    path = tmp_path / "other.csv"
    for content in (b"", b"name,price\nTea,3\n"):
        path.write_bytes(content)
        with pytest.raises(SystemExit, match="Not a Steam library CSV"):
            loader.load_library(path)
    path.write_bytes(b"game,id\n\xff\xfe,1\n")
    with pytest.raises(SystemExit, match="Could not read"):
        loader.load_library(path)


def test_search_filters(library) -> None:
    def ids(*args, **kwargs) -> list[str]:
        return [game.app_id for _, game in search.search_games(library, *args, **kwargs)]

    assert ids("QUEST example") == ["1001", "1003"]
    assert ids("example", played=False) == ["1003"]
    assert ids(played=True) == ["1001", "1002"]
    assert ids(flags={"tags": ["co-op", "puzzle"], "platforms": ["linux"]}) == ["1002"]
    assert ids(flags={"tags": ["co-op", "action"]}) == []
    assert ids(minimums={"userscore": 75}) == ["1001", "1002"]
    assert ids(minimums={"userscore": 75, "metascore": 1}) == ["1001"]


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("name", ["1001", "1003", "1002", "1004"]),
        ("hours", ["1001", "1002", "1003", "1004"]),
        ("released", ["1002", "1001", "1004", "1003"]),
        ("metascore", ["1001", "1004", "1002", "1003"]),
    ],
)
def test_sorting_puts_games_without_a_value_last(library, sort, expected) -> None:
    assert [game.app_id for game in search.sort_games(library.games, sort)] == expected


@pytest.mark.parametrize(
    ("hours", "text"),
    [(None, "-"), (0, "-"), (0.001, "1 min"), (0.3, "18 min"), (0.999, "1.0 h"), (12.5, "12.5 h")],
)
def test_format_hours(hours, text) -> None:
    assert formatting.format_hours(hours) == text


@pytest.mark.parametrize("module", ["export_inspector.steam", "export_inspector.steam.cli"])
def test_cli_info(module) -> None:
    info = run_cli("info", str(FIXTURE), module=module)
    assert (info.returncode, info.stderr) == (0, "")
    assert info.stdout.startswith("Games: 4\n  Played: 2\n  Without hours: 2\nTotal time: 12.8 h\n")
    assert "Released: 2009-06-01 to 2020-11-02" in info.stdout


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["search", "quest", "--limit", "1"], "[1001] Example Quest  12.5 h  released 2015-03-10"),
        (["search", "--unplayed"], "Showing 2 of 2"),
        (["search", "--unplayed", "quest"], "[1003] Example Quest"),
        (["search", "--unplayed", "quest"], "Showing 1 of 1"),
        (["search", "--platform", "Steam Deck", "--tag", "puzzle"], "Showing 1 of 1"),
        (["search", "--platform", "windows"], "Showing 4 of 4"),
        (["search", "--min-metascore", "64", "--min-userscore", "60"], "Showing 1 of 1"),
        (["show", "1004"], "Steam: https://store.steampowered.com/app/1004/"),
        (["show", "puzzler"], "Hours: 18 min"),
        (["show", "example quest"], "2 games match. Use an app ID:\n  [1001] Example Quest"),
    ],
)
def test_cli_output(args, expected) -> None:
    result = run_cli(args[0], str(FIXTURE), *args[1:])
    assert (result.returncode, result.stderr) == (0, "")
    assert expected in result.stdout


@pytest.mark.parametrize(
    ("args", "error"),
    [
        (["show", "nope"], "No game found: nope"),
        (["show", " "], "No game found"),
        (["search", "--tag", "puzle"], "No game has the tag 'puzle'. Did you mean: puzzle?"),
        (["search", "--limit", "0"], "Expected a number from 1"),
        (["search", "--played", "--unplayed"], "not allowed with"),
        (["search", "quest", "--played", "extra"], "unrecognized arguments: extra"),
        (["search", "--nope", "quest"], "unrecognized arguments: --nope"),
        (["info", "extra"], "unrecognized arguments: extra"),
    ],
)
def test_cli_errors(args, error) -> None:
    result = run_cli(args[0], str(FIXTURE), *args[1:])
    assert result.returncode != 0
    assert error in result.stderr
    assert "Traceback" not in result.stderr


def test_poster_addresses() -> None:
    assert posters.poster_url("1001").endswith("/steam/apps/1001/library_600x900.jpg")
    assert "%22appid%22%3A1001" in posters.lookup_url("1001")
    assets = {
        "asset_url_format": "steam/apps/1001/${FILENAME}?t=5",
        "library_capsule": "abc/library_capsule.jpg",
        "header": "header.jpg",
    }
    answer = json.dumps({"response": {"store_items": [{"appid": 1001, "assets": assets}]}})
    assert posters.listed_urls(answer.encode()) == [
        f"{posters.IMAGE_URL}steam/apps/1001/abc/library_capsule.jpg?t=5",
        f"{posters.IMAGE_URL}steam/apps/1001/header.jpg?t=5",
    ]


def test_poster_answers_without_images() -> None:
    assert posters.listed_urls(b'{"response": {}}') == []
    assert posters.listed_urls(b'{"response": {"store_items": [{"success": 15}]}}') == []
    for answer in (b"<html>", b"[]", b'{"response": null}'):
        with pytest.raises(ValueError):
            posters.listed_urls(answer)
