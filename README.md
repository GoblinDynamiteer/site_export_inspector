# Export Inspector

Local desktop and command-line tools for inspecting personal data exports.

The project started as a Facebook/Messenger export inspector and now also
includes tools for Gmail/Google Takeout mbox files, Untappd history exports,
Runkeeper activity exports, Trakt exports, and Steam library exports. It is designed for local use: point it at exports
you already downloaded, inspect/search them on your machine, and keep the raw
personal data out of this repository.

## Requirements

- Python 3.12 or newer.
- [`uv`](https://docs.astral.sh/uv/) is recommended for running the tools from a
  checkout.
- [jutils](https://github.com/GoblinDynamiteer/jutils) is needed for the GUI's themes. It is
  installed from GitHub; the `jutils` on PyPI is another project.
- PySide6 is needed for the desktop GUI. The CLI tools are otherwise mostly
  standard-library Python.

## Quick Start

Clone the repo and run commands from the project directory:

```bash
git clone https://github.com/GoblinDynamiteer/site_export_inspector.git
cd site_export_inspector
uv run untappd-export --help
```

To install editable command wrappers into a virtual environment instead:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
```

After installation, the console scripts are:

| Script | Purpose |
| --- | --- |
| `messenger-chat` | Render and search Facebook Messenger thread exports. |
| `google-mail` | Inspect, search, show, and index Gmail mbox exports. |
| `untappd-export` | Inspect, search, and show Untappd JSON check-ins. |
| `runkeeper-export` | Inspect, search, show, and map Runkeeper activity exports. |
| `trakt-export` | Inspect, search, and show Trakt history, ratings, and lists. |
| `steam-export` | Inspect, search, and show the games of a Steam library. |
| `export-inspector` | Launch the desktop GUI. |

The examples below use `uv run <script> ...` so they work directly from a
checkout without installation.

## Untappd CLI

Untappd exports are JSON files containing check-in history.

Show summary stats and top lists:

```bash
uv run untappd-export info ~/Downloads/untappd_history_export.json
```

Show a larger top-N report:

```bash
uv run untappd-export info ~/Downloads/untappd_history_export.json --top 25
```

Focus the report on one beer or venue:

```bash
uv run untappd-export info ~/Downloads/untappd_history_export.json --beer-count "Utah DIPA"
uv run untappd-export info ~/Downloads/untappd_history_export.json --venue-count "Untappd at Home"
```

Search check-ins:

```bash
uv run untappd-export search ~/Downloads/untappd_history_export.json "west coast" --limit 10
```

Filter and sort search results:

```bash
uv run untappd-export search ~/Downloads/untappd_history_export.json \
  --brewery "Omnipollo" \
  --min-rating 4 \
  --sort rating-desc
```

Show one check-in in full. The identifier can be the check-in number printed by
`search` or a raw Untappd `checkin_id`.

```bash
uv run untappd-export show ~/Downloads/untappd_history_export.json 3927
```

## Gmail CLI

Gmail exports usually come from Google Takeout as an `.mbox` file.

Show mailbox stats:

```bash
uv run google-mail info ~/Downloads/Takeout/Mail/All\ mail\ Including\ Spam\ and\ Trash.mbox
```

Search a raw mbox:

```bash
uv run google-mail search ~/Downloads/mail.mbox invoice --from example.com --limit 20
```

Build a SQLite full-text index for faster repeated searches:

```bash
uv run google-mail index ~/Downloads/mail.mbox gmail_index.sqlite
```

Search the index:

```bash
uv run google-mail search gmail_index.sqlite "renewal notice" --after 2024-01-01
```

Show a full message by the message index printed by `search`:

```bash
uv run google-mail show gmail_index.sqlite 12345
```

Useful options include `--from`, `--to`, `--subject`, `--label`, `--after`,
`--before`, `--any`, `--headers-only`, `--timezone`, and `--no-ansi`.

## Runkeeper CLI

Runkeeper inputs can be either one export ZIP or a directory containing multiple
ZIP exports. Directory mode recursively loads `*.zip` files.

Show activity stats:

```bash
uv run runkeeper-export info ~/Downloads/runkeeper-export.zip
uv run runkeeper-export info ~/Downloads/runkeeper-exports/
```

Search activities:

```bash
uv run runkeeper-export search ~/Downloads/runkeeper-exports/ run --after 2025-01-01
```

Filter by type, distance, duration, and sort order:

```bash
uv run runkeeper-export search ~/Downloads/runkeeper-exports/ \
  --type Running \
  --min-distance 5 \
  --sort pace-asc
```

Show one activity by numeric index or GPX file name:

```bash
uv run runkeeper-export show ~/Downloads/runkeeper-exports/ 42
uv run runkeeper-export show ~/Downloads/runkeeper-exports/ 2026-04-22-072752.gpx
```

Generate an HTML activity map:

```bash
uv run runkeeper-export map ~/Downloads/runkeeper-exports/ 42 -o runkeeper-map.html
```

Serve or open the map through local HTTP so map tiles load correctly:

```bash
uv run runkeeper-export map ~/Downloads/runkeeper-exports/ 42 --serve
uv run runkeeper-export map ~/Downloads/runkeeper-exports/ 42 --open
```

## Trakt CLI

Trakt input can be the export ZIP or a folder with its extracted JSON files. The
tools read the watched history, ratings, and lists. The account settings in the
export are never opened.

Show totals and the most watched shows:

```bash
uv run trakt-export info ~/Downloads/trakt-export.zip
```

Search the watched history, newest first:

```bash
uv run trakt-export search ~/Downloads/trakt-export.zip "pilot" --type episode
uv run trakt-export search ~/Downloads/trakt-export.zip --after 2026-01-01 --min-rating 8
```

List movies and shows, or the watchlist, favorites, and other lists:

```bash
uv run trakt-export titles ~/Downloads/trakt-export.zip --type show --sort plays
uv run trakt-export lists ~/Downloads/trakt-export.zip
```

Show one play by its number in the search results, or a movie or show by title:

```bash
uv run trakt-export show ~/Downloads/trakt-export.zip 42
uv run trakt-export show ~/Downloads/trakt-export.zip "Example Show"
```

Plays that Trakt has no date for are shown as `Unknown`.

Trakt can log one viewing twice, such as a check-in and then as watched. The same
movie or episode logged again within 3 hours counts as one play. Change that with
`--merge-hours`, where `0` keeps every play, or on the Trakt settings page in the GUI.

## Steam CLI

Steam input is the CSV file from <https://www.lorenzostanco.com/lab/steam/>. Open your
library there and use `Export to CSV`. The file holds only the games shown on the site,
so clear its filters first to get the whole library. Commas and semicolons both work, and
so does leaving out some of the columns.

Show totals, the most played games, and the most common tags:

```bash
uv run steam-export info ~/Downloads/steam-library.csv
```

Search and filter games. Repeat `--tag`, `--feature`, `--platform`, or `--language` to
require several:

```bash
uv run steam-export search ~/Downloads/steam-library.csv "quest" --sort hours
uv run steam-export search ~/Downloads/steam-library.csv --unplayed --tag puzzle --platform linux
```

Filter on scores with `--min-metascore`, `--min-userscore`, `--min-wilsonscore`, or
`--min-sdbrating`:

```bash
uv run steam-export search ~/Downloads/steam-library.csv --unplayed --min-metascore 85
```

Show one game by its app ID from the search results, or by name:

```bash
uv run steam-export show ~/Downloads/steam-library.csv "Example Quest"
```

Games without hours in the file count as not played.

## Messenger CLI

Messenger input can be a single `message_*.json` file, a Facebook export ZIP, or
a directory containing JSON files and/or ZIPs.

Render a readable chat history:

```bash
uv run messenger-chat ~/Downloads/facebook-export.zip
```

Show stats only:

```bash
uv run messenger-chat ~/Downloads/facebook-export.zip --info
```

Search and filter by date:

```bash
uv run messenger-chat ~/Downloads/facebook-export.zip \
  --search "project dinner" \
  --from 2022-01-01 \
  --until 2022-12-31
```

Write output to a text file:

```bash
uv run messenger-chat ~/Downloads/facebook-export.zip -o chat.txt
```

Use `--pager` for interactive message-by-message reading, `--any` to match any
search term, `--gap-hours` to control gap markers, and `--no-ansi` to disable
terminal highlighting.

## Desktop GUI

Launch the GUI from a checkout:

```bash
uv run python -m export_inspector
```

Or, after installing the package:

```bash
export-inspector
```

The GUI has one tab per export type. On the first start it asks which exports
you have; turn them on or off later in `File > Settings`. Each source has its own
settings page there with its path, timezone and other options, also reachable
with `Source settings…` in the tab. Press `Load` in the tab to read the export.

`Choose theme…` in `File > Settings > Appearance` opens the theme picker from
[jutils](https://github.com/GoblinDynamiteer/jutils), with light and dark themes and
your own. The Runkeeper map follows the theme and the text size.

The Google Mail tab can load
Gmail `.mbox` files or generated SQLite indexes, filter messages live, show a
message table with details below, and convert an `.mbox` to SQLite with
`Convert mbox…` on its settings page, after asking where to save it. The Untappd
tab can load a JSON export, filter check-ins,
inspect details, preview photos, and browse aggregate views for beers,
breweries, and venues. The Trakt tab shows the watched history, movies, shows
with their watched episodes, and lists. The Steam tab shows the games with hours,
scores, and release dates, and filters them by name, played or not, platform,
feature, language, and tag. Click a score, tag, or any other chip in a game's details to
filter on it too; a score shows the games with that score or higher. Press `Posters` to
show the games as a grid of posters, in the table's sort order. Posters are downloaded from
Steam only if you turn that on in the Steam settings; see [Data Privacy](#data-privacy).

### Untappd Check-ins

![Untappd check-ins table with details and photo preview](img/screenshot_untappd_check_ins.png)

### Untappd Beers

![Untappd beers aggregate tab filtered by beer text](img/screenshot_untappd_beers_filtered.png)

### Untappd Breweries

![Untappd breweries aggregate tab sorted by total had](img/screenshot_untappd_breweres_sorted_by_total_had.png)

## Data Privacy

Personal export files can contain highly sensitive data. Keep exports and
generated indexes out of git, especially:

- Facebook/Messenger ZIPs and extracted JSON files.
- Gmail `.mbox` files and generated SQLite indexes.
- Untappd JSON exports.
- Runkeeper ZIPs, GPX files, photos, and generated map files.
- Trakt ZIPs and extracted JSON files. They also hold account settings.
- Steam library CSV files. Their default name can hold your Steam user name.

Downloading Steam posters is off by default. When it is on, the app asks Steam's public
servers for the images of the games you look at, so they can see which games those are. No
login is used. The images are kept in `export_inspector/steam_posters` in your cache folder
(`~/.cache` on Linux), and can be deleted at any time.

The tools are intended to run locally against files you provide. Do not commit
private exports or command output containing personal data.

## Troubleshooting

If `python3` fails with syntax or import errors, check the interpreter version:

```bash
python3 --version
uv run python --version
```

Use Python 3.12 or newer. Running through `uv run python ...` is usually the
simplest way to let `uv` select a compatible interpreter.

For command-specific options:

```bash
uv run untappd-export --help
uv run google-mail --help
uv run runkeeper-export --help
uv run trakt-export --help
uv run steam-export --help
uv run messenger-chat --help
```
