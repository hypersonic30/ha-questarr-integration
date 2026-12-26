"""First list: every call questarr-card.js makes. Second list: what the shared Questarr account could do, but nobody may through Home Assistant."""
import pytest

from custom_components.questarr.policy import questarr_allowed

G, D = "3f2b8c1e-0d4a-4b7e-9a51-0c6f2d9e7a10", "SABnzbd_nzo_ab12cd"
CARD = [
    ("GET", "config"), ("GET", "games"), ("GET", f"games/{G}/downloads"), ("GET", f"games/{G}/blacklist"),
    ("PATCH", f"games/{G}/status"), ("PATCH", f"games/{G}/hidden"), ("PATCH", f"games/{G}/user-rating"), ("DELETE", f"games/{G}"),
    ("POST", "games/refresh-metadata"), ("DELETE", f"games/{G}/downloads/{G}"), ("POST", f"games/{G}/blacklist"),
    ("DELETE", f"games/{G}/blacklist/{G}"), ("GET", "downloads"), ("GET", "downloaders/storage"),
    ("POST", f"downloaders/{G}/downloads/{D}/pause"), ("POST", f"downloaders/{G}/downloads/{D}/resume"),
    ("DELETE", f"downloaders/{G}/downloads/{D}"), ("GET", "downloads/scan"), ("POST", "downloads/claim"),
    ("GET", "igdb/popular"), ("GET", "igdb/recent"), ("GET", "igdb/upcoming"), ("GET", "igdb/genre/Role-playing (RPG)"),
    ("GET", "igdb/genre/Hack and slash/Beat 'em up"), ("GET", "igdb/platform/PC (Microsoft Windows)"), ("GET", "igdb/search"),
    ("GET", "igdb/genres"), ("GET", "igdb/platforms"), ("POST", "games"), ("POST", "steam/wishlist/sync"), ("GET", "indexers/search"),
    ("POST", "downloads"), ("GET", "rss/feeds"), ("GET", "rss/items"), ("POST", "rss/refresh"), ("POST", "games/match-and-add"),
    ("GET", "xrel/latest"), ("GET", "xrel/search"), ("GET", "notifications/unread-count"), ("GET", "notifications"),
    ("PUT", "notifications/7/read"), ("PUT", "notifications/read-all"), ("DELETE", "notifications"),
]
CLOSED = [
    ("GET", "settings"), ("PATCH", "settings"), ("GET", "downloaders"), ("POST", "downloaders"), ("PATCH", f"downloaders/{G}"),
    ("DELETE", f"downloaders/{G}"), ("GET", "indexers"), ("POST", "indexers"), ("DELETE", f"indexers/{G}"), ("GET", "auth/me"),
    ("PATCH", "auth/password"), ("POST", "auth/setup"), ("POST", "auth/login"), ("POST", "rss/feeds"), ("DELETE", "rss/feeds/1"),
    ("DELETE", "games"), ("PUT", f"games/{G}"), ("POST", "config"), ("GET", ""), ("GET", "config/"), ("GET", "configx"), ("GET", "config\n"),
    ("GET", "igdb/genre/../../settings"), ("GET", "igdb/genre/x/../../../settings"), ("GET", "igdb/genre/..\\settings"),
    ("GET", "igdb/genre/%2e%2e/settings"), ("DELETE", f"games/{G}/downloads/.."), ("OPTIONS", "games"),
]


@pytest.mark.parametrize("method,path", CARD)
def test_the_card_can_do_its_work(method, path):
    assert questarr_allowed(method, path)


@pytest.mark.parametrize("method,path", CLOSED)
def test_everything_else_is_closed(method, path):
    assert not questarr_allowed(method, path)
