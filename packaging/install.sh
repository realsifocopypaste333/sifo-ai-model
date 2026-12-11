#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ "${EUID}" -eq 0 ]]; then
  echo "Jalankan sebagai user biasa, jangan pakai sudo." >&2
  exit 1
fi
case "$(uname -m)" in x86_64|amd64) ;; *) echo "Paket ini khusus Linux x86_64." >&2; exit 1 ;; esac

SIFO_HOME="${SIFO_HOME:-$HOME/.local/share/sifo}"
MODEL_NAME="olmo3-1b-stage4-instruct.sqlite3"
PYTHON="${SIFO_PYTHON:-python3}"
command -v "$PYTHON" >/dev/null || { echo "Python 3 tidak ditemukan." >&2; exit 1; }
command -v sudo >/dev/null || { echo "sudo diperlukan untuk dependency OS." >&2; exit 1; }
command -v apt-get >/dev/null || { echo "Paket ini menargetkan Debian Testing/Ubuntu." >&2; exit 1; }

echo "[1/6] Dependency Vulkan dan FUSE"
sudo apt-get update
PKGS=(python3-venv libvulkan1 libstdc++6 libgomp1 fuse3 libfuse2t64)
if apt-cache show libcurl4t64 >/dev/null 2>&1; then PKGS+=(libcurl4t64); else PKGS+=(libcurl4); fi
sudo apt-get install -y "${PKGS[@]}"

echo "[2/6] Validasi arsip dan checksum"
for f in bin/llama-server bin/llama-quantize models/$MODEL_NAME source/pyproject.toml wheels; do
  [[ -e "$ROOT/$f" ]] || { echo "File paket hilang: $f" >&2; exit 1; }
done
[[ -x "$ROOT/bin/llama-server" && -x "$ROOT/bin/llama-quantize" ]] || { echo "Binary tidak executable." >&2; exit 1; }
[[ -s "$ROOT/models/$MODEL_NAME" ]] || { echo "SQLite model kosong." >&2; exit 1; }
(cd "$ROOT" && sha256sum --check SHA256SUMS)

