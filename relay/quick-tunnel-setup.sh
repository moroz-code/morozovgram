#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Запусти от root: bash relay/quick-tunnel-setup.sh"
  exit 1
fi

if ! systemctl is-active --quiet morozovgram-relay.service; then
  echo "Сначала запусти relay: systemctl status morozovgram-relay"
  exit 1
fi

install -d -m 0755 /usr/share/keyrings
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
  -o /usr/share/keyrings/cloudflare-main.gpg
cat >/etc/apt/sources.list.d/cloudflared.list <<'EOF'
deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main
EOF
apt-get update
apt-get install -y cloudflared

cat >/etc/systemd/system/morozovgram-quick-tunnel.service <<'EOF'
[Unit]
Description=Temporary Cloudflare Quick Tunnel for Morozovgram relay
After=network-online.target morozovgram-relay.service
Wants=network-online.target
Requires=morozovgram-relay.service

[Service]
Type=simple
ExecStart=/usr/bin/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8787
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now morozovgram-quick-tunnel.service
sleep 8

URL="$(journalctl -u morozovgram-quick-tunnel.service --no-pager -n 200 \
  | grep -Eo 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com' | tail -n 1 || true)"

if [[ -z "$URL" ]]; then
  echo "Tunnel запущен, но URL пока не найден. Логи:"
  journalctl -u morozovgram-quick-tunnel.service --no-pager -n 80
  exit 1
fi

echo
echo "HTTPS RELAY URL: $URL"
echo "Проверка:"
curl -fsS "$URL/health"
echo
echo
echo "Вставь этот HTTPS URL в Morozovgram на обоих устройствах."
echo "Важно: Quick Tunnel временный. После перезапуска туннеля URL может измениться."
