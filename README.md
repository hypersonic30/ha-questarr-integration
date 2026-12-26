# Questarr Integration for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.8%2B-brightgreen.svg)](https://www.home-assistant.io)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A secure, server-side HTTP proxy between the [Questarr Card](https://github.com/hypersonic30/ha-questarr-card)
and your self-hosted [Questarr](https://github.com/Doezer/Questarr) instance — a game-library
manager inspired by Radarr/Sonarr.

> [!IMPORTANT]
> This project consists of **two components** — both are required:
> - **Questarr Integration** (this repo) — backend proxy, install first
> - **[Questarr Card](https://github.com/hypersonic30/ha-questarr-card)** — the Lovelace frontend card

## What this does

Home Assistant's browser frontend can't call Questarr's API directly — it would need
Questarr's credentials embedded in the browser and would likely hit CORS restrictions.
This integration solves that by registering a proxy view inside Home Assistant itself:

```
questarr-card  →  Home Assistant (your HA login)  →  this integration  →  Questarr (JWT)
```

Your Questarr username/password stay server-side, in Home Assistant's config storage.
The card only ever needs your existing Home Assistant session.

The proxy only lets through the calls the card makes (`policy.py`). Questarr's settings, downloader and
indexer configuration and its user accounts cannot be reached through Home Assistant (since 0.2.0). What
the card can do, every Home Assistant user can do, because they all share the one Questarr account:
that includes adding games, starting downloads and deleting games.

This integration creates **no entities, sensors, or devices** — it is purely a proxy.
All state lives in Questarr; the card reads and writes it directly through this proxy.

## Installation

### HACS (recommended)

1. HACS → Integrations → ⋮ → Custom repositories → add this repo's URL, category "Integration".
2. Install "Questarr", restart Home Assistant.

### Manual

Copy `custom_components/questarr/` into your Home Assistant `config/custom_components/` directory
and restart Home Assistant.

## Setup

1. Settings → Devices & Services → Add Integration → search "Questarr".
2. Enter:
   - **URL** — your Questarr instance's base URL, e.g. `http://192.168.1.10:5000`
   - **Username** / **Password** — an existing Questarr account (this integration does not
     create accounts — sign up in Questarr's own web UI first if you haven't already)
   - **Verify SSL certificate** — disable only if Questarr uses a self-signed certificate
   - **Enable debug logging** — logs every proxied request/response at debug level

Only one Questarr instance is supported per Home Assistant installation. To change the URL,
credentials, or SSL setting later, use the integration's **Reconfigure** action — changes
apply immediately, no restart required.

If Questarr later rejects the stored credentials (e.g. you changed your password), Home
Assistant will prompt you to reauthenticate.

## Next step

Install the [Questarr Card](https://github.com/hypersonic30/ha-questarr-card) and add
`type: custom:questarr-card` to a dashboard.

## License

MIT
