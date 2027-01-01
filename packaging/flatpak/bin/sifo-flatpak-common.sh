#!/bin/sh
# Shared environment for the GitHub-built SIFO Flatpak.
set -eu

APP_ID="io.github.realsifocopypaste333.SifoAI"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
SIFO_HOME="${SIFO_HOME:-$DATA_HOME/sifo}"
MODEL_DB="$SIFO_HOME/models/olmo3-native.sqlite3"
DOWNLOAD_CACHE="$SIFO_HOME/downloads/huggingface"
LOG_DIR="$SIFO_HOME/logs"
RUN_DIR="$SIFO_HOME/run"
LOG_FILE="$LOG_DIR/flatpak-webchat.log"
PID_FILE="$RUN_DIR/flatpak-webchat.pid"
SIFO_HOST="127.0.0.1"
SIFO_PORT="${SIFO_PORT:-11435}"
SIFO_CONTEXT_TOKENS="${SIFO_CONTEXT_TOKENS:-32768}"
SIFO_TENSOR_CACHE_MIB="${SIFO_TENSOR_CACHE_MIB:-32}"
SIFO_START_TIMEOUT="${SIFO_START_TIMEOUT:-180}"
WEB_URL="http://$SIFO_HOST:$SIFO_PORT/"

export SIFO_HOME
export SIFO_BACKEND=vulkan
export SIFO_REQUIRE_VULKAN=1
export SIFO_VULKAN_ALLOW_SOFTWARE=1
export WGPU_BACKEND_TYPE=Vulkan
export PYTHONUNBUFFERED=1
export PYTHONDONTWRITEBYTECODE=1

PYTHON_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
APP_SITE_PACKAGES="/app/lib/python$PYTHON_VERSION/site-packages"
if [ -d "$APP_SITE_PACKAGES" ]; then
  if [ -n "${PYTHONPATH:-}" ]; then
    PYTHONPATH="$APP_SITE_PACKAGES:$PYTHONPATH"
  else
    PYTHONPATH="$APP_SITE_PACKAGES"
  fi
  export PYTHONPATH
fi

mkdir -p "$SIFO_HOME/models" "$DOWNLOAD_CACHE" "$LOG_DIR" "$RUN_DIR"
