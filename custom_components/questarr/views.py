"""HTTP proxy view for the Questarr integration.

Bridges the questarr-card Lovelace card to a self-hosted Questarr instance.
Questarr's REST API sits behind a single JWT with no server-side session or
refresh endpoint (see upstream server/auth.ts: the signing secret is cached
in-process/persisted in the database, and verification is a pure signature
check + user lookup — restarting Questarr does not invalidate previously
issued tokens). So this view's whole job is: let only the card's own calls
through (policy.py), log in once, cache the token until shortly before its
7-day `exp`, and transparently re-login on an unexpected 401.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from urllib.parse import quote

import aiohttp
from aiohttp import web
from yarl import URL

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_DEBUG_LOGGING,
    CONF_PASSWORD,
    CONF_URL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DOMAIN,
    LOGIN_FAIL_COOLDOWN,
    REQUEST_TIMEOUT,
    TOKEN_REISSUE_MARGIN,
)
from .policy import questarr_allowed

_LOGGER = logging.getLogger(__name__)


class _AuthError(Exception):
    """Raised internally when Questarr rejects the configured credentials."""


def _decode_jwt_exp(token: str) -> float:
    """Return a JWT's `exp` claim without verifying its signature.

    Safe here because we just received this token directly from Questarr's
    own login response on the connection we opened — we only need `exp` to
    know when to proactively re-issue it, not to authenticate anything.
    """
    try:
        payload_segment = token.split(".")[1]
        padding = "=" * (-len(payload_segment) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_segment + padding))
        return float(payload.get("exp", 0))
    except Exception:  # noqa: BLE001 - malformed token, treat as already expired
        return 0.0


def _target(base_url: str, path: str) -> URL:
    """The Questarr address for a (decoded) card path, every segment encoded again.

    The name after igdb/genre/ and igdb/platform/ is one segment even when it contains a slash ("Hack and slash/Beat 'em up").
    """
    segments = path.split("/", 2) if path.startswith(("igdb/genre/", "igdb/platform/")) else path.split("/")
    return URL(f"{base_url}/api/" + "/".join(quote(segment, safe="") for segment in segments), encoded=True)


class QuestarrProxyView(HomeAssistantView):
    """Proxy /api/questarr/{path} -> the configured Questarr instance."""

    url = "/api/questarr/{path:.*}"
    name = "api:questarr:proxy"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._token: str | None = None
        self._token_exp: float = 0.0
        self._token_cfg_key: tuple | None = None
        self._login_lock = asyncio.Lock()
        self._login_fail_until: float = 0.0

    @property
    def _cfg(self) -> dict:
        """Read the current config live — updated without restarting HA."""
        return self._hass.data.get(DOMAIN, {}).get("config", {})

    def _start_reauth(self) -> None:
        entry_id = self._hass.data.get(DOMAIN, {}).get("entry_id")
        entry = self._hass.config_entries.async_get_entry(entry_id) if entry_id else None
        if entry is not None:
            entry.async_start_reauth(self._hass)

    async def _login(self, cfg: dict) -> str:
        """Log in to Questarr and cache the resulting token."""
        url = cfg.get(CONF_URL, "").rstrip("/")
        session = async_get_clientsession(self._hass, verify_ssl=cfg.get(CONF_VERIFY_SSL, True))
        async with session.post(
            f"{url}/api/auth/login",
            json={
                "username": cfg.get(CONF_USERNAME, ""),
                "password": cfg.get(CONF_PASSWORD, ""),
            },
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            if resp.status == 401:
                raise _AuthError("Questarr rejected the configured credentials")
            resp.raise_for_status()
            data = await resp.json()

        token = data["token"]
        self._token = token
        self._token_exp = _decode_jwt_exp(token)
        self._token_cfg_key = (
            cfg.get(CONF_URL), cfg.get(CONF_USERNAME), cfg.get(CONF_PASSWORD)
        )
        self._login_fail_until = 0.0
        return token

    async def _ensure_token(self, cfg: dict) -> str:
        """Return a cached, still-valid token, logging in (or back off) as needed."""
        cfg_key = (cfg.get(CONF_URL), cfg.get(CONF_USERNAME), cfg.get(CONF_PASSWORD))
        if (
            self._token is not None
            and self._token_cfg_key == cfg_key
            and self._token_exp - time.time() > TOKEN_REISSUE_MARGIN
        ):
            return self._token

        async with self._login_lock:
            # Re-check after acquiring the lock: a concurrent request may
            # already have refreshed the token while we were waiting on it.
            if (
                self._token is not None
                and self._token_cfg_key == cfg_key
                and self._token_exp - time.time() > TOKEN_REISSUE_MARGIN
            ):
                return self._token

            if time.time() < self._login_fail_until:
                raise _AuthError("Questarr login is cooling down after a recent failure")

            try:
                return await self._login(cfg)
            except _AuthError:
                # Confirmed bad credentials (not a connectivity issue) — back
                # off before trying again (Questarr's login is rate-limited to
                # 20 req/15 min) and surface a reauth flow to the user.
                self._login_fail_until = time.time() + LOGIN_FAIL_COOLDOWN
                self._start_reauth()
                raise

    async def get(self, request: web.Request, path: str) -> web.Response:
        return await self._handle(request, path, "GET")

    async def post(self, request: web.Request, path: str) -> web.Response:
        return await self._handle(request, path, "POST")

    async def put(self, request: web.Request, path: str) -> web.Response:
        return await self._handle(request, path, "PUT")

    async def patch(self, request: web.Request, path: str) -> web.Response:
        return await self._handle(request, path, "PATCH")

    async def delete(self, request: web.Request, path: str) -> web.Response:
        return await self._handle(request, path, "DELETE")

    async def _handle(self, request: web.Request, path: str, method: str) -> web.Response:
        try:
            return await self._route(request, path, method)
        except _AuthError:
            return web.json_response(
                {"error": "Questarr authentication failed — check the integration's credentials"},
                status=401,
            )
        except aiohttp.ClientConnectorError as exc:
            _LOGGER.error("questarr proxy connection error [%s %s]: %s", method, path, exc)
            return web.json_response({"error": f"Cannot connect to Questarr: {exc}"}, status=503)
        except Exception as exc:  # noqa: BLE001 - never let the proxy 500 opaquely
            _LOGGER.error("questarr proxy error [%s %s]: %s", method, path, exc)
            return web.json_response({"error": str(exc)}, status=500)

    async def _forward(
        self,
        http: aiohttp.ClientSession,
        method: str,
        url: URL,
        headers: dict,
        body: bytes,
        query,
    ) -> tuple[int, str, bytes]:
        async with http.request(
            method,
            url,
            headers=headers,
            data=body if body else None,
            params=query,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as resp:
            data = await resp.read()
            return resp.status, resp.content_type, data

    async def _route(self, request: web.Request, path: str, method: str) -> web.Response:
        cfg = self._cfg
        debug = bool(cfg.get(CONF_DEBUG_LOGGING))
        base_url = cfg.get(CONF_URL, "").rstrip("/")
        if not base_url:
            return web.json_response(
                {"error": "Questarr integration is not configured"}, status=503
            )

        if not questarr_allowed(method, path):
            return web.json_response(
                {"error": f"{method} /{path} is not available through Home Assistant"}, status=403
            )

        token = await self._ensure_token(cfg)
        http = async_get_clientsession(self._hass, verify_ssl=cfg.get(CONF_VERIFY_SSL, True))
        body = await request.read()
        target = _target(base_url, path)

        headers = {"Authorization": f"Bearer {token}"}
        if body:
            headers["Content-Type"] = request.headers.get("Content-Type", "application/json")

        if debug:
            _LOGGER.debug("questarr proxy -> %s %s", method, target)

        status, content_type, data = await self._forward(
            http, method, target, headers, body, request.query
        )

        if status == 401:
            # The cached token looked unexpired but Questarr rejected it
            # anyway (secret rotated, account deleted, password changed
            # elsewhere) — drop the cache and retry exactly once.
            self._token = None
            token = await self._ensure_token(cfg)
            headers["Authorization"] = f"Bearer {token}"
            status, content_type, data = await self._forward(
                http, method, target, headers, body, request.query
            )

        if not data:
            return web.Response(status=status)
        return web.Response(body=data, status=status, content_type=content_type)
