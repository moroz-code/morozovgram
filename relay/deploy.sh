#!/usr/bin/env bash
set -euo pipefail
BRANCH="visual-gifts-relay"
BASE="https://raw.githubusercontent.com/moroz-code/morozovgram/visual-gifts-relay/relay"
if [[ $EUID -ne 0 ]]; then echo "Запусти от root: sudo bash deploy.sh"; exit 1; fi
apt-get update
apt-get install -y python3 curl
id morozrelay >/dev/null 2>&1 || useradd --system --home /var/lib/morozovgram-relay --shell /usr/sbin/nologin morozrelay
install -d -o root -g root -m 0755 /opt/morozovgram-relay
install -d -o morozrelay -g morozrelay -m 0750 /var/lib/morozovgram-relay
curl -fsSL "$BASE/server.py" -o /opt/morozovgram-relay/server.py
chmod 0644 /opt/morozovgram-relay/server.py
if [[ ! -f /etc/morozovgram-relay.env ]]; then
  PEPPER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  cat >/etc/morozovgram-relay.env <<EOF
MOROZ_RELAY_HOST=127.0.0.1
MOROZ_RELAY_PORT=8787
MOROZ_RELAY_DB=/var/lib/morozovgram-relay/relay.sqlite3
MOROZ_RELAY_PEPPER=$PEPPER
EOF
  chmod 0600 /etc/morozovgram-relay.env
fi
curl -fsSL "$BASE/morozovgram-relay.service" -o /etc/systemd/system/morozovgram-relay.service
systemctl daemon-reload
systemctl enable --now morozovgram-relay
systemctl restart morozovgram-relay
systemctl --no-pager --full status morozovgram-relay
echo
echo "Relay слушает только 127.0.0.1:8787. Не открывай порт 8787 наружу."
echo "Нужен HTTPS reverse proxy на домене relay.<твой-домен> -> http://127.0.0.1:8787"
