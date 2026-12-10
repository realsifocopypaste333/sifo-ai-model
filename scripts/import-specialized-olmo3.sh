#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "\${BASH_SOURCE[0]}")/.." && pwd)"
SIFO_VENV="\${SIFO_VENV:-$HOME/.local/share/sifo/venv}"
SIFO_BIN="$SIFO_VENV/bin/sifo"
MERGED_DIR="\${1:-$ROOT/artifacts/sifo-sqlite-git-orchestrator/merged_model}"
REVISION="\${2:?Usage: bash scripts/import-specialized-olmo3.sh MERGED_MODEL_DIR BASE_REVISION_SHA}"
MODEL_ID="\${SIFO_SPECIALIZED_MODEL_ID:-sifo-sqlite-git-orchestrator-v1}"
DB="\${SIFO_MODEL_DB:-$HOME/.local/share/sifo/models/sifo-specialized.sqlite3}"
OUTPUT_DIR="\${SIFO_SPECIALIZED_OUTPUT_DIR:-$HOME/.local/share/sifo/exports/sifo-sqlite-git-orchestrator}"
LLAMA_CPP_DIR="\${LLAMA_CPP_DIR:-$HOME/.local/share/sifo/tools/llama.cpp-converter}"
MODEL_NAME="\${SIFO_OLLAMA_MODEL_NAME:-sifo-sqlite-git-orchestrator}"

if [[ ! -x "$SIFO_BIN" ]]; then
  printf 'SIFO virtualenv not found. Run scripts/setup-ollama-olmo3.sh first.\n' >&2
  exit 1
fi
if [[ ! -d "$MERGED_DIR" || ! -f "$MERGED_DIR/config.json" ]]; then
  printf 'Merged specialized checkpoint not found: %s\n' "$MERGED_DIR" >&2
  exit 1
fi
if [[ ! "$REVISION" =~ ^[0-9a-fA-F]{40}$ ]]; then
  printf 'Base revision must be a 40-character immutable Hugging Face commit SHA.\n' >&2
  exit 1
fi
if [[ -e "$OUTPUT_DIR" && "\${SIFO_OVERWRITE:-0}" != "1" ]]; then
  printf 'Output already exists: %s\nSet SIFO_OVERWRITE=1 to replace it.\n' "$OUTPUT_DIR" >&2
  exit 1
fi
mkdir -p "$(dirname -- "$DB")" "$(dirname -- "$OUTPUT_DIR")"
"$SIFO_BIN" model-import-olmo3 --source-dir "$MERGED_DIR" --revision "$REVISION" --db "$DB" --model-id "$MODEL_ID"
EXPORT_ARGS=(--db "$DB" --model-id "$MODEL_ID" --output-dir "$OUTPUT_DIR" --llama-cpp-dir "$LLAMA_CPP_DIR" --name "$MODEL_NAME" --quantize "\${SIFO_QUANTIZE:-q4_K_M}" --create)
if [[ "\${SIFO_OVERWRITE:-0}" == "1" ]]; then EXPORT_ARGS+=(--overwrite); fi
"$SIFO_BIN" model-export-ollama-olmo3 "\${EXPORT_ARGS[@]}"
