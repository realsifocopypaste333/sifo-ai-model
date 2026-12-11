#!/usr/bin/env bash
# SIFO online installer: fetches individual release assets; no tar/zip extraction.
set -Eeuo pipefail

OWNER="realsifocopypaste333"
REPO="sifo-ai-model"
BRANCH="${SIFO_REF:-olmo3-1b-stage4-sft}"
SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
API="https://api.github.com/repos/$OWNER/$REPO"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/sifo-online.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

if [[ "${EUID}" -eq 0 ]]; then
  echo "Jalankan sebagai user biasa, jangan gunakan sudo untuk seluruh installer." >&2
  exit 1
fi
command -v curl >/dev/null || { echo "curl diperlukan." >&2; exit 1; }
command -v git >/dev/null || { echo "git diperlukan." >&2; exit 1; }
command -v sudo >/dev/null || { echo "sudo diperlukan untuk dependency sistem." >&2; exit 1; }
command -v jq >/dev/null || {
  echo "jq belum tersedia; pasang jq lalu ulangi installer." >&2
  exit 1
}

ARCH="$(uname -m)"
case "$ARCH" in x86_64|amd64) ;; *) echo "Build Vulkan tersedia saat ini hanya untuk Linux x86_64." >&2; exit 1 ;; esac
if ! getconf GNU_LIBC_VERSION >/dev/null 2>&1; then
  echo "Runtime ini memerlukan Linux glibc; Alpine/musl belum didukung." >&2
  exit 1
fi

install_os_deps() {
  if command -v apt-get >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y curl git jq ca-certificates python3 python3-venv python3-pip \
      libvulkan1 libstdc++6 libgomp1 fuse3 libfuse2t64
  elif command -v dnf >/dev/null; then
    sudo dnf install -y curl git jq ca-certificates python3 python3-pip \
      vulkan-loader libstdc++ libgomp fuse3 fuse-libs
  elif command -v pacman >/dev/null; then
    sudo pacman -Sy --needed --noconfirm curl git jq ca-certificates python python-pip \
      vulkan-icd-loader gcc-libs fuse3
  elif command -v zypper >/dev/null; then
    sudo zypper --non-interactive install curl git jq ca-certificates python3 python3-pip \
      libvulkan1 libstdc++6 libgomp1 fuse3
  else
    echo "Distro package manager belum didukung otomatis. Butuh curl, git, jq, Python >=3.11, Vulkan loader, FUSE." >&2
    exit 1
  fi
}
install_os_deps

PYTHON="${SIFO_PYTHON:-python3}"
command -v "$PYTHON" >/dev/null || { echo "Python 3 tidak ditemukan." >&2; exit 1; }
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ diperlukan"'

echo "[1/6] Mencari release SIFO untuk branch $BRANCH"
RELEASE_JSON="$WORK/releases.json"
curl --fail --location --retry 3 --silent --show-error \
  -H 'Accept: application/vnd.github+json' "$API/releases?per_page=100" -o "$RELEASE_JSON"
TAG="$(jq -r --arg prefix "sifo-olmo3-linux-x86_64-" \
  '[.[] | select(.draft == false and (.tag_name | startswith($prefix)))] | sort_by(.published_at // .created_at) | last | .tag_name // empty' "$RELEASE_JSON")"
if [[ -z "$TAG" ]]; then
  echo "Belum ada release binary. Jalankan workflow Build ready-to-install terlebih dahulu." >&2
  exit 1
fi
RELEASE="$(jq -c --arg tag "$TAG" '.[] | select(.tag_name == $tag)' "$RELEASE_JSON")"
ASSETS="$WORK/assets.json"
printf '%s\n' "$RELEASE" | jq '.assets' > "$ASSETS"
DOWNLOAD_URL="$(jq -r '.assets[] | select(.name == "SHA256SUMS.online") | .browser_download_url' "$ASSETS")"
[[ -n "$DOWNLOAD_URL" && "$DOWNLOAD_URL" != null ]] || { echo "Checksum release tidak ditemukan." >&2; exit 1; }
curl --fail --location --retry 3 --silent --show-error "$DOWNLOAD_URL" -o "$WORK/SHA256SUMS.online"

download_asset() {
  local name="$1" url
  url="$(jq -r --arg n "$name" '.assets[] | select(.name == $n) | .browser_download_url' "$ASSETS")"
  [[ -n "$url" && "$url" != null ]] || { echo "Asset release hilang: $name" >&2; exit 1; }
  curl --fail --location --retry 4 --retry-delay 2 --silent --show-error "$url" -o "$WORK/$name"
}

echo "[2/6] Download runtime Vulkan individual (tanpa arsip)"
download_asset llama-server
download_asset llama-quantize
mkdir -p "$WORK/lib"
while IFS= read -r name; do
  [[ -n "$name" ]] || continue
  download_asset "$name"
  install -m 0644 "$WORK/$name" "$WORK/lib/$name"
