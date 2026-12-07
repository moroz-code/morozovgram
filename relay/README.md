# Morozovgram visual-gift relay (server component)

This is the relay transport only. It does not create Telegram messages, spend Stars, or modify Telegram's servers. The Android client must serialize the original `TL_stars.StarGift` object, deliver it through this API, and reconstruct a local `TL_messageActionStarGift` / `TL_messageActionStarGiftUnique` on the receiving device.

## API

- `GET /health` — health check.
- `POST /v1/register` — register a Telegram user ID; returns a random device bearer token and a 6-digit pairing code valid for 10 minutes.
- `POST /v1/pair` — authenticated; body `{"code":"123456"}`; pairs the caller with the user who shared that code.
- `POST /v1/send` — authenticated; body `{"recipient":123,"payload":{...}}`; allowed only for paired users.
- `GET /v1/inbox?after=<id>` — authenticated; returns up to 50 queued messages.
- `POST /v1/ack` — authenticated; body `{"ids":[...]}`; deletes delivered messages.

All app-to-relay traffic must use HTTPS. The Python service binds to loopback only; expose it through an existing HTTPS reverse proxy. Never expose port 8787 directly.

## Install on Ubuntu

Run `bash deploy.sh` as root. The script creates a dedicated unprivileged account, a private SQLite directory, a random token pepper, and a systemd service. Then configure your existing Nginx HTTPS virtual host using `nginx-location.conf` and reload Nginx.

## Current integration status

The relay API and its integration test are present. The Android-side serialization, inbox polling, pairing UI, gift-sheet interception, and local message reconstruction are separate required work and must be completed before this service can be used by Morozovgram. Do not treat the relay alone as a working visual-gift feature.
