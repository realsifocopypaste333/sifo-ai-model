#!/usr/bin/env bash
set -Eeuo pipefail
REPO="realsifocopypaste333/sifo-ai-model"
SIFO_HOME="$HOME/.local/share/sifo"
BIN_DIR="$HOME/.local/bin"
DB="$SIFO_HOME/models/olmo3-native.sqlite3"
SIFO_BACKEND="${SIFO_BACKEND:-vulkan}"
case "$SIFO_BACKEND" in
  vulkan) ;;
  *) printf "SIFO requires Vulkan inference; unsupported SIFO_BACKEND: %s (only vulkan is allowed).\n" "$SIFO_BACKEND" >&2; exit 2 ;;
esac
export SIFO_BACKEND
export SIFO_REQUIRE_VULKAN=1
export WGPU_BACKEND_TYPE=Vulkan
RELEASE_JSON="$SIFO_HOME/downloads/release.json"
DOWNLOAD_ROOT="$SIFO_HOME/downloads"
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
C=$'\033[1;96m'; G=$'\033[1;92m'; Y=$'\033[1;93m'; R=$'\033[1;91m'
M=$'\033[1;95m'; B=$'\033[1;94m'; W=$'\033[1;97m'; D=$'\033[2m'; N=$'\033[0m'
if [[ ! -t 1 || -n "${NO_COLOR:-}" ]]; then
  C=""; G=""; Y=""; R=""; M=""; B=""; W=""; D=""; N=""
fi
say(){ printf '\n%s◆ %s%s\n' "$M" "$1" "$N"; }
ok(){ printf '  %s✓%s %s\n' "$G" "$N" "$1"; }
die(){ printf '\n%s✕ %s%s\n' "$R" "$1" "$N" >&2; exit 1; }
banner(){
  printf '\n%s╭──────────────────────────────────────────────────────────────────────────╮%s\n' "$C" "$N"
  printf '%s│%s  ✦  %sSIFO NATIVE INSTALLER%s                                               %s│%s\n' "$C" "$N" "$M" "$N" "$C" "$N"
  printf '%s│%s     %sLOCAL-FIRST AI  ·  SQLITE MODEL  ·  WEB CHAT%s                       %s│%s\n' "$C" "$N" "$D" "$N" "$C" "$N"
  printf '%s╰──────────────────────────────────────────────────────────────────────────╯%s\n' "$C" "$N"
  printf '  %s╭──────────────────────────────────╮%s  %s╭──────────────────────────────────╮%s\n' "$B" "$N" "$M" "$N"
  printf '  %s│%s %-32.32s %s│%s  %s│%s %-32.32s %s│%s\n' "$B" "$N" "INSTALL TARGET" "$B" "$N" "$M" "$N" "MODEL DATABASE" "$M" "$N"
  printf '  %s│%s %-32.32s %s│%s  %s│%s %-32.32s %s│%s\n' "$B" "$N" "$SIFO_HOME" "$B" "$N" "$M" "$N" "$DB" "$M" "$N"
  printf '  %s╰──────────────────────────────────╯%s  %s╰──────────────────────────────────╯%s\n' "$B" "$N" "$M" "$N"
  printf '  %sMODE%s  Private Python environment     %sLAUNCH%s  Start service + open browser\n' "$D" "$N" "$D" "$N"
}
open_default_browser(){
  local url="$1"
  [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] || return 1
  if command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$url" >/dev/null 2>&1 </dev/null &
  elif command -v gio >/dev/null 2>&1; then
    nohup gio open "$url" >/dev/null 2>&1 </dev/null &
  elif command -v python3 >/dev/null 2>&1; then
    nohup python3 -c 'import sys,webbrowser; webbrowser.open(sys.argv[1])' "$url" >/dev/null 2>&1 </dev/null &
  else
    return 1
  fi
  return 0
}
[[ "$EUID" -ne 0 ]] || die "Run as normal user; do not use sudo."
[[ "$SIFO_HOME" != "/" && "$SIFO_HOME" != "$HOME" ]] || die "Unsafe SIFO_HOME."
[[ -f "$ROOT/pyproject.toml" && -d "$ROOT/src/sifo" ]] || die "Run from the SIFO repository checkout."
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)' || die "Python 3.11+ required."
for x in python3 curl wget; do command -v "$x" >/dev/null || die "$x missing. Install with: sudo apt install python3 python3-venv curl wget"; done
banner
mkdir -p "$SIFO_HOME"/{models,downloads,bin,logs,run,tmp} "$BIN_DIR"

