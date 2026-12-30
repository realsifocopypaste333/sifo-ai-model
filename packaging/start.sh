#!/usr/bin/env bash
set -Eeuo pipefail
HOME_SIFO="$HOME/.local/share/sifo"; BIN="$HOME_SIFO/venv/bin/sifo"; DB="$HOME_SIFO/models/olmo3-native.sqlite3"
PIDFILE="$HOME_SIFO/run/webchat.pid"; LOG="$HOME_SIFO/logs/webchat.log"
HOST="$(printenv SIFO_HOST || true)"; [[ -n "$HOST" ]] || HOST="127.0.0.1"; PORT="$(printenv SIFO_PORT || true)"; [[ -n "$PORT" ]] || PORT="11435"; BACKEND="$(printenv SIFO_BACKEND || true)"; [[ -n "$BACKEND" ]] || BACKEND="auto"; CONTEXT_TOKENS="$(printenv SIFO_CONTEXT_TOKENS || true)"; [[ -n "$CONTEXT_TOKENS" ]] || CONTEXT_TOKENS="32768"
case "$BACKEND" in
  auto|cpu|vulkan) ;;
  *) printf "Unsupported SIFO_BACKEND: %s (use auto, cpu or vulkan).\n" "$BACKEND" >&2; exit 2 ;;
esac
[[ "$CONTEXT_TOKENS" =~ ^[1-9][0-9]{0,4}$ ]] || { printf "SIFO_CONTEXT_TOKENS must be an integer from 1 to 65536.\\n" >&2; exit 2; }
(( CONTEXT_TOKENS <= 65536 )) || { printf "SIFO_CONTEXT_TOKENS cannot exceed the OLMo 3 checkpoint maximum of 65536.\\n" >&2; exit 2; }
START_TIMEOUT="${SIFO_START_TIMEOUT:-120}"
[[ "$START_TIMEOUT" =~ ^[1-9][0-9]*$ ]] || { printf "SIFO_START_TIMEOUT must be a positive integer.\n" >&2; exit 2; }
C=$'\033[1;36m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; R=$'\033[1;31m'; N=$'\033[0m'; [[ -t 1 ]] || { C=""; G=""; Y=""; R=""; N=""; }
printf '\n%s╭──────────────────────────────────────────────╮%s\n%s│              SIFO · NATIVE START             │%s\n%s╰──────────────────────────────────────────────╯%s\n' "$C" "$N" "$C" "$N" "$C" "$N"
[[ -x "$BIN" ]] || { echo "$R SIFO is not installed. Run ./install.sh.$N" >&2; exit 1; }
[[ -s "$DB" ]] || { echo "$R Model database not found: $DB$N" >&2; exit 1; }
mkdir -p "$(dirname "$PIDFILE")" "$(dirname "$LOG")"
if [[ -s "$PIDFILE" ]]; then
 old="$(cat "$PIDFILE" 2>/dev/null || true)"
 if [[ "$old" =~ ^[0-9]+$ ]] && kill -0 "$old" 2>/dev/null; then
  if tr '\0' ' ' < "/proc/$old/cmdline" 2>/dev/null | grep -q 'ollama-native-serve'; then printf '%s✓ SIFO is already running (PID %s).%s\nWeb chat: http://%s:%s/\n' "$G" "$old" "$N" "$HOST" "$PORT"; exit 0; fi
  echo "$Y The stale PID file points to another process; leaving it untouched.$N"
 fi
 rm -f "$PIDFILE"
fi
if command -v curl >/dev/null 2>&1 && curl -fsS --max-time 1 "http://$HOST:$PORT/" >/dev/null 2>&1; then echo "$Y Port $PORT is already in use. Choose another port: SIFO_PORT=11436 sifo-start$N"; exit 1; fi
printf '  Host     : %s\n  Port     : %s\n  Backend  : %s\n  Context  : %s tokens\n  Database : %s\n  Log      : %s\n' "$HOST" "$PORT" "$BACKEND" "$CONTEXT_TOKENS" "$DB" "$LOG"
if [[ "$BACKEND" == "vulkan" ]]; then
 printf '  GPU policy: physical Vulkan first; Mesa Lavapipe/llvmpipe only if no compatible physical GPU; fail closed\n'
elif [[ "$BACKEND" == "auto" ]]; then
 printf '  GPU policy: physical Vulkan first; Mesa Lavapipe/llvmpipe only if no compatible physical GPU; fail closed\n'
fi
printf '\n%sStarting native inference process...%s\n' "$C" "$N"
nohup env SIFO_HOME="$HOME_SIFO" "$BIN" ollama-native-serve --db "$DB" --host "$HOST" --port "$PORT" --backend "$BACKEND" --context-tokens "$CONTEXT_TOKENS" >>"$LOG" 2>&1 </dev/null &
pid=$!; printf '%s\n' "$pid" > "$PIDFILE"
for attempt in $(seq 1 "$START_TIMEOUT"); do
 if ! kill -0 "$pid" 2>/dev/null; then rm -f "$PIDFILE"; echo "$R Startup failed. Last log lines:$N"; tail -n 35 "$LOG" 2>/dev/null || true; exit 1; fi
 if command -v curl >/dev/null 2>&1 && curl -fsS --max-time 1 "http://$HOST:$PORT/" >/dev/null 2>&1; then
  printf '\n%s✓ SIFO NATIVE ONLINE%s\nPID: %s\nWeb chat: %shttp://%s:%s/%s\nAPI: http://%s:%s/api/chat\n\nStop: sifo-stop · Status: sifo-status · Logs: sifo-logs\n' "$G" "$N" "$pid" "$G" "$HOST" "$PORT" "$N" "$HOST" "$PORT"; exit 0
 fi
 sleep 1
done
printf "%s SIFO did not respond within %s seconds. Last log lines:%s\n" "$Y" "$START_TIMEOUT" "$N"
tail -n 50 "$LOG" 2>/dev/null || true
printf "Inspect with: sifo-status and sifo-logs\n"
exit 1
