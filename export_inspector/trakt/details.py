"""Detail texts for plays, titles and list entries, shared by the CLI and the GUI."""

from __future__ import annotations

from collections import defaultdict

from export_inspector.trakt.formatting import (
    format_date,
    format_episode,
    format_progress,
    format_rating,
    format_title,
)
from export_inspector.trakt.models import Export, ListEntry, Play
from export_inspector.trakt.titles import TitleSummary

ACTIONS = {"watch": "Marked as watched", "checkin": "Check-in", "scrobble": "Scrobbled by a player"}


def format_action(play: Play) -> str:
    return ACTIONS.get(play.action, play.action or "-")


def imdb_lines(imdb_id: str) -> list[str]:
    return [f"IMDb: https://www.imdb.com/title/{imdb_id}/"] if imdb_id else []


def rating_line(export: Export, key: tuple[str, int], label: str, timezone_name: str) -> str:
    rating = export.ratings.get(key)
    if rating is None:
        return f"{label}: -"
    return f"{label}: {rating.rating}/10 ({format_date(rating.rated_at, timezone_name)})"


def play_details_text(export: Export, play: Play, timezone_name: str) -> str:
    """Return the details of one play in the history."""
    item = play.item
    times = sum(other.item.key == item.key for other in export.plays)
    lines = [f"Title: {format_title(item)}", f"Type: {item.kind.capitalize()}"]
    if item.kind == "episode":
        lines.append(f"Episode: {format_episode(item)}")
    lines += [
        f"Watched: {format_date(play.watched_at, timezone_name)}",
        f"Added as: {format_action(play)}",
        *(
            f"Also logged: {format_date(repeat.watched_at, timezone_name)} ({format_action(repeat)})"
            for repeat in play.repeats
        ),
        f"Times watched: {times}",
        rating_line(export, item.key, "Your rating", timezone_name),
    ]
    if item.kind != "movie":
        lines.append(rating_line(export, item.title_key, "Your show rating", timezone_name))
    return "\n".join(lines + imdb_lines(item.imdb_id))


def title_details_text(export: Export, title: TitleSummary, timezone_name: str) -> str:
    """Return the details of a movie or show, with a show's watched episodes by season."""
    item = title.item
    lines = [f"Title: {format_title(item)}", f"Type: {item.kind.capitalize()}"]
    if item.kind == "show":
        lines.append(f"Episodes watched: {format_progress(title)}")
    lines += [
        f"Plays: {len(title.plays)}",
        f"First watched: {format_date(title.first_watched, timezone_name, '-')}",
        f"Last watched: {format_date(title.last_watched, timezone_name, '-')}",
        rating_line(export, item.key, "Your rating", timezone_name),
    ]
    undated = sum(play.watched_at is None for play in title.plays)
    if undated:
        lines.append(f"Plays without a date: {undated}")
    names = sorted({entry.list_name for entry in export.list_entries if entry.item.key == item.key})
    if names:
        lines.append(f"On lists: {', '.join(names)}")
    lines += imdb_lines(item.imdb_id)
    if item.kind == "show":
        lines += episode_lines(export, title, timezone_name)
    elif len(title.plays) > 1:
        lines += ["", "Watched:"]
        lines += [f"  {format_date(play.watched_at, timezone_name)}" for play in title.plays]
    return "\n".join(lines)


def episode_lines(export: Export, title: TitleSummary, timezone_name: str) -> list[str]:
    """Return the show's watched episodes by season, each with its plays and rating."""
    seasons: dict[int, dict[int, list[Play]]] = defaultdict(lambda: defaultdict(list))
    for play in title.plays:
        seasons[play.item.season or 0][play.item.number or 0].append(play)
    lines = []
    for season, episodes in sorted(seasons.items()):
        lines += ["", f"Season {season}" if season else "Specials"]
        for _number, plays in sorted(episodes.items()):
            line = f"  {format_episode(plays[0].item)}  {format_date(plays[0].watched_at, timezone_name)}"
            if len(plays) > 1:
                line += f"  ({len(plays)} plays)"
            rating = export.rating_of(plays[0].item.key)
            if rating is not None:
                line += f"  {format_rating(rating)}/10"
            lines.append(line)
    return lines


def list_entry_details_text(
    export: Export, entry: ListEntry, title: TitleSummary | None, timezone_name: str
) -> str:
    """Return the details of a list entry, then those of its title if it was watched or rated."""
    lines = [
        f"List: {entry.list_name}",
        f"Rank: {entry.rank}",
        f"Added: {format_date(entry.listed_at, timezone_name)}",
    ]
    if entry.notes:
        lines.append(f"Notes: {entry.notes}")
    lines.append("")
    if title is not None:
        return "\n".join(lines) + "\n" + title_details_text(export, title, timezone_name)
    lines += [f"Title: {format_title(entry.item)}", f"Type: {entry.item.kind.capitalize()}"]
    if format_episode(entry.item):
        lines.append(f"Episode: {format_episode(entry.item)}")
    lines.append("Not watched")
    return "\n".join(lines + imdb_lines(entry.item.imdb_id))
