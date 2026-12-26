"""The Questarr integration — an HTTP proxy for the questarr-card Lovelace card."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_DEBUG_LOGGING, DOMAIN
from .views import QuestarrProxyView

# Setting the level here also governs views.py, since logging.getLogger(__name__)
# in a submodule inherits its effective level from this package logger.
_PKG_LOGGER = logging.getLogger(__package__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    # The proxy view reads config live from here on every request — no HA
    # restart needed after reconfigure/reauth updates the entry.
    hass.data[DOMAIN]["config"] = dict(entry.data)
    hass.data[DOMAIN]["entry_id"] = entry.entry_id

    _PKG_LOGGER.setLevel(
        logging.DEBUG if entry.data.get(CONF_DEBUG_LOGGING) else logging.NOTSET
    )

    # hass.data is cleared on a full HA restart but NOT on an entry
    # reload/reconfigure — this guard keeps the same view instance (and its
    # in-memory JWT cache) alive across reloads instead of registering a
    # fresh one every time the config changes.
    if not hass.data[DOMAIN].get("view_registered"):
        hass.http.register_view(QuestarrProxyView(hass))
        hass.data[DOMAIN]["view_registered"] = True

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # The view cannot be unregistered: without a config it answers 503 instead of
    # going on with the credentials of a disabled or removed entry.
    hass.data[DOMAIN].pop("config", None)
    return True
