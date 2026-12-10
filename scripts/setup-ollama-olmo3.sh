#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${SIFO_PYTHON:-python3}"
SIFO_VENV="${SIFO_VENV:-$HOME/.local/share/sifo/venv}"
SIFO_BIN="$SIFO_VENV/bin/sifo"
LLAMA_CPP_DIR="${LLAMA_CPP_DIR:-$HOME/.local/share/sifo/tools/llama.cpp-converter}"
CONVERTER_VENV="$LLAMA_CPP_DIR/.venv-convert"
DB="${SIFO_MODEL_DB:-$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3}"
DOWNLOAD_DIR="${SIFO_MODEL_DOWNLOAD_DIR:-$HOME/.local/share/sifo/downloads/OLMo3-1B-stage4-Instruct}"
OUTPUT_DIR="${SIFO_MODEL_OUTPUT_DIR:-$HOME/.local/share/sifo/exports/olmo3-1b-stage4-instruct}"
MODEL_ID="${SIFO_MODEL_ID:-olmo3-1b-stage4-instruct}"
MODEL_NAME="${SIFO_OLLAMA_MODEL_NAME:-sifo-sqlite-git-orchestrator}"
QUANTIZE="${SIFO_QUANTIZE:-q4_K_M}"

for command in git cmake make c++ "$PYTHON"; do
  if ! command -v "$command" >/dev/null 2>&1; then
    printf 'Missing required command: %s\n' "$command" >&2
    printf 'On Debian: sudo apt install git cmake build-essential python3-venv\n' >&2
    exit 1
  fi
done

if [[ ! -x "$SIFO_VENV/bin/python" ]]; then
  mkdir -p "$(dirname -- "$SIFO_VENV")"
  "$PYTHON" -m venv "$SIFO_VENV"
fi
"$SIFO_VENV/bin/python" -m pip install --upgrade pip
"$SIFO_VENV/bin/python" -m pip install -e "$ROOT[import]"

if ! command -v ollama >/dev/null 2>&1; then
  printf 'Ollama executable not found; SIFO will not install or configure it.\\n' >&2
  exit 1
fi
"$SIFO_BIN" ollama status

if [[ -e "$OUTPUT_DIR" && "${SIFO_OVERWRITE:-0}" != "1" ]]; then
  printf 'Output already exists: %s\n' "$OUTPUT_DIR" >&2
  printf 'Set SIFO_OVERWRITE=1 to replace the previous export.\n' >&2
  exit 1
fi

if [[ ! -d "$LLAMA_CPP_DIR/.git" ]]; then
  if [[ -e "$LLAMA_CPP_DIR" ]]; then
    printf 'Refusing to overwrite non-Git directory: %s\n' "$LLAMA_CPP_DIR" >&2
    exit 1
  fi
  mkdir -p "$(dirname -- "$LLAMA_CPP_DIR")"
  git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$LLAMA_CPP_DIR"
fi

if [[ ! -f "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" ]]; then
  printf 'OLMo 3 GGUF converter is missing: %s\n' "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" >&2
  exit 1
fi

QUANTIZER="$LLAMA_CPP_DIR/build/bin/llama-quantize"
if [[ ! -x "$QUANTIZER" ]]; then
  cmake -S "$LLAMA_CPP_DIR" -B "$LLAMA_CPP_DIR/build" \
    -DGGML_VULKAN=OFF -DGGML_CUDA=OFF \
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
  cmake --build "$LLAMA_CPP_DIR/build" --target llama-quantize \
    -j"${LLAMA_BUILD_JOBS:-1}"
fi

if [[ ! -x "$CONVERTER_VENV/bin/python" ]]; then
  "$PYTHON" -m venv "$CONVERTER_VENV"
fi
"$CONVERTER_VENV/bin/python" -m pip install --upgrade pip
"$CONVERTER_VENV/bin/python" -m pip install \
  -r "$LLAMA_CPP_DIR/requirements/requirements-convert_hf_to_gguf.txt"

mkdir -p "$(dirname -- "$DB")" "$(dirname -- "$DOWNLOAD_DIR")" "$(dirname -- "$OUTPUT_DIR")"

COMMON_ARGS=(
  --db "$DB"
  --model-id "$MODEL_ID"
  --output-dir "$OUTPUT_DIR"
  --llama-cpp-dir "$LLAMA_CPP_DIR"
  --quantize "$QUANTIZE"
  --name "$MODEL_NAME"
)
if [[ "${SIFO_OVERWRITE:-0}" == "1" ]]; then
  COMMON_ARGS+=(--overwrite)
fi
if [[ -n "${SIFO_MODEL_REVISION:-}" ]]; then
  COMMON_ARGS+=(--revision "$SIFO_MODEL_REVISION")
fi

if "$SIFO_BIN" model-info-olmo3 --db "$DB" --model-id "$MODEL_ID" >/dev/null 2>&1; then
  printf 'Found an imported OLMo 3 checkpoint in SQLite; skipping Hugging Face download/import.\n'
  "$SIFO_BIN" model-export-ollama-olmo3 "${COMMON_ARGS[@]}" --create
else
  printf 'No imported OLMo 3 checkpoint found; downloading, importing, converting and creating the model.\n'
  "$SIFO_BIN" model-setup-ollama-olmo3 \
    --download-dir "$DOWNLOAD_DIR" \
    "${COMMON_ARGS[@]}"
fi
