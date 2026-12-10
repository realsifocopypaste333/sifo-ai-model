#!/usr/bin/env bash
set -euo pipefail

SIFO_VENV="${SIFO_VENV:-$HOME/.local/share/sifo/venv}"
SIFO_BIN="$SIFO_VENV/bin/sifo"
MODEL="${SIFO_OLLAMA_MODEL_NAME:-sifo-sqlite-git-orchestrator}"

if [[ ! -x "$SIFO_BIN" ]]; then
  printf 'SIFO is not installed. Run bash scripts/setup-ollama-olmo3.sh first.\n' >&2
  exit 1
fi
if ! command -v ollama >/dev/null 2>&1; then
  printf 'Ollama executable not found; install/configure it yourself first.\n' >&2
  exit 1
fi

case "${1:-help}" in
  chat)
    shift
    exec ollama run "$MODEL" "$@"
    ;;
  plan)
    shift
    if [[ "$#" -lt 2 ]]; then
      printf 'Usage: bash scripts/use-sifo-ollama.sh plan REPOSITORY_PATH "REQUEST"\n' >&2
      exit 2
    fi
    repo="$1"
    request="$2"
    shift 2
    exec "$SIFO_BIN" orch plan --repo "$repo" --request "$request" --model "$MODEL" "$@"
    ;;
  approve)
    shift
    if [[ "$#" -ne 1 ]]; then
      printf 'Usage: bash scripts/use-sifo-ollama.sh approve RUN_ID\n' >&2
      exit 2
    fi
    exec "$SIFO_BIN" orch run approve "$1"
    ;;
  show)
    shift
    if [[ "$#" -ne 1 ]]; then
      printf 'Usage: bash scripts/use-sifo-ollama.sh show RUN_ID\n' >&2
      exit 2
    fi
    exec "$SIFO_BIN" orch run show "$1"
    ;;
  help|--help|-h)
    cat <<'HELP'
SIFO SQLite-Git Orchestrator on the existing Ollama service

  bash scripts/use-sifo-ollama.sh chat
      Start a normal local Ollama chat with the SIFO model.

  bash scripts/use-sifo-ollama.sh plan /path/to/git/repository "Check status"
      Ask the model to plan typed Git/SQLite actions. Planning does not execute.

  bash scripts/use-sifo-ollama.sh show RUN_ID
      Inspect a saved plan and its status.

  bash scripts/use-sifo-ollama.sh approve RUN_ID
      Explicitly approve and execute the saved plan. Git writes are approval-gated.

The script does not start, stop, install, or reconfigure Ollama or Vulkan.
HELP
    ;;
  *)
    printf 'Unknown command: %s\n' "$1" >&2
    exit 2
    ;;
esac
