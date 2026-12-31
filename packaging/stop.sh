#!/usr/bin/env bash
set -Eeuo pipefail
HOME_SIFO="$HOME/.local/share/sifo"
BIN="$HOME_SIFO/venv/bin/sifo"
DB="$HOME_SIFO/models/olmo3-native.sqlite3"
PIDFILE="$HOME_SIFO/run/webchat.pid"
C=$'\033[1;36m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; R=$'\033[1;31m'; N=$'\033[0m'; [[ -t 1 ]] || { C=""; G=""; Y=""; R=""; N=""; }
printf '\n%s╭──────────────────────────────────────────────╮%s\n%s│               SIFO · NATIVE STOP             │%s\n%s╰──────────────────────────────────────────────╯%s\n' "$C" "$N" "$C" "$N" "$C" "$N"

process_is_running() {
  local candidate="$1" state
  [[ "$candidate" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$candidate" 2>/dev/null || return 1
  [[ -r "/proc/$candidate/stat" ]] || return 1
  state="$(sed 's/^.*) //' "/proc/$candidate/stat" | cut -d ' ' -f 1)"
  [[ "$state" != "Z" && "$state" != "X" ]]
}

is_sifo_process() {
  local candidate="$1" command_line environment
  process_is_running "$candidate" || return 1
  [[ -r "/proc/$candidate/cmdline" && -r "/proc/$candidate/environ" ]] || return 1

  command_line="$(tr '\0' ' ' < "/proc/$candidate/cmdline" 2>/dev/null || true)"
  [[ "$command_line" == *"$BIN"* ]] || return 1
  [[ "$command_line" == *"ollama-native-serve"* ]] || return 1
  [[ "$command_line" == *"$DB"* ]] || return 1

  environment="$(tr '\0' '\n' < "/proc/$candidate/environ" 2>/dev/null || true)"
  grep -Fqx -- "SIFO_HOME=$HOME_SIFO" <<< "$environment"
}

find_sifo_processes() {
  local cmdfile candidate
  for cmdfile in /proc/[0-9]*/cmdline; do
    [[ -r "$cmdfile" ]] || continue
    candidate="$(sed -n 's#^/proc/\([0-9][0-9]*\)/cmdline$#\1#p' <<< "$cmdfile")"
    [[ -n "$candidate" ]] || continue
    if is_sifo_process "$candidate"; then
      printf '%s\n' "$candidate"
    fi
  done
}

remove_pidfile_for_pid() {
  local expected_pid="$1" recorded_pid
  [[ -s "$PIDFILE" ]] || return 0
  recorded_pid="$(cat "$PIDFILE" 2>/dev/null || true)"
  [[ "$recorded_pid" == "$expected_pid" ]] && rm -f "$PIDFILE"
}

pid=""
if [[ -e "$PIDFILE" ]]; then
  if [[ -s "$PIDFILE" ]]; then
    IFS= read -r pid < "$PIDFILE" || true
  fi
  if [[ ! "$pid" =~ ^[0-9]+$ ]] || ! process_is_running "$pid"; then
    rm -f "$PIDFILE"
    pid=""
  elif ! is_sifo_process "$pid"; then
    # A live PID can have been reused since the PID file was written. Never
    # signal that unrelated process; discard the stale reference and discover
    # the actual SIFO server using its full process identity instead.
    printf '%sPID %s no longer identifies SIFO; discarding the stale PID file.%s\n' "$Y" "$pid" "$N"
    rm -f "$PIDFILE"
    pid=""
  fi
fi

if [[ -z "$pid" ]]; then
  discovered_pids="$(find_sifo_processes)"
  if [[ -z "$discovered_pids" ]]; then
    printf '%sNo matching SIFO server process found; nothing to stop.%s\n' "$Y" "$N"
    exit 0
  fi
  if [[ "$discovered_pids" == *$'\n'* ]]; then
    printf '%sFound multiple matching SIFO servers. Refusing to stop an ambiguous process set.%s\n' "$R" "$N" >&2
    exit 1
  fi
  pid="$discovered_pids"
  printf 'Discovered SIFO server without a PID file (PID %s).\n' "$pid"
fi

if ! is_sifo_process "$pid"; then
  if ! process_is_running "$pid"; then
    remove_pidfile_for_pid "$pid"
    printf '%sSIFO process already exited.%s\n' "$Y" "$N"
    exit 0
  fi
  printf '%sSIFO PID %s failed process identity verification. It will not be stopped.%s\n' "$R" "$pid" "$N" >&2
  exit 1
fi

printf 'Sending SIGTERM to verified SIFO PID %s...\n' "$pid"
if ! kill -TERM "$pid" 2>/dev/null; then
  if ! process_is_running "$pid"; then
    remove_pidfile_for_pid "$pid"
    printf '%sSIFO process already exited.%s\n' "$Y" "$N"
    exit 0
  fi
  printf '%sCould not send SIGTERM to SIFO PID %s.%s\n' "$R" "$pid" "$N" >&2
  exit 1
fi

for i in $(seq 1 20); do
  if ! process_is_running "$pid"; then
    remove_pidfile_for_pid "$pid"
    printf '%s✓ SIFO stopped successfully.%s\n' "$G" "$N"
    exit 0
  fi
  sleep 1
done

if is_sifo_process "$pid"; then
  printf '%sTimed out; sending SIGKILL to the still-verified SIFO PID.%s\n' "$Y" "$N"
  kill -KILL "$pid" 2>/dev/null || true
  for i in $(seq 1 5); do
    if ! process_is_running "$pid"; then
      remove_pidfile_for_pid "$pid"
      printf '%s✓ SIFO process stopped.%s\n' "$G" "$N"
      exit 0
    fi
    sleep 1
  done
  printf '%sSIFO PID %s did not exit after SIGKILL.%s\n' "$R" "$pid" "$N" >&2
  exit 1
fi

if process_is_running "$pid"; then
  printf '%sPID %s no longer identifies the verified SIFO process. Refusing SIGKILL.%s\n' "$R" "$pid" "$N" >&2
  exit 1
fi
remove_pidfile_for_pid "$pid"
printf '%s✓ SIFO stopped successfully.%s\n' "$G" "$N"
