#!/usr/bin/env bash
set -Eeuo pipefail
REPO="realsifocopypaste333/sifo-ai-model"
SIFO_HOME="$HOME/.local/share/sifo"
BIN_DIR="$HOME/.local/bin"
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
C=$'\033[1;36m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; R=$'\033[1;31m'; N=$'\033[0m'
[[ -t 1 ]] || { C=""; G=""; Y=""; R=""; N=""; }
say(){ printf '\n%s▶ %s%s\n' "$C" "$1" "$N"; }
ok(){ printf '  %s✓%s %s\n' "$G" "$N" "$1"; }
die(){ printf '\n%s✗ %s%s\n' "$R" "$1" "$N" >&2; exit 1; }
[[ "$EUID" -ne 0 ]] || die "Run as normal user; do not use sudo."
[[ "$SIFO_HOME" != "/" && "$SIFO_HOME" != "$HOME" ]] || die "Unsafe SIFO_HOME."
[[ -f "$ROOT/pyproject.toml" && -d "$ROOT/src/sifo" ]] || die "Run from the SIFO repository checkout."
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)' || die "Python 3.11+ required."
for x in python3 curl wget; do command -v "$x" >/dev/null || die "$x missing. Install with: sudo apt install python3 python3-venv curl wget"; done
printf '\n%s╔══════════════════════════════════════════════════════════╗%s\n' "$C" "$N"
printf '%s║             S I F O   N A T I V E   I N S T A L L       ║%s\n' "$C" "$N"
printf '%s╚══════════════════════════════════════════════════════════╝%s\n' "$C" "$N"
printf '  Local install: %s\n  Model:         %s/models/olmo3-native.sqlite3\n' "$SIFO_HOME" "$SIFO_HOME"
printf '  %sNo systemd · No daemon · No autorun · Manual start only%s\n' "$Y" "$N"
mkdir -p "$SIFO_HOME"/{models,downloads,bin,logs,run} "$BIN_DIR"

say "1/5 · Create isolated Python environment"
python3 -m venv "$SIFO_HOME/venv"
"$SIFO_HOME/venv/bin/python" -m pip install --upgrade pip
"$SIFO_HOME/venv/bin/python" -m pip install "$ROOT[import,inference]"
ok "SIFO package installed in private virtualenv."

say "2/5 · Download latest SIFO SQLite release (resumable)"
DB="$SIFO_HOME/models/olmo3-native.sqlite3"
if [[ ! -s "$DB" ]]; then
  curl -fL --retry 5 --retry-delay 2 "https://api.github.com/repos/$REPO/releases/latest" -o "$SIFO_HOME/downloads/release.json"
  python3 - "$SIFO_HOME/downloads/release.json" "$SIFO_HOME/downloads" "$DB" <<'PY'
import hashlib,json,pathlib,shutil,subprocess,sys,os
meta,base,out=map(pathlib.Path,sys.argv[1:]); rel=json.loads(meta.read_text()); tag=rel["tag_name"]
assets=sorted((a for a in rel["assets"] if a["name"].startswith("olmo3-1b-stage4-instruct.sqlite3.part-")),key=lambda a:a["name"])
if not assets: raise SystemExit("No SIFO SQLite parts in latest release.")
for i,a in enumerate(assets):
 if a["name"].rsplit("-",1)[-1]!=f"{i:04d}": raise SystemExit("SQLite parts are not contiguous.")
folder=base/tag; folder.mkdir(parents=True,exist_ok=True)
print(f"Release {tag} · {len(assets)} parts · wget -c resume enabled",flush=True)
for i,a in enumerate(assets,1):
 p=folder/a["name"]; subprocess.run(["wget","-c","--tries=10","--timeout=30","--show-progress",a["browser_download_url"]],cwd=folder,check=True)
 if p.stat().st_size!=int(a["size"]): raise SystemExit(f"Wrong size: {a['name']}")
 expected=(a.get("digest") or "").removeprefix("sha256:")
 if not expected: raise SystemExit("Missing published SHA-256 digest.")
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(8*1024*1024),b""): h.update(b)
 if h.hexdigest()!=expected: raise SystemExit(f"SHA-256 mismatch: {a['name']}")
 print(f"  verified {i}/{len(assets)} · {a['name']}",flush=True)
tmp=out.with_suffix(".assembling")
with tmp.open("wb") as dst:
 for a in assets:
  with (folder/a["name"]).open("rb") as src: shutil.copyfileobj(src,dst,8*1024*1024)
 dst.flush(); os.fsync(dst.fileno())
tmp.replace(out)
print(f"SQLite ready: {out}",flush=True)
PY
else
  ok "Existing model found; it will not be overwritten."
fi

say "3/5 · Verify native SQLite model"
VERIFY="$("$SIFO_HOME/venv/bin/sifo" model-verify-olmo3 --db "$DB")" || { printf '%s\n' "$VERIFY"; die "Model verification failed."; }
printf '%s\n' "$VERIFY"
python3 -c 'import json,sys; raise SystemExit(0 if json.load(sys.stdin).get("ok") is True else 1)' <<<"$VERIFY" || die "Expected integrity result ok=true."
ok "SQLite model integrity passed."

say "4/5 · Install native terminal controls"
for name in start stop status logs; do install -m 0755 "$SCRIPT_DIR/$name.sh" "$SIFO_HOME/bin/$name.sh"; done
make_shortcut(){ printf '#!/usr/bin/env bash\nexec "%s" "$@"\n' "$2" > "$BIN_DIR/$1"; chmod 0755 "$BIN_DIR/$1"; }
make_shortcut sifo-start "$SIFO_HOME/bin/start.sh"
make_shortcut sifo-stop "$SIFO_HOME/bin/stop.sh"
make_shortcut sifo-status "$SIFO_HOME/bin/status.sh"
make_shortcut sifo-logs "$SIFO_HOME/bin/logs.sh"
make_shortcut sifo "$SIFO_HOME/venv/bin/sifo"
ok "sifo · sifo-start · sifo-stop · sifo-status · sifo-logs"

say "5/5 · Installation complete"
printf '  %sSTART%s   sifo-start\n  %sWEB%s     http://127.0.0.1:11435/\n  %sSTOP%s    sifo-stop\n  STATUS   sifo-status\n  LOGS     sifo-logs\n' "$G" "$N" "$C" "$N" "$Y" "$N"
printf '\n%sNo systemd unit, background autorun, login hook, or boot startup was created.%s\n' "$Y" "$N"
[[ ":$PATH:" == *":$BIN_DIR:"* ]] || printf 'Add shortcut directory to PATH: export PATH="$HOME/.local/bin:$PATH"\n'