echo "[3/6] Salin runtime ke $SIFO_HOME"
mkdir -p "$SIFO_HOME"/{bin,lib,models,source,mnt,logs}
install -m 0755 "$ROOT/bin/llama-server" "$SIFO_HOME/bin/llama-server"
install -m 0755 "$ROOT/bin/llama-quantize" "$SIFO_HOME/bin/llama-quantize"
if compgen -G "$ROOT/lib/*.so*" >/dev/null; then cp -a "$ROOT"/lib/*.so* "$SIFO_HOME/lib/"; fi
if [[ ! -s "$SIFO_HOME/models/$MODEL_NAME" ]]; then
  install -m 0644 "$ROOT/models/$MODEL_NAME" "$SIFO_HOME/models/$MODEL_NAME"
else
  echo "Database yang ada dipertahankan: $SIFO_HOME/models/$MODEL_NAME"
fi
cp -a "$ROOT/source/." "$SIFO_HOME/source/"
cp "$ROOT/SHA256SUMS" "$SIFO_HOME/SHA256SUMS"

echo "[4/6] Instal Python sepenuhnya offline"
"$PYTHON" -m venv "$SIFO_HOME/venv"
PY_ABI="$("$PYTHON" -c 'import sys; print(f"{sys.version_info.major}{sys.version_info.minor}")')"
WHEEL_DIR="$ROOT/wheels/cp$PY_ABI"
shopt -s nullglob
SIFO_WHEELS=("$ROOT"/wheels/sifo_ai_model-*.whl)
[[ -d "$WHEEL_DIR" && "${#SIFO_WHEELS[@]}" -eq 1 ]] || {
  echo "Wheelhouse SIFO untuk CPython $PY_ABI tidak lengkap." >&2; exit 1;
}
"$SIFO_HOME/venv/bin/python" -m pip install --no-index \
  --find-links "$ROOT/wheels" --find-links "$WHEEL_DIR" "${SIFO_WHEELS[0]}" \
  "numpy>=1.26" "tokenizers>=0.19" "zstandard>=0.22" "fusepy>=3.0.1"
"$SIFO_HOME/venv/bin/python" -m pip check

cat > "$SIFO_HOME/start-sifo-ollama.sh" <<'START'
#!/usr/bin/env bash
set -Eeuo pipefail
H="${SIFO_HOME:-$HOME/.local/share/sifo}"
export SIFO_HOME="$H"
export LD_LIBRARY_PATH="$H/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$H/venv/bin/sifo" model-serve-gguf \
  --db "$H/models/olmo3-1b-stage4-instruct.sqlite3" \
  --llama-server "$H/bin/llama-server" \
  --mountpoint "$H/mnt/olmo3" --host 127.0.0.1 --port 11435 \
  --ctx-size "${SIFO_CONTEXT_SIZE:-2048}" \
  --gpu-layers "${SIFO_GPU_LAYERS:-auto}" --threads "${SIFO_THREADS:-2}" \
  --batch-size "${SIFO_BATCH_SIZE:-128}" --ubatch-size "${SIFO_UBATCH_SIZE:-32}" \
  --cache-type "${SIFO_CACHE_TYPE:-q8_0}" --ollama-compat --model-name sifo-olmo3
START
chmod 0755 "$SIFO_HOME/start-sifo-ollama.sh"

cat > "$SIFO_HOME/stop-sifo-ollama.sh" <<'STOP'
#!/usr/bin/env bash
set -u
systemctl --user stop sifo-ollama.service 2>/dev/null || true
H="${SIFO_HOME:-$HOME/.local/share/sifo}"
if command -v fusermount3 >/dev/null 2>&1; then fusermount3 -u "$H/mnt/olmo3" 2>/dev/null || true; fi
STOP
chmod 0755 "$SIFO_HOME/stop-sifo-ollama.sh"
install -m 0755 "$ROOT/uninstall.sh" "$SIFO_HOME/uninstall.sh"

mkdir -p "$HOME/.local/bin" "$HOME/.config/systemd/user"
ln -sfn "$SIFO_HOME/start-sifo-ollama.sh" "$HOME/.local/bin/sifo-ollama"
ln -sfn "$SIFO_HOME/stop-sifo-ollama.sh" "$HOME/.local/bin/sifo-ollama-stop"
ln -sfn "$SIFO_HOME/uninstall.sh" "$HOME/.local/bin/sifo-uninstall"

echo "[5/6] Verifikasi database dan binary"
"$SIFO_HOME/venv/bin/sifo" model-verify-gguf --db "$SIFO_HOME/models/$MODEL_NAME"
LD_LIBRARY_PATH="$SIFO_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ldd "$SIFO_HOME/bin/llama-server" | tee "$SIFO_HOME/logs/llama-server-ldd.txt"
if grep -q "not found" "$SIFO_HOME/logs/llama-server-ldd.txt"; then
  echo "Shared library belum lengkap; instalasi dibatalkan." >&2; exit 1
fi
LD_LIBRARY_PATH="$SIFO_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" "$SIFO_HOME/bin/llama-server" --help >/dev/null

echo "[6/6] Pasang service user SIFO"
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
TimeoutStopSec=30
KillMode=control-group
[Install]
WantedBy=default.target
SERVICE
if systemctl --user daemon-reload >/dev/null 2>&1; then
  systemctl --user enable --now sifo-ollama.service || echo "Mulai manual: $SIFO_HOME/start-sifo-ollama.sh"
else
  echo "User systemd tidak tersedia; mulai manual: $SIFO_HOME/start-sifo-ollama.sh"
fi

echo "SIFO terpasang: $SIFO_HOME"
echo "Endpoint: http://127.0.0.1:11435"
echo "OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3"
echo "Ollama sistem tidak disentuh."
