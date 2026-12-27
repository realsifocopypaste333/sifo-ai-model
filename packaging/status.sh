#!/usr/bin/env bash
set -Eeuo pipefail
HOME_SIFO="$HOME/.local/share/sifo"; PIDFILE="$HOME_SIFO/run/webchat.pid"
HOST="$(printenv SIFO_HOST || true)"; [[ -n "$HOST" ]] || HOST="127.0.0.1"; PORT="$(printenv SIFO_PORT || true)"; [[ -n "$PORT" ]] || PORT="11435"
G=$'\033[1;32m'; Y=$'\033[1;33m'; C=$'\033[1;36m'; N=$'\033[0m'; [[ -t 1 ]] || { G=""; Y=""; C=""; N=""; }
printf '\n%sSIFO NATIVE STATUS%s\n  Install: %s\n  Model:   ' "$C" "$N" "$HOME_SIFO"
if [[ -s "$HOME_SIFO/models/olmo3-native.sqlite3" ]]; then du -h "$HOME_SIFO/models/olmo3-native.sqlite3" | awk '{print $1 " · SQLite model present"}'; else printf 'missing\n'; fi
if [[ -s "$PIDFILE" ]]; then
 pid="$(cat "$PIDFILE" 2>/dev/null || true)"
 if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null && tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null | grep -q 'ollama-native-serve'; then
  printf '  Process: %sRUNNING%s · PID %s\n' "$G" "$N" "$pid"
  if command -v curl >/dev/null 2>&1 && curl -fsS --max-time 2 "http://$HOST:$PORT/" >/dev/null 2>&1; then printf '  HTTP:    %sREADY%s · http://%s:%s/\n' "$G" "$N" "$HOST" "$PORT"; else printf '  HTTP:    %sstarting / not responding%s\n' "$Y" "$N"; fi
 else printf '  Process: %sSTOPPED / stale PID file%s\n' "$Y" "$N"; fi
else printf '  Process: %sSTOPPED%s\n' "$Y" "$N"; fi
printf '  Control: sifo-start · sifo-stop · sifo-logs\n'
