#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Запусти от root."
  exit 1
fi

BASE="https://raw.githubusercontent.com/moroz-code/morozovgram/visual-gifts-relay/relay"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "[1/2] Обновляю Morozovgram relay..."
curl -fsSL "$BASE/deploy.sh" -o "$TMP/deploy.sh"
bash "$TMP/deploy.sh"

echo
echo "[2/2] Настраиваю временный HTTPS-туннель..."
curl -fsSL "$BASE/quick-tunnel-setup.sh" -o "$TMP/quick-tunnel-setup.sh"
bash "$TMP/quick-tunnel-setup.sh"
