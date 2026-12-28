#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"

# The installer intentionally refuses root. GitHub-hosted Linux runners are
# non-root; skip only on unusual self-hosted runners that execute as root.
if [[ "$EUID" -eq 0 ]]; then
  printf '%s\n' 'SKIP: installer preflight smoke tests require a non-root user.'
  exit 0
fi

tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
fake_bin="$tmp/bin"
home="$tmp/home"
mkdir -p "$fake_bin" "$home"

for command_name in bash env readlink dirname; do
  command_path="$(command -v "$command_name")"
  ln -s "$command_path" "$fake_bin/$command_name"
done

cat > "$fake_bin/python3" <<'PYTHON'
#!/bin/sh
if [ "${FAKE_PYTHON_MODE:-ok}" = "too-old" ]; then
  exit 1
fi
exit 0
PYTHON
chmod 0755 "$fake_bin/python3"

run_installer() {
  local mode="$1"
  /usr/bin/env -i \
    HOME="$home" \
    PATH="$fake_bin" \
    FAKE_PYTHON_MODE="$mode" \
    /bin/bash "$ROOT/install.sh" 2>&1
}

# Exercise the public root entrypoint and verify that unsupported Python fails
# before the installer creates directories or downloads anything.
if output="$(run_installer too-old)"; then
  printf '%s\n' 'FAIL: installer accepted a Python version below 3.11.' >&2
  exit 1
fi
if [[ "$output" != *"Python 3.11+ required."* ]]; then
  printf '%s\n' "$output" >&2
  printf '%s\n' 'FAIL: missing or unexpected Python-version diagnostic.' >&2
  exit 1
fi
if [[ -e "$home/.local/share/sifo" ]]; then
  printf '%s\n' 'FAIL: Python-version preflight created the SIFO install directory.' >&2
  exit 1
fi
printf '%s\n' 'PASS: Python 3.11 guard rejects old Python without side effects.'

# A valid Python probe but a missing curl executable must also fail before
# directory creation. The restricted PATH deliberately contains no curl/wget.
if output="$(run_installer ok)"; then
  printf '%s\n' 'FAIL: installer continued without curl/wget.' >&2
  exit 1
fi
if [[ "$output" != *"curl missing."* ]]; then
  printf '%s\n' "$output" >&2
  printf '%s\n' 'FAIL: missing or unexpected curl diagnostic.' >&2
  exit 1
fi
if [[ -e "$home/.local/share/sifo" ]]; then
  printf '%s\n' 'FAIL: dependency preflight created the SIFO install directory.' >&2
  exit 1
fi
printf '%s\n' 'PASS: missing curl guard fails without creating install state.'
printf '%s\n' 'Installer safety preflight smoke tests passed.'
