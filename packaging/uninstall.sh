#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_REAL="$(readlink -f -- "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(cd -- "$(dirname -- "$SCRIPT_REAL")" && pwd -P)"
SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
if [[ -d "$SCRIPT_DIR/models" && ( -d "$SCRIPT_DIR/venv" || -f "$SCRIPT_DIR/start-sifo-ollama.sh" ) ]]; then
  SIFO_HOME="$SCRIPT_DIR"
fi
SIFO_HOME="$(realpath -m -- "$SIFO_HOME")"

case "${1:-}" in
  ""|--purge) ;;
  -h|--help)
    echo "Usage: $0"
    echo "Menghapus seluruh instalasi SIFO, termasuk database model SQLite."
    exit 0
    ;;
  *)
    echo "Usage: $0" >&2
    exit 2
    ;;
esac

[[ "$EUID" -ne 0 ]] || { echo "Jalankan sebagai user biasa, jangan sudo." >&2; exit 1; }
[[ -n "$SIFO_HOME" && "$SIFO_HOME" != "/" && "$SIFO_HOME" != "$HOME" ]] || {
  echo "Lokasi SIFO_HOME tidak aman untuk dihapus: $SIFO_HOME" >&2
  exit 1
}

# Stop only the isolated SIFO user service; never touch the system Ollama service.
systemctl --user disable --now sifo-ollama.service 2>/dev/null || true

if command -v fusermount3 >/dev/null 2>&1; then
  fusermount3 -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount3 -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
elif command -v fusermount >/dev/null 2>&1; then
  fusermount -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
fi

rm -f -- "$HOME/.config/systemd/user/sifo-ollama.service"
systemctl --user daemon-reload 2>/dev/null || true
rm -f -- "$HOME/.local/bin/sifo-ollama" "$HOME/.local/bin/sifo-ollama-stop" \
  "$HOME/.local/bin/sifo-chat" "$HOME/.local/bin/sifo-uninstall"

# Full uninstall is the default: remove runtime, SQLite model database,
# downloaded model data, logs, virtual environment and local configuration.
rm -rf -- "$SIFO_HOME"

echo "Seluruh instalasi SIFO telah dihapus, termasuk database model SQLite."
echo "Shortcut dan service user SIFO telah dihapus."
echo "Service, konfigurasi, dan model Ollama utama tidak disentuh."