say "1/7 · Inspect target disk and model release"
if [[ ! -s "$DB" ]]; then
  curl -fL --retry 5 --retry-delay 2 "https://api.github.com/repos/$REPO/releases/latest" -o "$RELEASE_JSON"
  python3 - "$RELEASE_JSON" "$DOWNLOAD_ROOT" "$SIFO_HOME" <<'PY'
import json, math, pathlib, shutil, sys
meta_path, download_root, install_root = map(pathlib.Path, sys.argv[1:])
release = json.loads(meta_path.read_text())
assets = sorted(
    (a for a in release.get("assets", [])
     if a.get("name", "").startswith("olmo3-1b-stage4-instruct.sqlite3.part-")),
    key=lambda a: a["name"],
)
if not assets:
    raise SystemExit(f"No SIFO SQLite model parts in release {release.get('tag_name')!r}.")
total = 0
remaining = 0
folder = pathlib.Path(download_root) / release["tag_name"]
for index, asset in enumerate(assets):
    expected_name = f"olmo3-1b-stage4-instruct.sqlite3.part-{index:04d}"
    if asset["name"] != expected_name:
        raise SystemExit(f"Invalid/non-contiguous release parts: expected {expected_name}, got {asset['name']}.")
    size = int(asset["size"])
    if size <= 0:
        raise SystemExit(f"Invalid empty release asset: {asset['name']}")
    total += size
    local = folder / asset["name"]
    present = local.stat().st_size if local.exists() else 0
    if present > size:
        raise SystemExit(f"Local part is larger than release asset: {asset['name']}; remove that corrupt part and retry.")
    remaining += size - present
# During installation, all release parts remain on disk while the assembled
# SQLite database is written to a temporary file and atomically renamed.
# Reserve 2 GiB for the Python environment, pip temporary files and runtime
# headroom, plus 10% of transfer+assembly bytes (minimum 512 MiB).
reserve = 2 * 1024**3
safety = max(512 * 1024**2, math.ceil((remaining + total) * 0.10))
required = remaining + total + reserve + safety
usage = shutil.disk_usage(install_root)
gib = 1024**3
print(f"Release: {release.get('tag_name')}")
print(f"SQLite parts: {len(assets)}")
print(f"SQLite database size (sum of parts): {total/gib:.2f} GiB ({total:,} bytes)")
print(f"Already downloaded: {(total-remaining)/gib:.2f} GiB")
print(f"Remaining download: {remaining/gib:.2f} GiB")
print(f"Assembly temporary space: {total/gib:.2f} GiB")
print(f"Python/temp reserve: {reserve/gib:.2f} GiB")
print(f"Safety margin: {safety/gib:.2f} GiB")
print(f"Required free space now: {required/gib:.2f} GiB")
print(f"Free space on install filesystem ({install_root}): {usage.free/gib:.2f} GiB")
if usage.free < required:
    shortage = (required-usage.free)/gib
    raise SystemExit(
        f"INSUFFICIENT DISK SPACE: free {usage.free/gib:.2f} GiB, "
        f"need at least {required/gib:.2f} GiB; free another {shortage:.2f} GiB "
        "or choose a filesystem with more space. Nothing has been downloaded or installed yet."
    )
print("Disk preflight: PASS")
PY
else
  ok "Existing SQLite model found; it will not be overwritten or downloaded again."
  python3 - "$SIFO_HOME" <<'PY'
