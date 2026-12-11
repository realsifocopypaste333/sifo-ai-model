#!/usr/bin/env bash
# Convenience entry point: fetch and run the canonical packaging installer.
set -Eeuo pipefail

RAW_URL="${SIFO_INSTALLER_RAW_URL:-https://raw.githubusercontent.com/realsifocopypaste333/sifo-ai-model/olmo3-1b-stage4-sft/packaging/online-install.sh}"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/sifo-online-entry.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT
INSTALLER="$TMP_DIR/online-install.sh"

if command -v wget >/dev/null 2>&1; then
  wget --https-only --tries=5 --timeout=30 -O "$INSTALLER" "$RAW_URL"
elif command -v curl >/dev/null 2>&1; then
  curl --fail --location --retry 5 --connect-timeout 30 "$RAW_URL" -o "$INSTALLER"
else
  echo "wget atau curl diperlukan untuk mengambil installer SIFO." >&2
  exit 1
fi

chmod 0755 "$INSTALLER"
bash "$INSTALLER" "$@"
