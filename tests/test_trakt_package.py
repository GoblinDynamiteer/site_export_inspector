"""Tests for the Trakt package and its CLI, with synthetic data."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from export_inspector.trakt import details, formatting, loader, models, repeats, search, titles

FIXTURE = Path(__file__).parent / "fixtures" / "trakt"
ZONE = "Europe/Stockholm"
SHOW_KEY = ("show", 101)


@pytest.fixture
def export() -> models.Export:
    return loader.load_export(FIXTURE)


@pytest.fixture
def zip_path(tmp_path) -> Path:
    path = tmp_path / "trakt-export.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for item in sorted(FIXTURE.glob("*.json")):
            archive.write(item, item.name)
    return path


def run_cli(*args: str, module: str = "export_inspector.trakt") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-W", "error::RuntimeWarning", "-m", module, *args],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "module", [models, loader, repeats, titles, formatting, search, details], ids=lambda m: m.__name__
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
    assert "export_inspector.trakt.cli" not in imported


def test_zip_and_folder_load_the_same(export, zip_path) -> None:
    assert loader.load_export(zip_path) == export


def test_history_joins_the_pages_and_sorts_undated_plays_last(export) -> None:
    # Play 1 has no episode or show, so it is skipped.
    assert [play.id for play in export.plays] == [9, 8, 7, 6, 5, 4, 3, 2]
    assert export.plays[0].watched_at == datetime(2026, 3, 2, 19, 30, tzinfo=timezone.utc)
    assert all(play.watched_at is None for play in export.plays[3:])


def test_pages_with_the_same_play_count_it_once(tmp_path) -> None:
    page = (FIXTURE / "watched-history-1.json").read_text(encoding="utf-8")
    for number in (1, 2, 10):
        (tmp_path / f"watched-history-{number}.json").write_text(page, encoding="utf-8")
    assert len(loader.load_export(tmp_path).plays) == 3


def test_ratings_and_lists(export) -> None:
    assert export.rating_of(SHOW_KEY) == 9
    assert export.rating_of(("episode", 1002)) == 10
    assert export.rating_of(("episode", 1001)) is None
    assert export.list_names() == ["favorites", "watchlist"]
    assert [(entry.list_name, entry.rank) for entry in export.list_entries] == [
        ("favorites", 1),
        ("watchlist", 1),
        ("watchlist", 2),
    ]


def test_custom_list_files_are_read_but_list_info_is_not(tmp_path) -> None:
    entry = json.loads((FIXTURE / "lists-favorites.json").read_text(encoding="utf-8"))
    (tmp_path / "lists-rainy-days-2.json").write_text(json.dumps(entry), encoding="utf-8")
    (tmp_path / "lists-lists.json").write_text(json.dumps(entry), encoding="utf-8")
    assert loader.load_export(tmp_path).list_names() == ["rainy-days"]


def test_account_settings_are_never_read(tmp_path) -> None:
    (tmp_path / "watched-history-1.json").write_text("[]", encoding="utf-8")
    (tmp_path / "user-settings.json").write_text("not json", encoding="utf-8")
    assert loader.load_export(tmp_path) == models.Export()


def test_unusable_inputs_raise_system_exit(tmp_path) -> None:
    with pytest.raises(SystemExit, match="Path not found"):
        loader.load_export(tmp_path / "missing.zip")
    with pytest.raises(SystemExit, match="No Trakt export files"):
        loader.load_export(tmp_path)
    broken = tmp_path / "broken.zip"
    broken.write_text("not a zip", encoding="utf-8")
    with pytest.raises(SystemExit, match="Could not read the ZIP"):
        loader.load_export(broken)
    (tmp_path / "ratings-movies.json").write_text("{", encoding="utf-8")
    with pytest.raises(SystemExit, match="Could not read ratings-movies.json"):
        loader.load_export(tmp_path)


def test_title_totals(export) -> None:
    by_key = {title.item.key: title for title in titles.summarize_titles(export)}
    assert len(by_key) == 5
    show = by_key[SHOW_KEY]
    # The special doesn't count as progress, and the rewatched pilot counts once.
    assert (len(show.plays), show.episodes_watched, show.rating) == (4, 2, 9)
    assert formatting.format_progress(show) == "2/6"
    assert formatting.format_progress(by_key[("show", 102)]) == "1/?"
    assert by_key[("show", 102)].last_watched is None
    rated_only = by_key[("movie", 13)]
    assert (rated_only.plays, rated_only.rating) == ([], 4)


def plays_at(*hours: float | None, item_id: int = 1) -> list[models.Play]:
    """Return plays of one movie at these hours after a start time, newest first."""
    item = models.Item("movie", "Example", 2020, item_id, item_id)
    start = datetime(2026, 1, 1, 22, tzinfo=timezone.utc)
    plays = [
        models.Play(item_id * 100 + n, item, None if h is None else start + timedelta(hours=h), "watch")
        for n, h in enumerate(hours)
    ]
    return sorted(plays, key=loader.play_sort_value, reverse=True)


@pytest.mark.parametrize(
    ("hours", "window", "kept"),
    [
        ((0, 0.5), 3, [0]),
        ((0, 3), 3, [0]),
        ((0, 3.1), 3, [1, 0]),
        ((0, 2, 4), 3, [2, 0]),  # the third is too far from the first, so it's a new play
        ((0, 0.5, 24, 24.5), 3, [2, 0]),
        ((0, 0.5), 0, [1, 0]),
        ((None, None, 0), 3, [2, 1, 0]),
    ],
)
def test_merge_repeats(hours, window, kept) -> None:
    merged = repeats.merge_repeats(models.Export(plays_at(*hours)), window)
    assert [play.id - 100 for play in merged.plays] == kept
    assert len(merged.plays) + sum(len(play.repeats) for play in merged.plays) == len(hours)


def test_merge_repeats_keeps_other_items_apart_and_counts_one_play() -> None:
    plays = plays_at(0, 0.5) + plays_at(0.2, item_id=2)
    export = models.Export(sorted(plays, key=loader.play_sort_value, reverse=True))
    merged = repeats.merge_repeats(export, 3)
    assert [play.id for play in merged.plays] == [200, 100]
    assert len(export.plays) == 3
    assert [len(title.plays) for title in titles.summarize_titles(merged)] == [1, 1]
    text = details.play_details_text(merged, merged.plays[1], "UTC")
    assert "Also logged: 2026-01-01 22:30 (Marked as watched)" in text
    assert "Times watched: 1" in text


def test_date_filter_uses_known_dates_only(export) -> None:
    after = datetime(2026, 3, 1, tzinfo=timezone.utc)
    assert [i for i, _ in search.search_plays(export, "", ZONE, after=after)] == [1, 2]
    assert [i for i, _ in search.search_plays(export, "", ZONE, before=after)] == [3]
    assert [i for i, _ in search.search_plays(export, "PILOT harbor", ZONE)] == [2, 5]
    assert [i for i, _ in search.search_plays(export, "", ZONE, kind="movie", min_rating=5)] == [3, 4]


def test_exact_title_wins_over_partial_matches(export) -> None:
    summaries = titles.summarize_titles(export)
    summaries.append(titles.TitleSummary(models.Item("movie", "Example", None, 99, 99)))
    assert [t.item.trakt_id for t in search.find_titles(summaries, "example")] == [99]
    assert [t.item.trakt_id for t in search.find_titles(summaries, "exam")] == [11, 99]


@pytest.mark.parametrize("module", ["export_inspector.trakt", "export_inspector.trakt.cli"])
def test_cli_commands(module, zip_path) -> None:
    info = run_cli("info", str(zip_path), module=module)
    assert (info.returncode, info.stderr) == (0, "")
    assert info.stdout.startswith("Plays: 8\n")
    assert "Without a date: 5" in info.stdout


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["search", "pilot", "--limit", "1"], "[2] 2026-03-02 00:30  Sample Harbor (2019) S01E01 Pilot"),
        (["search", "--after", "2026-03-02", "--timezone", "UTC"], "Showing 1 of 1"),
        (["titles", "--type", "show"], "Showing 2 of 2"),
        (["lists", "alice"], "watchlist #1  Unseen Sample (2024) [show]"),
        (["search", "--type", "episode", "pilot"], "S01E01 Pilot"),
        (["titles", "--type", "show", "harbor"], "Showing 1 of 1"),
        (["show", "3"], "Your rating: 8/10"),
        (["search", "--merge-hours", "0"], "Showing 8 of 8"),
        (["show", "harbor"], "S01E01 Pilot  2026-03-02 00:30  (2 plays)"),
        (["show", "e"], "titles match. Use a longer name:"),
    ],
)
def test_cli_output(args, expected) -> None:
    result = run_cli(args[0], str(FIXTURE), *args[1:])
    assert (result.returncode, result.stderr) == (0, "")
    assert expected in result.stdout


@pytest.mark.parametrize(
    ("args", "error"),
    [
        (["show", "nope"], "No play or title found: nope"),
        (["show", "0"], "No play or title found: 0"),
        (["show", "2019"], "No play or title found: 2019"),
        (["search", "--timezone", "Nowhere/Town"], "Unknown timezone"),
        (["search", "--after", "yesterday"], "Invalid date"),
        (["search", "--merge-hours=-1"], "Expected a number from 1"),
        (["search", "--min-rating", "11"], "Ratings go from 1 to 10"),
    ],
)
def test_cli_errors(args, error) -> None:
    result = run_cli(args[0], str(FIXTURE), *args[1:])
    assert result.returncode != 0
    assert error in result.stderr
    assert "Traceback" not in result.stderr
