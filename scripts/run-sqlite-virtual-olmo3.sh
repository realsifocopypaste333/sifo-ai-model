#!/usr/bin/env bash
set -Eeuo pipefail

SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
export SIFO_HOME
SIFO_VENV="${SIFO_VENV:-$SIFO_HOME/venv}"
LLAMA_CPP_DIR="${LLAMA_CPP_DIR:-$SIFO_HOME/tools/llama.cpp-virtual-vulkan}"
DB="${SIFO_MODEL_DB:-$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3}"
MOUNTPOINT="${SIFO_MODEL_MOUNTPOINT:-$SIFO_HOME/mnt/olmo3}"
PORT="${SIFO_PORT:-11435}"
MODEL_NAME="${SIFO_MODEL_NAME:-sifo-olmo3}"

[[ -x "$SIFO_VENV/bin/sifo" ]] || { printf 'SIFO is not installed in %s\n' "$SIFO_VENV" >&2; exit 1; }
[[ -x "$LLAMA_CPP_DIR/build-vulkan/bin/llama-server" ]] || { printf 'Vulkan llama-server is missing. Run scripts/setup-sqlite-virtual-olmo3.sh first.\n' >&2; exit 1; }
[[ -f "$DB" ]] || { printf 'SQLite model database is missing: %s\n' "$DB" >&2; exit 1; }

exec "$SIFO_VENV/bin/sifo" model-serve-gguf \
  --db "$DB" \
  --llama-server "$LLAMA_CPP_DIR/build-vulkan/bin/llama-server" \
  --mountpoint "$MOUNTPOINT" \
  --host 127.0.0.1 \
  --port "$PORT" \
  --ctx-size "${SIFO_CONTEXT_SIZE:-2048}" \
  --gpu-layers "${SIFO_GPU_LAYERS:-auto}" \
  --threads "${SIFO_THREADS:-2}" \
  --batch-size "${SIFO_BATCH_SIZE:-128}" \
  --ubatch-size "${SIFO_UBATCH_SIZE:-32}" \
  --cache-type "${SIFO_KV_CACHE:-q8_0}" \
  --ollama-compat \
  --model-name "$MODEL_NAME"
