#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${SIFO_PYTHON:-python3}"
SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
export SIFO_HOME
SIFO_VENV="${SIFO_VENV:-$SIFO_HOME/venv}"
SIFO_BIN="$SIFO_VENV/bin/sifo"
LLAMA_CPP_DIR="${LLAMA_CPP_DIR:-$SIFO_HOME/tools/llama.cpp-virtual-vulkan}"
LLAMA_CPP_COMMIT="${SIFO_LLAMA_CPP_COMMIT:-62e9a6c5690a52758c4c0e0ae2512b3f5ddb6d1c}"
CONVERTER_VENV="$LLAMA_CPP_DIR/.venv-convert"
DB="${SIFO_MODEL_DB:-$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3}"
export SIFO_MODEL_DB="$DB"
DOWNLOAD_DIR="${SIFO_MODEL_DOWNLOAD_DIR:-$SIFO_HOME/downloads/OLMo3-1B-stage4-Instruct}"
QUANTIZE="${SIFO_QUANTIZE:-q4_K_M}"
JOBS="${LLAMA_BUILD_JOBS:-1}"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
need_command() { command -v "$1" >/dev/null 2>&1 || die "Missing $1. Install Debian prerequisites first."; }

for command in git cmake c++ make "$PYTHON" dpkg-query; do need_command "$command"; done

missing=()
for package in build-essential cmake git python3-venv libvulkan-dev glslc fuse3; do
  dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -q 'install ok installed' || missing+=("$package")
done
if ! dpkg-query -W -f='${Status}' libfuse2t64 2>/dev/null | grep -q 'install ok installed' \
   && ! dpkg-query -W -f='${Status}' libfuse2 2>/dev/null | grep -q 'install ok installed'; then
  missing+=(libfuse2t64)
fi
if (("${#missing[@]}" > 0)); then
  printf 'Install required Debian packages:\n  sudo apt update && sudo apt install %s\n' "${missing[*]}" >&2
  exit 1
fi
[[ -c /dev/fuse ]] || die "/dev/fuse is unavailable. Load the fuse kernel module and retry."
[[ -r /dev/fuse && -w /dev/fuse ]] || die "Current user cannot access /dev/fuse. Check FUSE group permissions, then log out and back in."

mkdir -p "$SIFO_HOME" "$(dirname -- "$DB")" "$(dirname -- "$DOWNLOAD_DIR")"
if [[ ! -x "$SIFO_VENV/bin/python" ]]; then "$PYTHON" -m venv "$SIFO_VENV"; fi
"$SIFO_VENV/bin/python" -m pip install --upgrade pip
"$SIFO_VENV/bin/python" -m pip install -e "$ROOT[import,virtual-gguf]"

if [[ ! -d "$LLAMA_CPP_DIR/.git" ]]; then
  [[ ! -e "$LLAMA_CPP_DIR" ]] || die "Refusing to overwrite non-Git path: $LLAMA_CPP_DIR"
  mkdir -p "$(dirname -- "$LLAMA_CPP_DIR")"
  git clone https://github.com/ggml-org/llama.cpp.git "$LLAMA_CPP_DIR"
else
  [[ -z "$(git -C "$LLAMA_CPP_DIR" status --porcelain)" ]] || die "llama.cpp tree is dirty; commit/stash it or choose a clean LLAMA_CPP_DIR."
fi
git -C "$LLAMA_CPP_DIR" fetch --depth 1 origin "$LLAMA_CPP_COMMIT"
git -C "$LLAMA_CPP_DIR" checkout --detach "$LLAMA_CPP_COMMIT"

BUILD_DIR="$LLAMA_CPP_DIR/build-vulkan"
cmake -S "$LLAMA_CPP_DIR" -B "$BUILD_DIR" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_FLAGS_RELEASE="-O1 -DNDEBUG -g0" \
  -DCMAKE_CXX_FLAGS_RELEASE="-O1 -DNDEBUG -g0" \
  -DGGML_VULKAN=ON -DGGML_CUDA=OFF -DGGML_NATIVE=OFF \
  -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=OFF
cmake --build "$BUILD_DIR" --target llama-server llama-quantize --parallel "$JOBS"
LLAMA_SERVER="$BUILD_DIR/bin/llama-server"
[[ -x "$LLAMA_SERVER" ]] || die "Vulkan llama-server build did not produce $LLAMA_SERVER"
DEVICE_LIST="$("$LLAMA_SERVER" --list-devices 2>&1)" || die "llama-server --list-devices failed: $DEVICE_LIST"
grep -qi vulkan <<<"$DEVICE_LIST" || die "No Vulkan device found by the newly built llama-server: $DEVICE_LIST"
printf '%s\n' "$DEVICE_LIST"

if [[ ! -x "$CONVERTER_VENV/bin/python" ]]; then "$PYTHON" -m venv "$CONVERTER_VENV"; fi
"$CONVERTER_VENV/bin/python" -m pip install --upgrade pip
"$CONVERTER_VENV/bin/python" -m pip install \
  -r "$LLAMA_CPP_DIR/requirements/requirements-convert_hf_to_gguf.txt"
"$CONVERTER_VENV/bin/python" -c 'import torch; print("Converter PyTorch:", torch.__version__)'

SETUP_ARGS=(
  model-setup-virtual-gguf
  --db "$DB"
  --download-dir "$DOWNLOAD_DIR"
  --llama-cpp-dir "$LLAMA_CPP_DIR"
  --quantize "$QUANTIZE"
)
if [[ -n "${SIFO_MODEL_REVISION:-}" ]]; then
  SETUP_ARGS+=(--revision "$SIFO_MODEL_REVISION")
fi
"$SIFO_BIN" "${SETUP_ARGS[@]}"
"$SIFO_BIN" model-verify-gguf --db "$DB"
printf '\nRunning real end-to-end inference and Vulkan offload smoke test...\n'
bash "$ROOT/scripts/smoke-sqlite-virtual-olmo3.sh"

printf '\nSetup complete. Start the isolated SQLite/Vulkan runner with:\n'
printf '  %q\n' "$ROOT/scripts/run-sqlite-virtual-olmo3.sh"
printf '\nThis does not install, overwrite, restart, or reconfigure the existing Ollama service.\n'
