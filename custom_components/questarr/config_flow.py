"""Config flow for the Questarr integration."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_DEBUG_LOGGING,
    CONF_PASSWORD,
    CONF_URL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DEFAULT_DEBUG_LOGGING,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    REQUEST_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


def _schema(defaults: dict) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_URL, default=defaults.get(CONF_URL, "")): str,
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
            vol.Required(CONF_PASSWORD, default=""): str,
            vol.Required(
                CONF_VERIFY_SSL,
                default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            ): bool,
            vol.Required(
                CONF_DEBUG_LOGGING,
                default=defaults.get(CONF_DEBUG_LOGGING, DEFAULT_DEBUG_LOGGING),
            ): bool,
        }
    )


def _log_exc(url: str, err: Exception) -> str:
    """Log a connection exception with actionable detail, return a translatable error key."""
    err_str = str(err)
    if isinstance(err, aiohttp.ClientConnectorError):
        dns_markers = (
            "Name or service not known",
            "nodename nor servname",
            "getaddrinfo failed",
            "Temporary failure in name resolution",
        )
        if any(marker in err_str for marker in dns_markers):
            hostname = urlparse(url).hostname or url
            local_hint = (
                " '.local' hostnames use mDNS, which typically doesn't resolve"
                " from inside a Docker container running Home Assistant — use"
                " an IP address or a regular DNS name instead."
                if hostname.endswith(".local")
                else ""
            )
            _LOGGER.warning(
                "questarr: DNS resolution failed for '%s'.%s Full URL tested: %s (%s)",
                hostname, local_hint, url, err,
            )
        elif "Connection refused" in err_str:
            _LOGGER.warning(
                "questarr: connection refused at %s — Questarr may not be running,"
                " or the port is wrong. Detail: %s", url, err,
            )
        elif "Network unreachable" in err_str or "No route to host" in err_str:
            _LOGGER.warning(
                "questarr: network unreachable for %s — check firewall rules or"
                " VLAN routing between Home Assistant and Questarr. Detail: %s",
                url, err,
            )
        else:
            _LOGGER.warning("questarr: cannot connect to %s — %s", url, err)
        return "cannot_connect"
    if isinstance(err, aiohttp.ClientSSLError):
        _LOGGER.warning(
            "questarr: SSL error for %s — if Questarr uses a self-signed"
            " certificate, disable 'Verify SSL certificate'. Detail: %s", url, err,
        )
        return "ssl_error"
    if isinstance(err, TimeoutError):
        _LOGGER.warning(
            "questarr: connecting to %s timed out after %ss", url, REQUEST_TIMEOUT
        )
        return "timeout"
    if isinstance(err, aiohttp.InvalidURL):
        _LOGGER.warning("questarr: invalid URL '%s' — %s", url, err)
        return "invalid_url"
    _LOGGER.error(
        "questarr: unexpected error contacting %s — %s: %s",
        url, type(err).__name__, err,
    )
    return "unknown"


async def _authenticate(
    hass: HomeAssistant, url: str, username: str, password: str, verify_ssl: bool
) -> tuple[str | None, str | None]:
    """Try to log in to Questarr.

    Returns (error_key, hostname). error_key is None on success.
    """
    url = url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        return "invalid_url", None

    session = async_get_clientsession(hass, verify_ssl=verify_ssl)
    try:
        async with session.post(
            f"{url}/api/auth/login",
            json={"username": username, "password": password},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            if resp.status == 401:
                return "invalid_auth", None
            if resp.status != 200:
                _LOGGER.warning(
                    "questarr: unexpected status %s from %s/api/auth/login",
                    resp.status, url,
                )
                return "cannot_connect", None
            await resp.json()
    except (aiohttp.ClientError, TimeoutError) as err:
        return _log_exc(url, err), None

    return None, urlparse(url).hostname or url


class QuestarrConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Questarr."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error_key, hostname = await _authenticate(
                self.hass,
                user_input[CONF_URL],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                user_input[CONF_VERIFY_SSL],
            )
            if error_key is None:
                return self.async_create_entry(
                    title=f"Questarr ({hostname})", data=user_input
                )
            errors["base"] = error_key

        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()
        defaults = {**reconfigure_entry.data, **(user_input or {})}

        if user_input is not None:
            error_key, hostname = await _authenticate(
                self.hass,
                user_input[CONF_URL],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                user_input[CONF_VERIFY_SSL],
            )
            if error_key is None:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    title=f"Questarr ({hostname})",
                    data=user_input,
                )
            errors["base"] = error_key

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(defaults),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            merged = {**reauth_entry.data, **user_input}
            error_key, hostname = await _authenticate(
                self.hass,
                merged[CONF_URL],
                merged[CONF_USERNAME],
                merged[CONF_PASSWORD],
                merged[CONF_VERIFY_SSL],
            )
            if error_key is None:
                return self.async_update_reload_and_abort(
                    reauth_entry, title=f"Questarr ({hostname})", data=merged
                )
            errors["base"] = error_key

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={
                "username": reauth_entry.data[CONF_USERNAME],
                "url": reauth_entry.data[CONF_URL],
            },
            errors=errors,
        )
