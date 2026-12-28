"""Sort the yes/no columns of a Steam CSV into groups.

The export puts platforms, features, VR support, accessibility, languages and tags after
each other without marking where a group starts, and each group can be left out. All but
the tags are known here by name; the rest are tags.
"""

from __future__ import annotations

from collections.abc import Sequence

from export_inspector.steam.models import GROUPS


def names(text: str) -> frozenset[str]:
    return frozenset(name.strip() for name in text.replace("\n", ",").split(",") if name.strip())


KNOWN_COLUMNS = {
    "platforms": names("win, mac, linux, steamos, steam deck, steam machine, steam frame"),
    "features": names(
        """ai generated, co-op, co-op any, commentary available, controller support any
        cross-platform multiplayer, downloadable content, early access, family sharing
        full controller support, geforce now, has demo, hdr available, in-app purchases
        includes level editor, includes source sdk, lan co-op, lan pvp, local co-op, mature
        mmo, mods, multi-player, multiplayer any, online co-op, online multi-player
        online pvp, partial controller support, profile features limited, ps4 controllers
        ps5 controllers, remote play any, remote play on phone, remote play on tablet
        remote play on tv, remote play together, shared/split screen
        shared/split screen co-op, shared/split screen pvp, single-player, stats
        steam achievements, steam cloud, steam input api, steam leaderboards, steam timeline
        steam trading cards, steam turn notifications, steam workshop, steamvr collectibles
        tracked controller support, valve anti-cheat enabled, wsgf 4k, wsgf mm, wsgf uw
        wsgf ws"""
    ),
    "vr": names("vr any, vr only, vr supported"),
    "accessibility": names(
        """adjustable difficulty, adjustable text size, camera comfort, color alternatives
        custom volume controls, keyboard only option, mouse only option, narrated game menus
        playable at your own pace, playable without quick time events, save anytime
        stereo sound, subtitle options, surround sound, touch only option"""
    ),
    "languages": names(
        """afrikaans, arabic, basque, belarusian, bulgarian, catalan, croatian, czech, danish
        dutch, english, estonian, finnish, french, galician, georgian, german, greek, hebrew
        hindi, hungarian, indonesian, irish, italian, japanese, kazakh, korean, latvian
        lithuanian, norwegian, persian, polish, portuguese, portuguese - brazil
        portuguese - portugal, portuguese-brazil, romanian, russian, serbian
        simplified chinese, slovak, slovenian, spanish, spanish - latin america
        spanish - spain, swedish, thai, traditional chinese, turkish, ukrainian, vietnamese
        welsh"""
    ),
}
# Steam also has tags with these names, so they don't show which group a column is in.
ALSO_TAGS = names(
    "co-op, early access, local co-op, mature, online co-op, steam machine, vr only"
)


def group_columns(headers: Sequence[str]) -> list[str]:
    """Return the group of each yes/no column, given all of them in the order of the file.

    A name the app doesn't know yet belongs to the group around it, as long as a column
    that can't be a tag follows. After the last such column everything unknown is a tag.
    A name that can also be a tag needs a column that shows that its other group is there.
    """
    included = {
        group for group, known in KNOWN_COLUMNS.items() if not (known - ALSO_TAGS).isdisjoint(headers)
    }
    last_known = max(
        (
            headers.index(name)
            for known in KNOWN_COLUMNS.values()
            for name in known - ALSO_TAGS
            if name in headers
        ),
        default=-1,
    )
    groups: list[str] = []
    seen: set[str] = set()
    current = 0
    for position, name in enumerate(headers):
        later = (
            index
            for index, group in enumerate(GROUPS)
            if index >= current and group in included and name in KNOWN_COLUMNS[group]
        )
        found = None if name in seen else next(later, None)
        if found is not None:
            current = found
        elif position > last_known:
            current = GROUPS.index("tags")
        seen.add(name)
        groups.append(GROUPS[current])
    return groups
