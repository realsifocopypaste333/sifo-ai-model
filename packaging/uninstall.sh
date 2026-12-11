#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_REAL="$(readlink -f -- "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(cd -- "$(dirname -- "$SCRIPT_REAL")" && pwd -P)"
DEFAULT_SIFO_HOME="$HOME/.local/share/sifo"
if [[ -d "$SCRIPT_DIR/models" && ( -d "$SCRIPT_DIR/venv" || -f "$SCRIPT_DIR/start-sifo-ollama.sh" ) ]]; then
  DEFAULT_SIFO_HOME="$SCRIPT_DIR"
fi
SIFO_HOME="${SIFO_HOME:-$DEFAULT_SIFO_HOME}"
PURGE=0
if [[ "${1:-}" == "--purge" ]]; then PURGE=1; fi

echo "Menghentikan service SIFO saja (service Ollama sistem tidak disentuh)..."
systemctl --user disable --now sifo-ollama.service 2>/dev/null || true
if command -v fusermount3 >/dev/null 2>&1; then
  fusermount3 -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount3 -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
elif command -v fusermount >/dev/null 2>&1; then
  fusermount -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
fi

rm -f "$HOME/.config/systemd/user/sifo-ollama.service"
systemctl --user daemon-reload 2>/dev/null || true
rm -f "$HOME/.local/bin/sifo-ollama" "$HOME/.local/bin/sifo-ollama-stop" "$HOME/.local/bin/sifo-uninstall"

if [[ "$PURGE" -eq 1 ]]; then
  rm -rf -- "$SIFO_HOME"
  echo "SIFO beserta database model dan seluruh data lokal dihapus."
else
  rm -rf -- "$SIFO_HOME/bin" "$SIFO_HOME/lib" "$SIFO_HOME/source" "$SIFO_HOME/venv" \
    "$SIFO_HOME/mnt" "$SIFO_HOME/logs"
  rm -f "$SIFO_HOME/start-sifo-ollama.sh" "$SIFO_HOME/stop-sifo-ollama.sh" \
    "$SIFO_HOME/SHA256SUMS"
  echo "Runtime SIFO dihapus. Database model dipertahankan di $SIFO_HOME/models/"
  echo "Untuk menghapus database dan semua data juga, jalankan: $SIFO_HOME/uninstall.sh --purge"
fi
