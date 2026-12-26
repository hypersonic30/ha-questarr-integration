"""The proxy as the card sees it: allow-list, login and token handling, errors."""
import aiohttp
import pytest

from custom_components.questarr import views

from .conftest import QUESTARR, jwt

API = QUESTARR + "/api"


def _login(mock, name="eins", seconds=7 * 86400):
    mock.post(f"{API}/auth/login", json={"token": jwt(name, seconds)})


def _calls(mock, part=""):
    return [(c[0], str(c[1])) for c in mock.mock_calls if part in str(c[1])]


async def test_a_call_goes_through_with_the_token(card, aioclient_mock):
    _login(aioclient_mock)
    aioclient_mock.get(f"{API}/games", json=[{"id": "g1"}], headers={"Content-Type": "application/json"})
    resp = await card.get("/api/questarr/games?search=zelda%20%26%20co")
    assert resp.status == 200 and await resp.json() == [{"id": "g1"}]
    call = aioclient_mock.mock_calls[-1]
    assert call[3]["Authorization"].startswith("Bearer head.")
    assert call[1].query["search"] == "zelda & co"


async def test_a_blocked_call_never_reaches_questarr(card, aioclient_mock):
    _login(aioclient_mock)
    for method, path in (("get", "settings"), ("patch", "settings"), ("get", "downloaders"), ("patch", "auth/password"), ("delete", "games")):
        resp = await getattr(card, method)(f"/api/questarr/{path}")
        assert resp.status == 403, path
    assert not aioclient_mock.mock_calls                                     # not even a login


async def test_no_login_no_answer(entry, hass_client_no_auth, aioclient_mock):
    assert (await (await hass_client_no_auth()).get("/api/questarr/games")).status == 401
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("sent,arrives", [
    ("igdb/genre/Hack%20and%20slash%2FBeat%20'em%20up", "/api/igdb/genre/Hack%20and%20slash%2FBeat%20%27em%20up"),
    ("igdb/platform/PC%20(Microsoft%20Windows)", "/api/igdb/platform/PC%20%28Microsoft%20Windows%29"),
    ("igdb/genre/Was%3F%23", "/api/igdb/genre/Was%3F%23"),
])
def test_names_arrive_as_one_encoded_segment(sent, arrives):
    from urllib.parse import unquote
    assert views._target(QUESTARR, unquote(sent)).raw_path == arrives


async def test_one_login_for_many_calls(card, aioclient_mock):
    _login(aioclient_mock)
    aioclient_mock.get(f"{API}/games", json=[])
    for _ in range(4):
        assert (await card.get("/api/questarr/games")).status == 200
    assert len(_calls(aioclient_mock, "auth/login")) == 1


async def test_a_token_about_to_expire_is_replaced(card, aioclient_mock):
    _login(aioclient_mock, seconds=30)
    aioclient_mock.get(f"{API}/games", json=[])
    for _ in range(2):
        await card.get("/api/questarr/games")
    assert len(_calls(aioclient_mock, "auth/login")) == 2


async def test_a_rejected_token_is_renewed_exactly_once(card, aioclient_mock):
    _login(aioclient_mock)
    aioclient_mock.get(f"{API}/games", status=401, json={"error": "expired"})
    resp = await card.get("/api/questarr/games")
    assert resp.status == 401
    assert len(_calls(aioclient_mock, "/games")) == 2 and len(_calls(aioclient_mock, "auth/login")) == 2


async def test_wrong_credentials_ask_for_the_password_and_do_not_hammer_the_login(hass, card, aioclient_mock):
    aioclient_mock.post(f"{API}/auth/login", status=401)
    for _ in range(5):
        assert (await card.get("/api/questarr/games")).status == 401
    await hass.async_block_till_done()
    assert len(_calls(aioclient_mock, "auth/login")) == 1                     # Questarr allows 20 logins in 15 minutes
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_questarr_down(card, aioclient_mock):
    aioclient_mock.post(f"{API}/auth/login", exc=aiohttp.ClientConnectionError("weg"))
    assert (await card.get("/api/questarr/games")).status in (500, 503)


async def test_a_disabled_entry_stops_the_proxy(hass, entry, card, aioclient_mock):
    _login(aioclient_mock)
    aioclient_mock.get(f"{API}/games", json=[])
    assert (await card.get("/api/questarr/games")).status == 200
    assert await hass.config_entries.async_unload(entry.entry_id)
    aioclient_mock.mock_calls.clear()
    assert (await card.get("/api/questarr/games")).status == 503 and not aioclient_mock.mock_calls
    assert await hass.config_entries.async_setup(entry.entry_id)              # switched on again: works at once
    assert (await card.get("/api/questarr/games")).status == 200
