#!/usr/bin/env bash
set -Eeuo pipefail

SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
PURGE=0
case "${1:-}" in
  "") ;;
  --purge) PURGE=1 ;;
  -h|--help)
    cat <<'HELP'
Usage: uninstall.sh [--purge]

Remove only SIFO's user service, runtime binaries, virtual environment and command links.
The default preserves SQLite model databases and downloaded model snapshots.
Use --purge to remove all SIFO data as well.
The system Ollama service, configuration and models are never touched.
HELP
    exit 0
    ;;
  *) echo "Unknown option: $1" >&2; exit 2 ;;
esac

if [[ "${EUID}" -eq 0 ]]; then
  echo "Run as the installing normal user; do not use sudo." >&2
  exit 1
fi

echo "Stopping only SIFO's user service..."
systemctl --user disable --now sifo-ollama.service 2>/dev/null || true

if command -v fusermount3 >/dev/null 2>&1; then
  fusermount3 -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
elif command -v fusermount >/dev/null 2>&1; then
  fusermount -u "$SIFO_HOME/mnt/olmo3" 2>/dev/null || true
fi

rm -f "$HOME/.config/systemd/user/sifo-ollama.service"
systemctl --user daemon-reload 2>/dev/null || true
rm -f "$HOME/.local/bin/sifo-ollama" "$HOME/.local/bin/sifo-ollama-stop" "$HOME/.local/bin/sifo-uninstall"

if (( PURGE )); then
  rm -rf -- "$SIFO_HOME"
  echo "SIFO runtime, SQLite model database and downloaded data removed."
else
  if [[ -d "$SIFO_HOME" ]]; then
    find "$SIFO_HOME" -mindepth 1 -maxdepth 1 \
      ! -name models ! -name downloads -exec rm -rf -- {} +
  fi
  echo "SIFO runtime removed; models and downloads preserved at $SIFO_HOME."
  echo "To purge them later, use: $SIFO_HOME/uninstall.sh --purge"
fi

echo "Existing Ollama service, configuration and models were not modified."
