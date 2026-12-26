"""Setup, reconfigure and reauth against a faked Questarr."""
import pytest
from homeassistant import config_entries

from custom_components.questarr.const import DOMAIN

from .conftest import ENTRY_DATA, QUESTARR, jwt

LOGIN = f"{QUESTARR}/api/auth/login"


async def _start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_setup(hass, aioclient_mock):
    aioclient_mock.post(LOGIN, json={"token": jwt("a")})
    flow = await _start(hass)
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], ENTRY_DATA)
    assert done["type"] == "create_entry" and done["title"] == "Questarr (questarr.test)" and done["data"] == ENTRY_DATA


@pytest.mark.parametrize("answer,url,error", [
    ({"status": 401}, None, "invalid_auth"), ({"status": 500}, None, "cannot_connect"), ({"exc": TimeoutError()}, None, "timeout"),
    ({"status": 200, "json": {}}, "questarr.test", "invalid_url"),
])
async def test_setup_errors(hass, aioclient_mock, answer, url, error):
    aioclient_mock.post(LOGIN, **answer)
    flow = await _start(hass)
    again = await hass.config_entries.flow.async_configure(flow["flow_id"], {**ENTRY_DATA, **({"url": url} if url else {})})
    assert again["type"] == "form" and again["errors"] == {"base": error}


async def test_reauth_keeps_everything_but_the_password(hass, entry, aioclient_mock):
    aioclient_mock.post(LOGIN, json={"token": jwt("a")})
    flow = await entry.start_reauth_flow(hass)
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {"password": "neu"})
    await hass.async_block_till_done()
    assert done["reason"] == "reauth_successful" and dict(entry.data) == {**ENTRY_DATA, "password": "neu"}


async def test_the_stored_password_is_never_shown_in_the_form(hass, entry):
    flow = await entry.start_reconfigure_flow(hass)
    shown = {str(k): (k.default() if callable(k.default) else None) for k in flow["data_schema"].schema}
    assert shown["username"] == "ich" and shown["password"] == ""
