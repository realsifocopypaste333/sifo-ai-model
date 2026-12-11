#!/usr/bin/env bash
# SIFO online installer. Downloads plain release assets; never extracts archives.
set -Eeuo pipefail

OWNER="realsifocopypaste333"
REPO="sifo-ai-model"
BRANCH="${SIFO_REF:-olmo3-1b-stage4-sft}"
SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
API="https://api.github.com/repos/$OWNER/$REPO"
RAW="https://raw.githubusercontent.com/$OWNER/$REPO/$BRANCH"
WORK="${SIFO_DOWNLOAD_DIR:-$HOME/.cache/sifo-online}"
mkdir -p "$WORK"
chmod 700 "$WORK"

if [[ "${EUID}" -eq 0 ]]; then
  echo "Jalankan sebagai user biasa; installer akan meminta sudo hanya untuk paket OS." >&2
  exit 1
fi
command -v sudo >/dev/null || { echo "sudo diperlukan untuk dependency OS." >&2; exit 1; }
ARCH="$(uname -m)"
case "$ARCH" in x86_64|amd64) ;; *) echo "Build resmi saat ini hanya Linux x86_64." >&2; exit 1 ;; esac
if ! getconf GNU_LIBC_VERSION >/dev/null 2>&1; then
  echo "Build ini membutuhkan glibc. Alpine/musl dan Linux non-x86_64 belum didukung." >&2
  exit 1
fi

install_os_deps() {
  if command -v apt-get >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y wget jq git ca-certificates python3 python3-venv python3-pip \
      sqlite3 libvulkan1 libstdc++6 libgomp1 fuse3
    if apt-cache show libfuse2t64 >/dev/null 2>&1; then sudo apt-get install -y libfuse2t64
    elif apt-cache show libfuse2 >/dev/null 2>&1; then sudo apt-get install -y libfuse2
    fi
  elif command -v dnf >/dev/null; then
    sudo dnf install -y wget jq git ca-certificates python3 python3-pip \
      vulkan-loader libstdc++ libgomp fuse3 fuse-libs sqlite
  elif command -v pacman >/dev/null; then
    sudo pacman -Sy --needed --noconfirm wget jq git ca-certificates python python-pip \
      vulkan-icd-loader gcc-libs fuse3 fuse2 sqlite
  elif command -v zypper >/dev/null; then
    sudo zypper --non-interactive install wget jq git ca-certificates python3 python3-pip \
      libvulkan1 libstdc++6 libgomp1 fuse3 fuse2 sqlite3
  else
    echo "Package manager tidak dikenal. Pasang manual: wget jq git Python>=3.11 SQLite Vulkan loader FUSE2+FUSE3." >&2
    exit 1
  fi
}
install_os_deps

# The dependency bootstrap above installs wget and jq on supported distros.
# Check them only after bootstrap so a clean Debian install can self-prepare.
command -v wget >/dev/null || { echo "wget tidak tersedia setelah pemasangan dependency OS." >&2; exit 1; }
command -v jq >/dev/null || { echo "jq tidak tersedia setelah pemasangan dependency OS." >&2; exit 1; }

PYTHON="${SIFO_PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "SIFO memerlukan Python 3.11+"'
command -v sqlite3 >/dev/null || { echo "sqlite3 CLI tidak tersedia setelah dependency install." >&2; exit 1; }

download() {
  local url="$1" dest="$2" url_name
  mkdir -p "$(dirname "$dest")"
  # Resume large Release assets without -O (which can defeat wget continuation).
  url_name="${url##*/}"
  if [[ "$url_name" == "$(basename "$dest")" ]]; then
    (cd "$(dirname "$dest")" && wget --continue --tries=0 --retry-connrefused --timeout=30 --waitretry=5 \
      --read-timeout=60 --progress=bar:force:noscroll --https-only "$url")
  else
    # Small API metadata has a query string, so refresh it atomically.
    wget --tries=5 --timeout=30 --https-only --output-document="$dest.tmp" "$url"
    mv -f "$dest.tmp" "$dest"
  fi
}