import pathlib, shutil, sys
p=pathlib.Path(sys.argv[1]); free=shutil.disk_usage(p).free; reserve=2*1024**3
print(f"Free space on install filesystem ({p}): {free/1024**3:.2f} GiB")
if free < reserve:
    raise SystemExit(f"INSUFFICIENT DISK SPACE: keep at least {reserve/1024**3:.2f} GiB free for the isolated Python environment and temporary installation files.")
print("Disk preflight: PASS (existing model)")
PY
fi

say "2/7 · Create isolated Python environment"
export TMPDIR="$SIFO_HOME/tmp"
python3 -m venv "$SIFO_HOME/venv" || die "Could not create the private Python environment. Install python3-venv and retry."
"$SIFO_HOME/venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir --prefer-binary --upgrade pip
"$SIFO_HOME/venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir --prefer-binary "$ROOT[import,inference,vulkan,websearch,attachments]"
# Reinstall the local project even when its version is unchanged, so rerunning
# this installer after a git pull actually refreshes the installed SIFO code.
"$SIFO_HOME/venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir --no-deps --force-reinstall "$ROOT"
# Fail early if any direct-search runtime component is missing. In particular,
# yt-dlp's Deno extra supplies the JS runtime needed for current YouTube search.
"$SIFO_HOME/venv/bin/python" - <<'PY'
from importlib.metadata import PackageNotFoundError, version
from ddgs import DDGS
from sifo.runtime.ollama_native_bridge import DIRECT_SEARCH_PROVIDER_TIMEOUT_SECONDS
from sifo.runtime.webchat import WEB_CHAT_HTML
import py7zr
import requests
import yt_dlp

required = ("ddgs", "yt-dlp", "yt-dlp-ejs", "deno", "py7zr", "requests")
missing = []
for package in required:
    try:
        installed = version(package)
    except PackageNotFoundError:
        missing.append(package)
    else:
        print(f"  search dependency: {package} {installed}")
if missing:
    raise SystemExit("Missing direct-search dependencies: " + ", ".join(missing)
                     + ". Re-run install.sh to repair the isolated environment.")
# Import the provider and archive modules as an additional runtime smoke check.
assert callable(DDGS)
assert hasattr(yt_dlp, "YoutubeDL")
assert hasattr(py7zr, "SevenZipFile")
assert callable(requests.get)
assert DIRECT_SEARCH_PROVIDER_TIMEOUT_SECONDS > 0
assert 'phase:"searching"' in WEB_CHAT_HTML
assert 'Search timed out after ' in WEB_CHAT_HTML
print("  direct web/media search dependency check: PASS")
print("  direct search timeout/status runtime check: PASS")
PY
ok "SIFO package and all direct web/media search dependencies installed/refreshed in private virtualenv."

# wgpu installs the user-space compute binding, not the system Vulkan loader or
# GPU driver. Probe the actual adapter without modifying OS drivers or settings.
say "2b/7 · Probe Vulkan GPU and device limits"
VULKAN_AVAILABLE=0
if WGPU_BACKEND_TYPE=Vulkan "$SIFO_HOME/venv/bin/python" - <<'PY'
import json
import sys

try:
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    backend = VulkanComputeBackend()
    try:
        print("Vulkan adapter:", backend.adapter_info)
        print("Vulkan runtime memory/capability profile:")
        print(json.dumps(backend.capability_info, indent=2, sort_keys=True))
        print(
            "SIFO storage binding: 128 MiB default, capped by hardware limits "
            "and the measured free-VRAM working budget "
            "(override SIFO_VULKAN_MAX_BINDING_MIB to lower it)."
        )
        print(
            "SIFO weight policy: resident cache uses at most 75% of safe free "
            "VRAM; remaining capacity is reserved for GPU scratch/staging. "
            "Forced Vulkan streams bounded weight tiles when the full model "
            "does not fit."
        )
        print("Adapter policy: physical Vulkan first; Mesa Lavapipe/llvmpipe only when no compatible physical GPU exists.")
    finally:
        backend.close()
