#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_REAL="$(readlink -f -- "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(cd -- "$(dirname -- "$SCRIPT_REAL")" && pwd -P)"
SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
if [[ -d "$SCRIPT_DIR/models" && ( -d "$SCRIPT_DIR/venv" || -f "$SCRIPT_DIR/start-sifo-ollama.sh" ) ]]; then SIFO_HOME="$SCRIPT_DIR"; fi
PURGE=0
case "${1:-}" in "" ) ;; --purge) PURGE=1 ;; -h|--help) echo "Usage: $0 [--purge]"; exit 0 ;; *) echo "Usage: $0 [--purge]" >&2; exit 2 ;; esac
[[ "$EUID" -ne 0 ]] || { echo "Jalankan sebagai user biasa, jangan sudo." >&2; exit 1; }
systemctl --user disable --now sifo-ollama.service 2>/dev/null || true
if command -v fusermount3 >/dev/null 2>&1; then fusermount3 -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount3 -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
elif command -v fusermount >/dev/null 2>&1; then fusermount -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true; fi
rm -f "$HOME/.config/systemd/user/sifo-ollama.service"
systemctl --user daemon-reload 2>/dev/null || true
rm -f "$HOME/.local/bin/sifo-ollama" "$HOME/.local/bin/sifo-ollama-stop" "$HOME/.local/bin/sifo-chat" "$HOME/.local/bin/sifo-uninstall"
if (( PURGE )); then
  rm -rf -- "$SIFO_HOME"
  echo "SIFO runtime dan database model dihapus."
else
  rm -rf -- "$SIFO_HOME/bin" "$SIFO_HOME/lib" "$SIFO_HOME/source" "$SIFO_HOME/venv" "$SIFO_HOME/mnt" "$SIFO_HOME/logs"
  rm -f "$SIFO_HOME/start-sifo-ollama.sh" "$SIFO_HOME/stop-sifo-ollama.sh" "$SIFO_HOME/sifo-chat.sh"
  echo "Runtime SIFO dihapus; database model tetap ada di $SIFO_HOME/models."
  echo "Hapus seluruh data: SIFO_HOME='$SIFO_HOME' bash $SCRIPT_REAL --purge"
fi
echo "Service, konfigurasi, dan model Ollama yang sudah ada tidak disentuh."