echo "[1/7] Ambil metadata release resmi"
RELEASES="$WORK/releases.json"
rm -f "$RELEASES"
download "$API/releases?per_page=100" "$RELEASES"
TAG="$(jq -r '[.[] | select(.draft == false and (.tag_name | startswith("sifo-olmo3-linux-x86_64-")))] | sort_by(.published_at // .created_at) | last | .tag_name // empty' "$RELEASES")"
[[ -n "$TAG" ]] || { echo "Belum ada release berisi raw runtime dan SQLite. Build workflow harus sukses dahulu." >&2; exit 1; }
REL="$(jq -c --arg tag "$TAG" '.[] | select(.tag_name == $tag)' "$RELEASES")"
ASSETS="$WORK/assets-$TAG.json"
printf '%s\n' "$REL" | jq '.assets' > "$ASSETS"
BASE="https://github.com/$OWNER/$REPO/releases/download/$TAG"
MANIFEST="$WORK/SHA256SUMS.online"
rm -f "$MANIFEST"
download "$BASE/SHA256SUMS.online" "$MANIFEST"

echo "[2/7] Unduh binary Vulkan, library dan potongan database mentah"
FILES="$WORK/files-$TAG"
mkdir -p "$FILES"
while read -r expected name; do
  [[ -n "${name:-}" ]] || continue
  case "$name" in
    llama-server|llama-quantize|lib*.so*)
      if [[ -f "$FILES/$name" ]] && echo "$expected  $name" | (cd "$FILES" && sha256sum --check --status); then
        echo "OK (sudah ada): $name"
      else
        download "$BASE/$name" "$FILES/$name"
      fi
      ;;
    olmo3-1b-stage4-instruct.sqlite3.part-*)
      if [[ -f "$FILES/$name" ]] && echo "$expected  $name" | (cd "$FILES" && sha256sum --check --status); then
        echo "OK (sudah ada): $name"
      else
        download "$BASE/$name" "$FILES/$name"
      fi
      ;;
  esac
done < "$MANIFEST"

echo "[3/7] Verifikasi checksum setiap file"
(cd "$FILES" && sha256sum --check --strict --ignore-missing "$MANIFEST")

echo "[4/7] Siapkan Python runtime dari wheel siap pakai (tanpa build/compile)"
PY_MINOR="$("$PYTHON" -c 'import sys; print(f"{sys.version_info.major}{sys.version_info.minor}")')"
case "$PY_MINOR" in 311|312|313|314) ;; *) echo "Python $PY_MINOR belum ada wheel prebuilt; gunakan Python 3.11-3.14." >&2; exit 1 ;; esac

echo "[5/7] Install runtime Python dan raw model"
mkdir -p "$SIFO_HOME"/{bin,lib,models,mnt,logs}
VENV="$SIFO_HOME/venv"
if [[ ! -x "$VENV/bin/python" ]]; then "$PYTHON" -m venv "$VENV"; fi
WHEEL_DIR="$WORK/wheels-$TAG"
mkdir -p "$WHEEL_DIR"
while IFS= read -r name; do
  [[ -n "$name" ]] || continue
  download "$BASE/$name" "$WHEEL_DIR/$name"
done < <(jq -r --arg py "cp$PY_MINOR" '.[] | .name | select(contains("-" + $py + "-") or contains("-abi3-") or endswith("-py3-none-any.whl"))' "$ASSETS")
SIFO_WHEEL="$(jq -r '.[] | .name | select(startswith("sifo_ai_model-") and endswith(".whl"))' "$ASSETS" | head -n1)"
[[ -n "$SIFO_WHEEL" ]] || { echo "Prebuilt SIFO Python wheel tidak ditemukan." >&2; exit 1; }
download "$BASE/$SIFO_WHEEL" "$WHEEL_DIR/$SIFO_WHEEL"
(cd "$WHEEL_DIR" && sha256sum --check --strict --ignore-missing "$MANIFEST")
"$VENV/bin/python" -m pip install --no-index --find-links "$WHEEL_DIR" "$WHEEL_DIR/$SIFO_WHEEL"
install -m 0755 "$FILES/llama-server" "$SIFO_HOME/bin/llama-server"
install -m 0755 "$FILES/llama-quantize" "$SIFO_HOME/bin/llama-quantize"
find "$FILES" -maxdepth 1 -type f -name 'lib*.so*' -exec cp -a -t "$SIFO_HOME/lib" {} +
DB_TMP="$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3.partial"
: > "$DB_TMP"
while IFS= read -r part; do cat "$FILES/$part" >> "$DB_TMP"; done < <(find "$FILES" -maxdepth 1 -type f -name 'olmo3-1b-stage4-instruct.sqlite3.part-*' -printf '%f\n' | sort)
sqlite3 "$DB_TMP" 'PRAGMA integrity_check;' | grep -qx ok
mv -f "$DB_TMP" "$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3"
download "$RAW/packaging/uninstall.sh" "$SIFO_HOME/uninstall.sh"
chmod 0755 "$SIFO_HOME/uninstall.sh"

