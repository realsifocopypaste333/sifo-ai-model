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
case "${1:-}" in
  "") ;;
  --purge) PURGE=1 ;;
  -h|--help)
    echo "Usage: $0 [--purge] (normal mode preserves models/downloads; --purge removes all SIFO data)"
    exit 0
    ;;
  *) echo "Usage: $0 [--purge]" >&2; exit 2 ;;
esac

if [[ "${EUID}" -eq 0 ]]; then
  echo "Run as the installing normal user; do not use sudo." >&2
  exit 1
fi

echo "Stopping only SIFO's user service (existing Ollama is untouched)..."
systemctl --user disable --now sifo-ollama.service 2>/dev/null || true
if command -v fusermount3 >/dev/null 2>&1; then
  fusermount3 -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount3 -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
elif command -v fusermount >/dev/null 2>&1; then
  fusermount -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || fusermount -uz "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
fi

rm -f "$HOME/.config/systemd/user/sifo-ollama.service"
systemctl --user daemon-reload 2>/dev/null || true
rm -f "$HOME/.local/bin/sifo-ollama" "$HOME/.local/bin/sifo-ollama-stop" "$HOME/.local/bin/sifo-uninstall"

if (( PURGE )); then
  rm -rf -- "$SIFO_HOME"
  echo "SIFO runtime and model data removed."
else
  rm -rf -- "$SIFO_HOME/bin" "$SIFO_HOME/lib" "$SIFO_HOME/source" "$SIFO_HOME/venv" "$SIFO_HOME/mnt" "$SIFO_HOME/logs"
  rm -f "$SIFO_HOME/start-sifo-ollama.sh" "$SIFO_HOME/stop-sifo-ollama.sh" "$SIFO_HOME/SHA256SUMS" "$SIFO_HOME/uninstall.sh"
  echo "SIFO runtime removed; model DB and downloads preserved in $SIFO_HOME."
  echo "Purge all remaining SIFO data with: SIFO_HOME='$SIFO_HOME' bash $SCRIPT_REAL --purge"
fi
echo "Existing Ollama service, configuration and models were not modified."if [[ "$PURGE" -eq 1 ]]; then
  rm -rf -- "$SIFO_HOME"
  echo "SIFO runtime and model data removed."
else
  rm -rf -- "$SIFO_HOME/bin" "$SIFO_HOME/lib" "$SIFO_HOME/source" "$SIFO_HOME/venv" "$SIFO_HOME/mnt" "$SIFO_HOME/logs"
  rm -f "$SIFO_HOME/start-sifo-ollama.sh" "$SIFO_HOME/stop-sifo-ollama.sh" "$SIFO_HOME/SHA256SUMS"
  echo "SIFO runtime removed; model DB and downloads preserved in $SIFO_HOME."
  echo "Purge all remaining SIFO data with: SIFO_HOME='$SIFO_HOME' bash $SCRIPT_REAL --purge"
fi
echo "Existing Ollama service, configuration and models were not modified."
