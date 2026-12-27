#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v python >/dev/null 2>&1; then
  echo "Python not found. Activate the project virtual environment first." >&2
  exit 1
fi
python -c 'import sys; assert sys.version_info >= (3, 11), "SIFO requires Python 3.11+"'

python -m compileall -q src training
if python -c 'import ruff' >/dev/null 2>&1 || command -v ruff >/dev/null 2>&1; then
  ruff check .
fi
python -m pytest -q
