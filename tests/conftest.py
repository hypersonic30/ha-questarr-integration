"""Shared fixtures for the Questarr integration tests. Questarr itself is faked (aioclient_mock)."""
import base64
import json
import time

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.questarr.const import DOMAIN

QUESTARR = "http://questarr.test:5000"
ENTRY_DATA = {"url": QUESTARR + "/", "username": "ich", "password": "geheim", "verify_ssl": True, "debug_logging": False}


def jwt(name: str, seconds: int = 7 * 86400) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"n": name, "exp": time.time() + seconds}).encode()).decode().rstrip("=")
    return f"head.{body}.sig"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, data=ENTRY_DATA, entry_id="test-entry", title="Questarr (questarr.test)")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def card(entry, hass_client):
    return await hass_client()
