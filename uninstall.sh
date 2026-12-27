#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)"
exec "$ROOT/packaging/uninstall.sh" "$@"
