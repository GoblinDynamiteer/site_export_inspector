"""The `steam-export` command: info, search and show."""

from __future__ import annotations

import argparse
from difflib import get_close_matches
from pathlib import Path

from export_inspector.arguments import parse_args_with_query
from export_inspector.steam.details import game_details_text
from export_inspector.steam.formatting import (
    SCORE_TITLES,
    format_flag,
    format_hours,
    format_number,
)
from export_inspector.steam.loader import load_library
from export_inspector.steam.models import Library
from export_inspector.steam.search import SORTS, find_games, search_games, sort_games

FLAG_OPTIONS = {
    "platform": "platforms",
    "feature": "features",
    "language": "languages",
    "tag": "tags",
}


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"Expected a number from 1, not '{value}'.")
    return number


def parse_args() -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("input", type=Path, help="Steam library CSV.")

    parser = argparse.ArgumentParser(
        prog="steam-export",
        description="Inspect a Steam library CSV from https://www.lorenzostanco.com/lab/steam/.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    info = commands.add_parser("info", parents=[common], help="Show totals and top lists.")
    info.add_argument("--top", type=positive_int, default=10, help="Length of the top lists.")

    search = commands.add_parser("search", parents=[common], help="Search and filter the games.")
    search.add_argument("query", nargs="?", default="", help="Words in the name.")
    played = search.add_mutually_exclusive_group()
    played.add_argument(
        "--played", action="store_true", default=None, help="Only games with hours."
    )
    played.add_argument(
        "--unplayed", action="store_false", dest="played", help="Only games without hours."
    )
    for option in FLAG_OPTIONS:
        search.add_argument(
            f"--{option}",
            action="append",
            default=[],
            help=f"Only games with this {option}. Repeat it to require several.",
        )
    for score, title in SCORE_TITLES.items():
        search.add_argument(
            f"--min-{score}", type=positive_int, metavar="N", help=f"{title} of at least N."
        )
    search.add_argument("--sort", choices=tuple(SORTS), default="name", help="Sort order.")
    search.add_argument(
        "--limit", type=positive_int, default=20, help="Number of games to show. Default: 20."
    )

    show = commands.add_parser("show", parents=[common], help="Show one game in detail.")
    show.add_argument("target", help="The app ID from search, or a name.")
    return parse_args_with_query(parser)


def flag_name(library: Library, option: str, value: str) -> str:
    """Return the column name for an option value, or exit with suggestions if none has it."""
    group = FLAG_OPTIONS[option]
    known = {format_flag(group, name).lower(): name for name in library.counts(group)}
    known.update({name: name for name in library.counts(group)})
    wanted = value.strip().lower()
    if wanted in known:
        return known[wanted]
    similar = get_close_matches(wanted, known, n=3)
    hint = f" Did you mean: {', '.join(similar)}?" if similar else ""
    raise SystemExit(f"No game has the {option} '{value}'.{hint}")


def run_info(library: Library, args: argparse.Namespace) -> None:
    games = library.games
    played = [game for game in games if game.played]
    dates = [game.release_date for game in games if game.release_date]
    print(f"Games: {len(games)}")
    print(f"  Played: {len(played)}")
    print(f"  Without hours: {len(games) - len(played)}")
    print(f"Total time: {format_hours(sum(game.hours for game in played))}")
    if dates:
        print(f"Released: {min(dates)} to {max(dates)}")
    platforms = library.counts("platforms")
    if platforms:
        print("Platforms:")
        for name, count in platforms.most_common():
            print(f"  {count:5}  {format_flag('platforms', name)}")
    if played:
        print("\nMost played:")
        for game in sort_games(played, "hours")[: args.top]:
            print(f"  {format_hours(game.hours):>9}  {game.name}")
    tags = library.counts("tags")
    if tags:
        print("\nMost common tags:")
        for name, count in tags.most_common(args.top):
            print(f"  {count:5}  {name}")


def run_search(library: Library, args: argparse.Namespace) -> None:
    flags = {
        group: [flag_name(library, option, value) for value in getattr(args, option)]
        for option, group in FLAG_OPTIONS.items()
    }
    minimums = {
        score: lowest
        for score in SCORE_TITLES
        if (lowest := getattr(args, f"min_{score}")) is not None
    }
    found = [game for _, game in search_games(library, args.query, args.played, flags, minimums)]
    for game in sort_games(found, args.sort)[: args.limit]:
        print(
            f"[{game.app_id}] {game.name}  {format_hours(game.hours)}"
            f"  released {game.release_date or '-'}  metascore {format_number(game.metascore)}"
            f"  user score {format_number(game.userscore)}"
        )
    print(f"\nShowing {min(args.limit, len(found))} of {len(found)}")


def run_show(library: Library, args: argparse.Namespace) -> None:
    games = find_games(library, args.target)
    if not games:
        raise SystemExit(f"No game found: {args.target}")
    if len(games) == 1:
        print(game_details_text(games[0]))
        return
    print(f"{len(games)} games match. Use an app ID:")
    for game in games:
        print(f"  [{game.app_id}] {game.name}")


COMMANDS = {"info": run_info, "search": run_search, "show": run_show}


def main() -> None:
    """Entry point of the `steam-export` script."""
    args = parse_args()
    COMMANDS[args.command](load_library(args.input), args)


if __name__ == "__main__":
    main()
