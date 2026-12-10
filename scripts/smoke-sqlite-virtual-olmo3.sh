#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
export SIFO_HOME
PORT="${SIFO_SMOKE_PORT:-18435}"
MODEL_NAME="${SIFO_MODEL_NAME:-sifo-olmo3}"
RUNNER="$ROOT/scripts/run-sqlite-virtual-olmo3.sh"
[[ -x "$RUNNER" ]] || { printf 'Runner is missing or not executable: %s\n' "$RUNNER" >&2; exit 1; }
mkdir -p "$SIFO_HOME/logs" "$SIFO_HOME/mnt"
LOG="$(mktemp "$SIFO_HOME/logs/olmo3-smoke.XXXXXX.log")"
MOUNTPOINT="$SIFO_HOME/mnt/olmo3-smoke-$$"

python3 - "$PORT" <<'PY'
import socket, sys
port = int(sys.argv[1])
if not 1 <= port <= 65534:
    raise SystemExit("SIFO_SMOKE_PORT must be between 1 and 65534")
sockets = []
try:
    for candidate in (port, port + 1):
        sock = socket.socket()
        sock.bind(("127.0.0.1", candidate))
        sockets.append(sock)
except OSError as exc:
    raise SystemExit(f"Smoke-test ports {port}/{port + 1} are not both available: {exc}")
finally:
    for sock in sockets:
        sock.close()
PY

export SIFO_PORT="$PORT"
export SIFO_MODEL_MOUNTPOINT="$MOUNTPOINT"
export SIFO_GPU_LAYERS="${SIFO_GPU_LAYERS:-auto}"
"$RUNNER" >"$LOG" 2>&1 &
SERVER_PID=$!

cleanup() {
  if kill -0 "$SERVER_PID" 2>/dev/null; then
    kill -INT "$SERVER_PID" 2>/dev/null || true
    for _ in $(seq 1 30); do
      kill -0 "$SERVER_PID" 2>/dev/null || break
      sleep 1
    done
    kill -TERM "$SERVER_PID" 2>/dev/null || true
  fi
  wait "$SERVER_PID" 2>/dev/null || true
  if command -v fusermount3 >/dev/null 2>&1 && mountpoint -q "$MOUNTPOINT"; then
    fusermount3 -u "$MOUNTPOINT" || true
  elif command -v fusermount >/dev/null 2>&1 && mountpoint -q "$MOUNTPOINT"; then
    fusermount -u "$MOUNTPOINT" || true
  fi
}
trap cleanup EXIT

python3 - "$PORT" "$MODEL_NAME" <<'PY'
import json, sys, time, urllib.error, urllib.request
port, model = int(sys.argv[1]), sys.argv[2]
base = f"http://127.0.0.1:{port}"

def request(path, payload=None, timeout=8):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        base + path, data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode())

deadline = time.monotonic() + 240
last_error = None
while time.monotonic() < deadline:
    try:
        version = request("/api/version")
        if not version.get("version"):
            raise RuntimeError("compatibility endpoint returned no version")
        break
    except Exception as exc:
        last_error = exc
        time.sleep(1)
else:
    raise SystemExit(f"SIFO endpoint did not become ready: {last_error}")

tags = request("/api/tags")
if not any(item.get("name") in {model, model + ":latest"} for item in tags.get("models", [])):
    raise SystemExit(f"model {model!r} is missing from /api/tags")

result = request("/api/chat", {
    "model": model,
    "stream": False,
    "messages": [{
        "role": "user",
        "content": "Reply with one short sentence: what is 2 plus 2?",
    }],
    "options": {"temperature": 0, "num_predict": 48},
}, timeout=300)
content = result.get("message", {}).get("content", "")
if not isinstance(content, str) or not content.strip():
    raise SystemExit(f"model returned an empty response: {json.dumps(result)[:1000]}")
print("API version:", version["version"])
print("Model:", model)
print("Generated response:", content.strip())
PY

grep -Eiq 'Vulkan device\(s\):' "$LOG" || {
  printf 'Vulkan preflight was not recorded. See %s\n' "$LOG" >&2; exit 1;
}
grep -Eiq 'offloaded [1-9][0-9]*/[0-9]+ layers to GPU' "$LOG" || {
  printf 'Generation succeeded but llama.cpp did not confirm any GPU-offloaded layers. See %s\n' "$LOG" >&2; exit 1;
}
printf '\nPASS: real model generation succeeded and Vulkan GPU layer offload was reported.\n'
printf 'Runtime log: %s\n' "$LOG"
