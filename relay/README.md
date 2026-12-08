# Morozovgram visual-gift relay (server component)

This is the relay transport only. It does not create Telegram messages, spend Stars, or modify Telegram's servers. The Android client serializes the original Telegram gift action, delivers it through this API, and reconstructs a local `TL_messageActionStarGift` / `TL_messageActionStarGiftUnique` service message on the receiving device.

## API

- `GET /health` — health check.
- `POST /v1/register` — creates an opaque per-installation device identity; returns `device_id`, a random bearer token, and a 6-digit pairing code valid for 10 minutes. The relay deliberately does not accept Telegram user IDs because it cannot verify ownership of them.
- `POST /v1/pair` — authenticated; body `{"code":"123456"}`; pairs the caller with the device that shared that code. Pair codes are single-use and rate-limited to 10 attempts per 10 minutes per device.
- `POST /v1/send` — authenticated; body `{"recipient_device_id":"…","payload":{...}}`; allowed only for paired devices.
- `GET /v1/inbox?after=<id>` — authenticated; returns up to 50 queued messages.
- `POST /v1/ack` — authenticated; body `{"ids":[...]}`; deletes delivered messages.

All app-to-relay traffic must use HTTPS. The Python service binds to loopback only; expose it through an existing HTTPS reverse proxy. Never expose port 8787 directly.

For a temporary URL without owning a domain or having a Cloudflare account, run `bash relay/quick-tunnel-setup.sh` as root after installing the relay. It installs `cloudflared`, creates a systemd unit for a Quick Tunnel, prints the HTTPS URL, and checks `/health`. The hostname is temporary and may change after the tunnel restarts.

## Install on Ubuntu

Run `bash deploy.sh` as root. The script creates a dedicated unprivileged account, a private SQLite directory, a random token pepper, and a systemd service. Then configure your existing Nginx HTTPS virtual host using `nginx-location.conf` and reload Nginx.

## Android integration

The Morozovgram Android branch adds TL serialization, a visual-send button in the native gift-send sheet, endpoint and pairing-code setup, periodic inbox polling while the app process is alive, and local reconstruction through Telegram's native service-message actions. The normal Stars purchase button remains on its original code path.

The receiver must be logged into a Telegram account and the app must be running. Only HTTPS relay endpoints are accepted by the Android client. A running local Python process alone is not sufficient: the two devices need the same reachable HTTPS URL.


Relay API regression checks are run by GitHub Actions on changes under `relay/`.