echo "[6/7] Verifikasi model, shared libraries e binario"
"$VENV/bin/sifo" model-verify-gguf --db "$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3"
LD_LIBRARY_PATH="$SIFO_HOME/lib" ldd "$SIFO_HOME/bin/llama-server" | tee "$SIFO_HOME/logs/ldd.txt"
if grep -q 'not found' "$SIFO_HOME/logs/ldd.txt"; then
  echo "Library runtime belum lengkap untuk distro ini; instalasi dihentikan." >&2
  exit 1
fi
LD_LIBRARY_PATH="$SIFO_HOME/lib" "$SIFO_HOME/bin/llama-server" --help >/dev/null

cat > "$SIFO_HOME/start-sifo-ollama.sh" <<'START'
#!/usr/bin/env bash
set -Eeuo pipefail
H="${SIFO_HOME:-$HOME/.local/share/sifo}"
export SIFO_HOME="$H"
export LD_LIBRARY_PATH="$H/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$H/venv/bin/sifo" model-serve-gguf --db "$H/models/olmo3-1b-stage4-instruct.sqlite3" \
  --llama-server "$H/bin/llama-server" --mountpoint "$H/mnt/olmo3" \
  --host 127.0.0.1 --port 11435 --ctx-size "${SIFO_CONTEXT_SIZE:-2048}" \
  --gpu-layers "${SIFO_GPU_LAYERS:-auto}" --threads "${SIFO_THREADS:-2}" \
  --batch-size "${SIFO_BATCH_SIZE:-128}" --ubatch-size "${SIFO_UBATCH_SIZE:-32}" \
  --cache-type "${SIFO_CACHE_TYPE:-q8_0}" --ollama-compat --model-name sifo-olmo3
START
chmod 0755 "$SIFO_HOME/start-sifo-ollama.sh"
cat > "$SIFO_HOME/sifo-chat.sh" <<'CHAT'
#!/usr/bin/env bash
set -Eeuo pipefail
if ! command -v ollama >/dev/null 2>&1; then
  echo "Perintah ollama belum terpasang. SIFO endpoint tetap tersedia di http://127.0.0.1:11435" >&2
  exit 1
fi
systemctl --user start sifo-ollama.service
export OLLAMA_HOST="http://127.0.0.1:11435"
exec ollama run sifo-olmo3
CHAT
chmod 0755 "$SIFO_HOME/sifo-chat.sh"
cat > "$SIFO_HOME/stop-sifo-ollama.sh" <<'STOP'
#!/usr/bin/env bash
set -u
systemctl --user stop sifo-ollama.service 2>/dev/null || true
H="${SIFO_HOME:-$HOME/.local/share/sifo}"
if command -v fusermount3 >/dev/null; then fusermount3 -u "$H/mnt/olmo3" 2>/dev/null || true
elif command -v fusermount >/dev/null; then fusermount -u "$H/mnt/olmo3" 2>/dev/null || true; fi
STOP
chmod 0755 "$SIFO_HOME/stop-sifo-ollama.sh"
mkdir -p "$HOME/.local/bin" "$HOME/.config/systemd/user"
ln -sfn "$SIFO_HOME/start-sifo-ollama.sh" "$HOME/.local/bin/sifo-ollama"
ln -sfn "$SIFO_HOME/sifo-chat.sh" "$HOME/.local/bin/sifo-chat"
ln -sfn "$SIFO_HOME/stop-sifo-ollama.sh" "$HOME/.local/bin/sifo-ollama-stop"
ln -sfn "$SIFO_HOME/uninstall.sh" "$HOME/.local/bin/sifo-uninstall"
cat > "$HOME/.config/systemd/user/sifo-ollama.service" <<SERVICE
[Unit]
Description=SIFO OLMo 3 SQLite Vulkan endpoint
After=default.target
[Service]
Type=simple
Environment=SIFO_HOME=$SIFO_HOME
Environment=LD_LIBRARY_PATH=$SIFO_HOME/lib
ExecStart=$SIFO_HOME/start-sifo-ollama.sh
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
SERVICE

echo "[7/7] Aktifkan endpoint SIFO"
systemctl --user daemon-reload
systemctl --user enable --now sifo-ollama.service
echo "SIFO terpasang. Release: $TAG"
echo "API: http://127.0.0.1:11435"
echo "OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3"
echo "Ollama sistem tidak diubah."
