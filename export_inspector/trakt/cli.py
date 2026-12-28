"""The `trakt-export` command: info, search, titles, lists and show."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from export_inspector.arguments import parse_args_with_query
from export_inspector.matching import matches_query
from export_inspector.trakt.details import play_details_text, title_details_text
from export_inspector.trakt.formatting import (
    format_date,
    format_item,
    format_progress,
    format_rating,
    format_title,
)
from export_inspector.trakt.loader import load_export
from export_inspector.trakt.models import Export
from export_inspector.trakt.repeats import DEFAULT_MERGE_HOURS, merge_repeats
from export_inspector.trakt.search import (
    find_titles,
    list_entry_search_blob,
    search_plays,
    title_search_blob,
)
from export_inspector.trakt.titles import TitleSummary, summarize_titles

DEFAULT_TIMEZONE = "Europe/Stockholm"
TITLE_SORTS = {
    "title": (lambda title: (title.item.title.lower(), title.item.year or 0), False),
    "plays": (lambda title: len(title.plays), True),
    "rating": (lambda title: title.rating or 0, True),
    "watched": (lambda title: title.last_watched.timestamp() if title.last_watched else 0.0, True),
}


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"Expected a number from 1, not '{value}'.")
    return number


def hours_value(value: str) -> int:
    if value == "0":
        return 0
    return positive_int(value)


def rating_value(value: str) -> int:
    number = positive_int(value)
    if number > 10:
        raise argparse.ArgumentTypeError("Ratings go from 1 to 10.")
    return number


def timezone_name(value: str) -> str:
    try:
        ZoneInfo(value)
    except Exception as exc:  # which error depends on the name
        raise argparse.ArgumentTypeError(f"Unknown timezone '{value}'.") from exc
    return value


def date_value(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date '{value}'. Expected format: YYYY-MM-DD."
        ) from exc


def parse_args() -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("input", type=Path, help="Trakt export ZIP, or a folder with its files.")
    common.add_argument(
        "--timezone",
        type=timezone_name,
        default=DEFAULT_TIMEZONE,
        help=f"Timezone for dates. Default: {DEFAULT_TIMEZONE}.",
    )
    common.add_argument(
        "--merge-hours",
        type=hours_value,
        default=DEFAULT_MERGE_HOURS,
        help="Count the same movie or episode logged again within this many hours as one play. "
        f"0 keeps all. Default: {DEFAULT_MERGE_HOURS}.",
    )
    limit = argparse.ArgumentParser(add_help=False)
    limit.add_argument(
        "--limit", type=positive_int, default=20, help="Number of rows to show. Default: 20."
    )

    parser = argparse.ArgumentParser(
        prog="trakt-export", description="Inspect the watched history, ratings and lists of Trakt."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    info = commands.add_parser("info", parents=[common], help="Show totals and top lists.")
    info.add_argument("--top", type=positive_int, default=10, help="Length of the top lists.")

    search = commands.add_parser(
        "search", parents=[common, limit], help="Search the watched history, newest first."
    )
    search.add_argument("query", nargs="?", default="", help="Words in the title or episode.")
    search.add_argument("--type", choices=("movie", "episode"), help="Only movies or episodes.")
    search.add_argument("--after", type=date_value, help="On or after YYYY-MM-DD.")
    search.add_argument("--before", type=date_value, help="Before YYYY-MM-DD.")
    search.add_argument("--min-rating", type=rating_value, help="Rated at least this, 1-10.")

    titles = commands.add_parser(
        "titles", parents=[common, limit], help="List watched or rated movies and shows."
    )
    titles.add_argument("query", nargs="?", default="", help="Words in the title.")
    titles.add_argument("--type", choices=("movie", "show"), help="Only movies or shows.")
    titles.add_argument("--min-rating", type=rating_value, help="Rated at least this, 1-10.")
    titles.add_argument("--sort", choices=tuple(TITLE_SORTS), default="title", help="Sort order.")

    lists = commands.add_parser(
        "lists", parents=[common, limit], help="Show the watchlist, favorites and other lists."
    )
    lists.add_argument("query", nargs="?", default="", help="Words in the title or list name.")

    show = commands.add_parser("show", parents=[common], help="Show one play or title in detail.")
    show.add_argument("target", help="A number from search, or a movie or show title.")
    return parse_args_with_query(parser)


def print_limited(rows: list[str], limit: int) -> None:
    for row in rows[:limit]:
        print(row)
    print(f"\nShowing {min(limit, len(rows))} of {len(rows)}")


def title_line(title: TitleSummary, timezone: str) -> str:
    progress = f"  {format_progress(title)} episodes" if title.item.kind == "show" else ""
    return (
        f"{title.item.kind:5}  {format_title(title.item)}{progress}  plays {len(title.plays)}"
        f"  rating {format_rating(title.rating)}  last {format_date(title.last_watched, timezone, '-')}"
    )


def run_info(export: Export, args: argparse.Namespace) -> None:
    titles = summarize_titles(export)
    dates = [play.watched_at for play in export.plays if play.watched_at]
    kinds = Counter(play.item.kind for play in export.plays)
    watched = Counter(title.item.kind for title in titles if title.plays)
    print(f"Plays: {len(export.plays)}")
    print(f"  Movies: {kinds['movie']} ({watched['movie']} different)")
    print(f"  Episodes: {kinds['episode']} (from {watched['show']} shows)")
    print(f"  Without a date: {len(export.plays) - len(dates)}")
    if dates:
        first, last = min(dates), max(dates)
        print(f"  Dated: {format_date(first, args.timezone)} to {format_date(last, args.timezone)}")
    ratings = [rating.rating for rating in export.ratings.values()]
    print(f"Ratings: {len(ratings)}")
    if ratings:
        print(f"  Average: {sum(ratings) / len(ratings):.1f}")
        counts = Counter(ratings)
        print("  " + "  ".join(f"{value}: {counts[value]}" for value in sorted(counts, reverse=True)))
    list_counts = Counter(entry.list_name for entry in export.list_entries)
    print(f"Lists: {len(list_counts)}")
    for name, count in sorted(list_counts.items()):
        print(f"  {name}: {count}")
    shows = sorted(
        (title for title in titles if title.item.kind == "show" and title.plays),
        key=lambda title: -len(title.plays),
    )
    if shows:
        print("\nMost watched shows:")
        for title in shows[: args.top]:
            print(f"  {len(title.plays):4}  {format_title(title.item)}")


def run_search(export: Export, args: argparse.Namespace) -> None:
    zone = ZoneInfo(args.timezone)
    found = search_plays(
        export,
        args.query,
        args.timezone,
        kind=args.type,
        after=args.after and args.after.replace(tzinfo=zone),
        before=args.before and args.before.replace(tzinfo=zone),
        min_rating=args.min_rating,
    )
    rows = []
    for index, play in found:
        rating = export.rating_of(play.item.key)
        suffix = "" if rating is None else f"  {rating}/10"
        rows.append(
            f"[{index}] {format_date(play.watched_at, args.timezone):16}  "
            f"{format_item(play.item)}{suffix}"
        )
    print_limited(rows, args.limit)


def run_titles(export: Export, args: argparse.Namespace) -> None:
    key, reverse = TITLE_SORTS[args.sort]
    titles = [
        title
        for title in summarize_titles(export)
        if (not args.type or title.item.kind == args.type)
        and (args.min_rating is None or (title.rating or 0) >= args.min_rating)
        and matches_query(title_search_blob(title, args.timezone), args.query)
    ]
    titles.sort(key=key, reverse=reverse)
    print_limited([title_line(title, args.timezone) for title in titles], args.limit)


def run_lists(export: Export, args: argparse.Namespace) -> None:
    rows = [
        f"{entry.list_name} #{entry.rank}  {format_item(entry.item)} [{entry.item.kind}]  "
        f"added {format_date(entry.listed_at, args.timezone)}"
        for entry in export.list_entries
        if matches_query(list_entry_search_blob(entry, args.timezone), args.query)
    ]
    print_limited(rows, args.limit)


def run_show(export: Export, args: argparse.Namespace) -> None:
    titles = find_titles(summarize_titles(export), args.target)
    if args.target.isdigit():
        # Some titles hold a number, such as "1917". Don't take a too high play number for a year.
        titles = [title for title in titles if args.target in title.item.title]
    if args.target.isdigit() and 1 <= int(args.target) <= len(export.plays):
        print(play_details_text(export, export.plays[int(args.target) - 1], args.timezone))
    elif not titles or not args.target.strip():
        raise SystemExit(f"No play or title found: {args.target}")
    elif len(titles) == 1:
        print(title_details_text(export, titles[0], args.timezone))
    else:
        print(f"{len(titles)} titles match. Use a longer name:")
        for title in titles:
            print(f"  {format_title(title.item)} [{title.item.kind}]")


COMMANDS = {
    "info": run_info,
    "search": run_search,
    "titles": run_titles,
    "lists": run_lists,
    "show": run_show,
}


def main() -> None:
    """Entry point of the `trakt-export` script."""
    args = parse_args()
    export = merge_repeats(load_export(args.input), args.merge_hours)
    COMMANDS[args.command](export, args)


if __name__ == "__main__":
    main()