done < <(jq -r '.assets[].name | select(startswith("lib") and contains(".so"))' "$ASSETS")

echo "[3/6] Download potongan database SQLite mentah"
mapfile -t PARTS < <(jq -r '.assets[].name | select(startswith("olmo3-1b-stage4-instruct.sqlite3.part-"))' "$ASSETS" | sort)
(("${#PARTS[@]}" > 0)) || { echo "Asset database SQLite belum dipublikasikan." >&2; exit 1; }
: > "$WORK/olmo3-1b-stage4-instruct.sqlite3"
for part in "${PARTS[@]}"; do
  download_asset "$part"
  cat "$WORK/$part" >> "$WORK/olmo3-1b-stage4-instruct.sqlite3"
done

echo "[4/6] Verifikasi checksum seluruh payload"
(
  cd "$WORK"
  grep -v '  SHA256SUMS.online$' SHA256SUMS.online | sha256sum --check --strict
)

echo "[5/6] Pasang SIFO dari source Git langsung"
mkdir -p "$SIFO_HOME"/{bin,lib,models,mnt,logs}
VENV="$SIFO_HOME/venv"
"$PYTHON" -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install "git+https://github.com/$OWNER/$REPO.git@$BRANCH"
install -m 0755 "$WORK/llama-server" "$SIFO_HOME/bin/llama-server"
install -m 0755 "$WORK/llama-quantize" "$SIFO_HOME/bin/llama-quantize"
cp -a "$WORK/lib/." "$SIFO_HOME/lib/"
install -m 0644 "$WORK/olmo3-1b-stage4-instruct.sqlite3" \
  "$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3"

cat > "$SIFO_HOME/start-sifo-ollama.sh" <<'START'
#!/usr/bin/env bash
set -Eeuo pipefail
H="${SIFO_HOME:-$HOME/.local/share/sifo}"
export SIFO_HOME="$H"
export LD_LIBRARY_PATH="$H/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$H/venv/bin/sifo" model-serve-gguf \
  --db "$H/models/olmo3-1b-stage4-instruct.sqlite3" \
  --llama-server "$H/bin/llama-server" --mountpoint "$H/mnt/olmo3" \
  --host 127.0.0.1 --port 11435 --ctx-size "${SIFO_CONTEXT_SIZE:-2048}" \
  --gpu-layers "${SIFO_GPU_LAYERS:-auto}" --threads "${SIFO_THREADS:-2}" \
  --batch-size "${SIFO_BATCH_SIZE:-128}" --ubatch-size "${SIFO_UBATCH_SIZE:-32}" \
  --cache-type "${SIFO_CACHE_TYPE:-q8_0}" --ollama-compat --model-name sifo-olmo3
START
chmod 0755 "$SIFO_HOME/start-sifo-ollama.sh"
cat > "$SIFO_HOME/stop-sifo-ollama.sh" <<'STOP'
#!/usr/bin/env bash
systemctl --user stop sifo-ollama.service 2>/dev/null || true
H="${SIFO_HOME:-$HOME/.local/share/sifo}"
if command -v fusermount3 >/dev/null; then fusermount3 -u "$H/mnt/olmo3" 2>/dev/null || true; fi
STOP
chmod 0755 "$SIFO_HOME/stop-sifo-ollama.sh"

echo "[6/6] Validasi database/runtime dan service user"
"$VENV/bin/sifo" model-verify-gguf --db "$SIFO_HOME/models/olmo3-1b-stage4-instruct.sqlite3"
LD_LIBRARY_PATH="$SIFO_HOME/lib" ldd "$SIFO_HOME/bin/llama-server" | tee "$SIFO_HOME/logs/ldd.txt"
! grep -q 'not found' "$SIFO_HOME/logs/ldd.txt"
LD_LIBRARY_PATH="$SIFO_HOME/lib" "$SIFO_HOME/bin/llama-server" --help >/dev/null

mkdir -p "$HOME/.local/bin" "$HOME/.config/systemd/user"
install -m 0755 "$SIFO_HOME/start-sifo-ollama.sh" "$HOME/.local/bin/sifo-ollama"
install -m 0755 "$SIFO_HOME/stop-sifo-ollama.sh" "$HOME/.local/bin/sifo-ollama-stop"
install -m 0755 "$SIFO_HOME/source/packaging/uninstall.sh" "$SIFO_HOME/uninstall.sh" 2>/dev/null || true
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
systemctl --user daemon-reload
systemctl --user enable --now sifo-ollama.service

echo "SIFO online installation selesai."
echo "Release: $TAG"
echo "Endpoint: http://127.0.0.1:11435"
echo "CLI: OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3"
echo "Uninstall: $SIFO_HOME/uninstall.sh (atau --purge)"
echo "Ollama sistem yang sudah ada tidak disentuh."
