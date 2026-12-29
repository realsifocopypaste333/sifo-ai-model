#!/usr/bin/env bash
set -Eeuo pipefail
HOME_SIFO="$HOME/.local/share/sifo"; BIN_DIR="$HOME/.local/bin"
C=$'\033[1;36m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; R=$'\033[1;31m'; N=$'\033[0m'; [[ -t 1 ]] || { C=""; G=""; Y=""; R=""; N=""; }
MODE="keep-model"
case "$#" in
  0) ;;
  1) [[ "$1" == "--purge" ]] && MODE="purge" || { echo "Usage: uninstall.sh [--purge]"; exit 2; } ;;
  *) echo "Usage: uninstall.sh [--purge]"; exit 2 ;;
esac
[[ "$EUID" -ne 0 ]] || { echo "Run as normal user, not sudo." >&2; exit 1; }
[[ "$HOME_SIFO" != "/" && "$HOME_SIFO" != "$HOME" ]] || { echo "Unsafe SIFO home path." >&2; exit 1; }
printf '\n%sSIFO NATIVE · UNINSTALL%s\n' "$C" "$N"
if [[ "$MODE" == "purge" ]]; then
 printf '%sThis removes the application, SQLite model database, and all chat attachments.%s\n' "$R" "$N"
else
 printf '%sThis removes the application but preserves the SQLite model AND uploaded chat attachments.%s\n' "$G" "$N"
fi
printf 'Target: %s\nContinue? [y/N] ' "$HOME_SIFO"
read -r answer
[[ "$answer" == "y" || "$answer" == "Y" || "$answer" == "yes" || "$answer" == "YES" ]] || { echo "Cancelled."; exit 0; }
if [[ -x "$HOME_SIFO/bin/stop.sh" ]]; then "$HOME_SIFO/bin/stop.sh" || { echo "Could not safely stop SIFO; aborting uninstall." >&2; exit 1; }; fi
rm -f "$BIN_DIR/sifo" "$BIN_DIR/sifo-start" "$BIN_DIR/sifo-stop" "$BIN_DIR/sifo-status" "$BIN_DIR/sifo-logs"
if [[ "$MODE" == "purge" ]]; then
 rm -rf -- "$HOME_SIFO"
 printf '%s✓ SIFO application, model database, and attachment database removed.%s\n' "$G" "$N"
else
 rm -rf -- "$HOME_SIFO/venv" "$HOME_SIFO/bin" "$HOME_SIFO/logs" "$HOME_SIFO/run" "$HOME_SIFO/downloads"
 rm -f -- "$HOME_SIFO/state.sqlite3" "$HOME_SIFO/orchestration.sqlite3"
 rmdir "$HOME_SIFO" 2>/dev/null || true
 printf '%s✓ SIFO application removed. Model and uploaded attachments preserved:%s\n  Model:       %s/models/olmo3-native.sqlite3\n  Attachments: %s/attachments.sqlite3\n' "$G" "$N" "$HOME_SIFO" "$HOME_SIFO"
 printf '  To remove model data later: %s/uninstall.sh --purge\n' "$HOME_SIFO"
fi
printf '\nNo systemd service, login autorun, boot hook, or other Ollama service was changed.\n'
