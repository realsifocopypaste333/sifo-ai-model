#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CXX="${CXX:-c++}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build/native}"
OUT="$BUILD_DIR/sifo-runtime-primitives-test"

if ! command -v "$CXX" >/dev/null 2>&1; then
  echo "C++ compiler '$CXX' not found. Run scripts/install-debian-deps.sh first." >&2
  exit 1
fi

mkdir -p "$BUILD_DIR"
echo "[SIFO] compiling bounded native runtime primitives"
"$CXX" -std=c++17 -O3 -Wall -Wextra -Werror -pthread \
  -I "$ROOT/native" \
  "$ROOT/native/tests/runtime_primitives_test.cpp" \
  -o "$OUT"

echo "[SIFO] running native runtime tests"
"$OUT"
echo "[SIFO] native primitive build and tests passed: $OUT"
