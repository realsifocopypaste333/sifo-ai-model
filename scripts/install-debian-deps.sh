#!/usr/bin/env bash
set -euo pipefail

if [[ ! -r /etc/debian_version ]]; then
  echo "This helper supports Debian and Debian-derived distributions only." >&2
  exit 1
fi

if [[ $EUID -eq 0 ]]; then
  SUDO=()
elif command -v sudo >/dev/null 2>&1; then
  SUDO=(sudo)
else
  echo "Install packages as root or install sudo and rerun this script." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
"${SUDO[@]}" apt-get update
"${SUDO[@]}" apt-get install -y --no-install-recommends \
  ca-certificates git build-essential pkg-config \
  python3 python3-venv python3-dev python3-pip \
  sqlite3 libsqlite3-dev \
  libvulkan1 libvulkan-dev mesa-vulkan-drivers vulkan-tools

cat <<'EOF'
Debian dependencies installed.

Next:
  python3 -m venv .venv
  . .venv/bin/activate
  python -m pip install --upgrade pip
  python -m pip install -e '.[dev,import,inference]'
  ./scripts/build-native-debian.sh
  ./scripts/test-debian.sh

Vulkan note: mesa-vulkan-drivers supplies software/available Mesa ICDs where
supported. For an AMD/Intel/NVIDIA GPU, install the correct vendor driver and
Vulkan ICD for that hardware. This script does not replace or reconfigure an
existing GPU driver.
EOF
