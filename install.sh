#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)"
INSTALLER="$ROOT/packaging/install.sh"
[[ -f "$ROOT/pyproject.toml" ]] || { printf 'Run install.sh from a SIFO repository checkout.\n' >&2; exit 2; }
[[ -r "$INSTALLER" ]] || { printf 'SIFO installer is missing: %s\n' "$INSTALLER" >&2; exit 2; }
exec bash "$INSTALLER" "$@"
