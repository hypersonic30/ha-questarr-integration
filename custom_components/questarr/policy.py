"""What the card may ask Questarr. A strict allow-list, taken from the calls questarr-card.js really makes.

The proxy uses ONE Questarr account for every Home Assistant user. Without this list anybody with a Home Assistant login could send any
request with that account: read or change settings, downloader and indexer credentials, users, the password.
A new call in the card needs an entry here."""
from __future__ import annotations

import re

_ID = r"[A-Za-z0-9_-]{1,64}"
_HASH = r"[^/]{1,200}"          # download ids are whatever the download client uses

_ALLOWED: dict[str, tuple[re.Pattern, ...]] = {
    method: tuple(re.compile(rf"{p}\Z") for p in patterns)
    for method, patterns in {
        "GET": (
            r"config", r"games", rf"games/{_ID}/downloads", rf"games/{_ID}/blacklist",
            r"downloads", r"downloads/scan", r"downloaders/storage",
            r"igdb/(?:search|genres|platforms|popular|recent|upcoming)", r"igdb/(?:genre|platform)/.{1,120}",
            r"indexers/search", r"rss/feeds", r"rss/items", r"xrel/latest", r"xrel/search",
            r"notifications", r"notifications/unread-count",
        ),
        "POST": (
            r"games", r"games/refresh-metadata", r"games/match-and-add", rf"games/{_ID}/blacklist",
            r"downloads", r"downloads/claim", rf"downloaders/{_ID}/downloads/{_HASH}/(?:pause|resume)",
            r"steam/wishlist/sync", r"rss/refresh",
        ),
        "PUT": (rf"notifications/{_ID}/read", r"notifications/read-all"),
        "PATCH": (rf"games/{_ID}/(?:status|hidden|user-rating)",),
        "DELETE": (
            rf"games/{_ID}", rf"games/{_ID}/downloads/{_HASH}", rf"games/{_ID}/blacklist/{_ID}",
            rf"downloaders/{_ID}/downloads/{_HASH}", r"notifications",
        ),
    }.items()
}


def odd_path(path: str) -> bool:
    """Dot segments, backslashes, control characters and left-over percent signs: nothing the card sends, but ways around the list."""
    return any(seg in (".", "..") for seg in path.split("/")) or any(ch in "\\%" or ord(ch) < 32 for ch in path)


def questarr_allowed(method: str, path: str) -> bool:
    return not odd_path(path) and any(rx.match(path) for rx in _ALLOWED.get(method.upper(), ()))