except Exception as exc:
    print("VULKAN PROBE FAILED:", exc, file=sys.stderr)
    raise SystemExit(3)
PY
then
  VULKAN_AVAILABLE=1
  ok "Required Vulkan compute initialized: physical GPU preferred, Mesa software Vulkan fallback."
  ok "CPU model inference is forbidden; host CPU is reserved for I/O, tokenization and control flow."
else
  VULKAN_AVAILABLE=0
  printf '  %sREQUIRED VULKAN PROBE FAILED. Installation cannot continue without Vulkan.%s\n' "$Y" "$N"
  printf '  Optional performance improvement: install Mesa software Vulkan: sudo apt install libvulkan1 mesa-vulkan-drivers vulkan-tools\n'
  printf '  For physical GPUs, install/repair the matching vendor Vulkan driver.\n'
  printf '  Check with: vulkaninfo --summary\n'
  die "Vulkan is mandatory for SIFO inference. No CPU inference fallback is permitted."
fi
say "3/7 · Download and assemble the SIFO SQLite release (resumable)"
if [[ ! -s "$DB" ]]; then
  python3 - "$RELEASE_JSON" "$DOWNLOAD_ROOT" "$DB" <<'PY'
import hashlib, json, pathlib, shutil, subprocess, sys, os, time
metadata, base, output = map(pathlib.Path, sys.argv[1:])
release = json.loads(metadata.read_text())
assets = sorted(
    (a for a in release.get("assets", [])
     if a.get("name", "").startswith("olmo3-1b-stage4-instruct.sqlite3.part-")),
    key=lambda a: a["name"],
)
if not assets:
    raise SystemExit("No SIFO SQLite model parts in latest release.")
for index, asset in enumerate(assets):
    expected_name = f"olmo3-1b-stage4-instruct.sqlite3.part-{index:04d}"
    if asset["name"] != expected_name:
        raise SystemExit(f"Non-contiguous parts: expected {expected_name}, got {asset['name']}.")
folder = base / release["tag_name"]
folder.mkdir(parents=True, exist_ok=True)
print(f"Release {release['tag_name']} · {len(assets)} parts · resumable download", flush=True)
for index, asset in enumerate(assets, 1):
    target = folder / asset["name"]
    expected_size = int(asset["size"])
    expected = (asset.get("digest") or "").removeprefix("sha256:")
    if not expected:
        raise SystemExit(f"Release asset has no published SHA-256 digest: {asset['name']}")

    verified = False
    last_error = "download did not produce a complete file"
    for attempt in range(1, 4):
        result = subprocess.run(
            ["wget", "-c", "--tries=10", "--timeout=30", "--show-progress",
             asset["browser_download_url"]],
            cwd=folder, check=False,
        )
        if target.is_file() and target.stat().st_size == expected_size:
            digest = hashlib.sha256()
            with target.open("rb") as stream:
                for block in iter(lambda: stream.read(8*1024*1024), b""):
                    digest.update(block)
            actual = digest.hexdigest()
            if actual == expected:
                verified = True
                break
            last_error = f"SHA-256 mismatch (expected {expected}, got {actual})"
            # A full-size corrupt part cannot be repaired by wget -c; remove it
            # before retrying so the next attempt downloads a clean copy.
            target.unlink(missing_ok=True)
        else:
            actual_size = target.stat().st_size if target.exists() else 0
            last_error = (
                f"incomplete size ({actual_size:,} of {expected_size:,} bytes; "
                f"wget exit {result.returncode})"
            )
            # Preserve shorter partial files so wget -c can resume them. A file
            # larger than the release object is not resumable and must be reset.
            if actual_size > expected_size:
                target.unlink(missing_ok=True)

        if attempt < 3:
            print(
                f"  retry {attempt + 1}/3 for {asset['name']}: {last_error}",
                flush=True,
            )
            time.sleep(attempt * 2)

    if not verified:
        target.unlink(missing_ok=True)
        raise SystemExit(
            f"Could not download a verified copy of {asset['name']} after 3 attempts: "
            f"{last_error}. The corrupt part was removed; rerun install.sh to retry."
        )
    print(f"  verified {index}/{len(assets)} · {asset['name']}", flush=True)
