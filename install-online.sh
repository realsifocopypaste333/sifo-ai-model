#!/usr/bin/env bash
set -Eeuo pipefail
OWNER="realsifocopypaste333"
REPO="sifo-ai-model"
CACHE="${SIFO_DOWNLOAD_DIR:-$HOME/.cache/sifo-online}"
mkdir -p "$CACHE"
chmod 700 "$CACHE"
command -v wget >/dev/null 2>&1 || { echo "Pasang wget terlebih dahulu." >&2; exit 1; }
command -v bash >/dev/null 2>&1 || { echo "bash diperlukan." >&2; exit 1; }
URL="https://github.com/$OWNER/$REPO/releases/latest/download/online-install.sh"
(cd "$CACHE" && wget -c --tries=0 --retry-connrefused --timeout=30 --waitretry=5 --read-timeout=60 --show-progress "$URL")
exec bash "$CACHE/online-install.sh"
