#!/usr/bin/env bash
set -Eeuo pipefail
HOME_SIFO="$HOME/.local/share/sifo"; PIDFILE="$HOME_SIFO/run/webchat.pid"
C=$'\033[1;36m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; R=$'\033[1;31m'; N=$'\033[0m'; [[ -t 1 ]] || { C=""; G=""; Y=""; R=""; N=""; }
printf '\n%s╭──────────────────────────────────────────────╮%s\n%s│               SIFO · NATIVE STOP             │%s\n%s╰──────────────────────────────────────────────╯%s\n' "$C" "$N" "$C" "$N" "$C" "$N"
if [[ ! -s "$PIDFILE" ]]; then printf '%sSIFO is not recorded as running.%s\n' "$Y" "$N"; exit 0; fi
pid="$(cat "$PIDFILE" 2>/dev/null || true)"
if [[ ! "$pid" =~ ^[0-9]+$ ]] || ! kill -0 "$pid" 2>/dev/null; then rm -f "$PIDFILE"; printf '%sRemoved the stale PID file; no active process was found.%s\n' "$Y" "$N"; exit 0; fi
cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)"
if [[ "$cmd" != *ollama-native-serve* || "$cmd" != *"$HOME_SIFO"* ]]; then printf '%sPID %s is not a recognized SIFO process. It will not be stopped.%s\n' "$R" "$pid" "$N" >&2; exit 1; fi
printf 'Sending SIGTERM to SIFO PID %s...\n' "$pid"; kill -TERM "$pid"
for i in $(seq 1 20); do if ! kill -0 "$pid" 2>/dev/null; then rm -f "$PIDFILE"; printf '%s✓ SIFO stopped successfully.%s\n' "$G" "$N"; exit 0; fi; sleep 1; done
printf '%sTimed out; sending SIGKILL to the verified PID.%s\n' "$Y" "$N"; kill -KILL "$pid" 2>/dev/null || true; rm -f "$PIDFILE"; printf '%s✓ SIFO process stopped.%s\n' "$G" "$N"
