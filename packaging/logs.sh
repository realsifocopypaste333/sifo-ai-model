#!/usr/bin/env bash
set -Eeuo pipefail
LOG="$HOME/.local/share/sifo/logs/webchat.log"
if [[ ! -f "$LOG" ]]; then echo "Belum ada log SIFO: $LOG"; exit 0; fi
if [[ "$#" -eq 0 ]]; then printf '\nSIFO Native · live log (Ctrl+C untuk keluar)\n\n'; exec tail -n 80 -f "$LOG"; fi
if [[ "$1" == "--lines" ]]; then N=100; [[ "$#" -lt 2 ]] || N="$2"; exec tail -n "$N" "$LOG"; fi
if [[ "$1" == "--help" || "$1" == "-h" ]]; then echo "Usage: sifo-logs [--lines NUMBER]"; exit 0; fi
echo "Usage: sifo-logs [--lines NUMBER]" >&2; exit 2
