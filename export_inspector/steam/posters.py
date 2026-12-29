"""Where the images of a game are on Steam's public servers. Downloads nothing itself."""

from __future__ import annotations

import json
from urllib.parse import quote

IMAGE_URL = "https://shared.fastly.steamstatic.com/store_item_assets/"
LOOKUP_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
# The listed images to use, best first: the tall poster, then the wide banner.
ASSETS = ("library_capsule", "header")


def poster_url(app_id: str) -> str:
    """Return the usual address of a game's poster. Many games have it elsewhere, or not at all."""
    return f"{IMAGE_URL}steam/apps/{app_id}/library_600x900.jpg"


def lookup_url(app_id: str) -> str:
    """Return the address that lists a game's images, for ``listed_urls``."""
    query = {
        "ids": [{"appid": int(app_id)}],
        "context": {"language": "english", "country_code": "US"},
        "data_request": {"include_assets": True},
    }
    return f"{LOOKUP_URL}?input_json={quote(json.dumps(query, separators=(',', ':')))}"


def listed_urls(answer: bytes) -> list[str]:
    """Return the image addresses in the answer of ``lookup_url``, best first.

    Empty for a game that Steam no longer lists. Raises ValueError if the answer is not
    what Steam normally sends.
    """
    try:
        items = json.loads(answer)["response"].get("store_items", [])
        assets = items[0].get("assets", {}) if items else {}
        pattern = assets.get("asset_url_format", "")
        return [
            IMAGE_URL + pattern.replace("${FILENAME}", assets[name])
            for name in ASSETS
            if pattern and assets.get(name)
        ]
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Unexpected answer from Steam") from exc
