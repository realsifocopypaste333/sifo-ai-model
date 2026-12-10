#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "\${BASH_SOURCE[0]}")/.." && pwd)"
REVISION="\${1:?Usage: bash scripts/build-specialized-olmo3.sh BASE_MODEL_REVISION_SHA}"
SIFO_VENV="\${SIFO_VENV:-$HOME/.local/share/sifo/venv}"
SIFO_BIN="$SIFO_VENV/bin/sifo"
OUTPUT_DIR="\${SIFO_TRAIN_OUTPUT_DIR:-$ROOT/artifacts/sifo-sqlite-git-orchestrator}"
MERGED_DIR="$OUTPUT_DIR/merged_model"
DB="\${SIFO_SPECIALIZED_DB:-$HOME/.local/share/sifo/models/sifo-specialized.sqlite3}"

if [[ ! "$REVISION" =~ ^[0-9a-fA-F]{40}$ ]]; then
  printf 'BASE_MODEL_REVISION_SHA must be a 40-character immutable Hugging Face commit SHA.\n' >&2
  exit 1
fi
if [[ ! -x "$SIFO_BIN" ]]; then
  printf 'Run scripts/setup-ollama-olmo3.sh first to install SIFO and llama.cpp conversion tools.\n' >&2
  exit 1
fi
cd "$ROOT"
"$SIFO_VENV/bin/python" -m pip install -e "$ROOT[training]"
"$SIFO_VENV/bin/python" training/train_lora.py \
  --base-model ArchSpace-Collection/OLMo3-1B-stage4-instruct \
  --revision "$REVISION" \
  --dataset training/sqlite_git_orchestration.jsonl \
  --output-dir "$OUTPUT_DIR"
SIFO_MODEL_DB="$DB" SIFO_SPECIALIZED_OUTPUT_DIR="\${SIFO_SPECIALIZED_OUTPUT_DIR:-$HOME/.local/share/sifo/exports/sifo-sqlite-git-orchestrator}" \
  bash scripts/import-specialized-olmo3.sh "$MERGED_DIR" "$REVISION"