temporary = output.with_suffix(".assembling")
with temporary.open("wb") as destination:
    for asset in assets:
        with (folder / asset["name"]).open("rb") as source:
            shutil.copyfileobj(source, destination, 8*1024*1024)
    destination.flush()
    os.fsync(destination.fileno())
temporary.replace(output)
print(f"SQLite assembled: {output} ({output.stat().st_size:,} bytes)", flush=True)
PY
else
  ok "Existing model found; preserving it."
fi

say "4/7 · Verify native SQLite model"
VERIFY="$("$SIFO_HOME/venv/bin/sifo" model-verify-olmo3 --db "$DB")" || { printf '%s\n' "$VERIFY"; die "Model verification failed; downloaded parts are retained for diagnosis/retry."; }
printf '%s\n' "$VERIFY"
python3 -c 'import json,sys; raise SystemExit(0 if json.load(sys.stdin).get("ok") is True else 1)' <<<"$VERIFY" || die "Expected integrity result ok=true."
ok "SQLite model integrity passed."
if [[ -s "$RELEASE_JSON" ]]; then
  RELEASE_TAG="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tag_name"])' "$RELEASE_JSON")"
  rm -rf -- "$DOWNLOAD_ROOT/$RELEASE_TAG"
  ok "Verified release parts removed to reclaim disk space; final SQLite database retained."
fi
rm -rf -- "$SIFO_HOME/tmp"

say "5/7 · Install native terminal controls"
for name in start stop status logs; do install -m 0755 "$SCRIPT_DIR/$name.sh" "$SIFO_HOME/bin/$name.sh"; done
make_shortcut(){ printf '#!/usr/bin/env bash\nexec "%s" "$@"\n' "$2" > "$BIN_DIR/$1"; chmod 0755 "$BIN_DIR/$1"; }
make_shortcut sifo-start "$SIFO_HOME/bin/start.sh"
make_shortcut sifo-stop "$SIFO_HOME/bin/stop.sh"
make_shortcut sifo-status "$SIFO_HOME/bin/status.sh"
make_shortcut sifo-logs "$SIFO_HOME/bin/logs.sh"
make_shortcut sifo "$SIFO_HOME/venv/bin/sifo"
ok "sifo · sifo-start · sifo-stop · sifo-status · sifo-logs"

say "6/7 · Installation complete"
printf '  %sCOMMANDS%s  sifo-start · sifo-stop · sifo-status · sifo-logs\n' "$B" "$N"
[[ ":$PATH:" == *":$BIN_DIR:"* ]] || printf '  Add shortcut directory to PATH: export PATH="$HOME/.local/bin:$PATH"\n'

say "7/7 · Restart SIFO and open your default browser"
# The installer has replaced the Python package. Stop an existing server so
# the next process imports the refreshed Web Chat code instead of continuing
# to serve the previously loaded version.
"$SIFO_HOME/bin/stop.sh" || die "Could not safely stop the previous SIFO process; refusing to start a second server."
"$SIFO_HOME/bin/start.sh"
WEB_HOST="${SIFO_HOST:-127.0.0.1}"
WEB_PORT="${SIFO_PORT:-11435}"
case "$WEB_HOST" in
  0.0.0.0|'*') WEB_HOST="127.0.0.1" ;;
  ::) WEB_HOST="[::1]" ;;
esac
WEB_URL="http://$WEB_HOST:$WEB_PORT/"
if open_default_browser "$WEB_URL"; then
  ok "Default browser launch requested: $WEB_URL"
else
  printf '  %sDesktop browser unavailable in this session.%s Open this address manually:\n  %s\n' "$Y" "$N" "$WEB_URL"
fi
printf '\n%sSIFO is now running. Use sifo-stop to stop it; no login or boot autorun was created.%s\n' "$G" "$N"
