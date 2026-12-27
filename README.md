# SIFO AI Model — Native SQLite-Git Inference

SIFO is a local-first model storage, inference and orchestration platform. Model tensors and runtime state live in SQLite; Git versions source code, schemas, manifests, policies and orchestration history. Supported models execute through SIFO's own native CPU/Vulkan runtime.

The native model target is the **SIFO Stage 4 OLMo 3 1B Instruct checkpoint** published at `ArchSpace-Collection/OLMo3-1B-stage4-instruct`. This is the checkpoint configured for this SIFO project, not the generic AllenAI OLMo upstream repository. SIFO imports its BF16 Safetensors weights and assets into SQLite and executes them through the native runtime. The native CPU generation path and full-checkpoint acceptance checks are implemented; Vulkan acceleration is currently limited to dense matrix multiplication.

> **Status:** Native SQLite-backed CPU text generation has passed the repository's full-checkpoint acceptance workflow. The runtime is still experimental, not a production-qualified chat product. See [Current status and limitations](#current-status-and-limitations).

## Contents

- [What SIFO does](#what-sifo-does)
- [Requirements](#requirements)
- [Quick install and terminal controls](#quick-install-and-terminal-controls)
- [Install on Debian](#install-on-debian)
- [Import the OLMo 3 model](#import-the-olmo-3-model)
- [Verify the model in SQLite](#verify-the-model-in-sqlite)
- [Generate text with SIFO Native](#generate-text-with-sifo-native)
- [Run the SIFO-native HTTP API](#run-the-sifo-native-http-api)
- [Open SIFO Web Chat](#open-sifo-web-chat)
- [Use the API with curl](#use-the-api-with-curl)
- [Optional: use the Ollama CLI as a client](#optional-use-the-ollama-cli-as-a-client)
- [Use a different database location](#use-a-different-database-location)
- [Run tests](#run-tests)
- [Portable .sifomodel packages](#portable-sifomodel-packages)
- [Architecture](#architecture)
- [GNU/Linux and RISC-V platform support](docs/PLATFORM-SUPPORT.md)
- [FLOSS and GNU/Linux engineering policy](docs/FLOSS-AND-PLATFORM-POLICY.md)
- [Current status and limitations](#current-status-and-limitations)
- [Legacy paths](#legacy-paths)
- [Uninstall](#uninstall)
- [License](#license)

## Platform and licensing direction

This branch establishes GNU/Linux-first, FLOSS-first and CPU-first engineering policy. x86-64, AArch64 and RISC-V 64-bit are explicit architecture targets. RISC-V currently has runtime architecture diagnostics and an RV64 cross-toolchain CI probe; native RISC-V qualification is not yet complete. See the [platform qualification gates](docs/PLATFORM-SUPPORT.md) and [FLOSS policy](docs/FLOSS-AND-PLATFORM-POLICY.md).

## What SIFO does

1. **SQLite tensor store** — stores checkpoint tensors, tokenizer/config assets, provenance and integrity metadata. Tensor reads are demand-driven and bounded.
2. **Git orchestration** — versions code, model manifests, schemas, policies, tests and workflows. Large model weights and SQLite databases do not belong in Git.
3. **Native inference** — SIFO's OLMo 3 graph performs tokenization, decoder forward passes, KV-cache updates, logits calculation, sampling and decoding.
4. **CPU/Vulkan compute** — CPU is the reference backend. The optional Vulkan backend currently accelerates dense matrix products; attention, RoPE, normalization and KV-cache operations still execute on CPU.
5. **HTTP compatibility** — SIFO can expose its own Ollama-compatible API. The SIFO server executes inference itself; it does not start, proxy to, or modify the stock Ollama daemon.
6. **Orchestration** — SQLite-backed plans, approval gates, Git workflows and audit records.

## Requirements

### Supported development environment

- Debian 12 (Bookworm), Debian 13 (Trixie), or Debian Testing.
- 64-bit Linux.
- Python 3.11 or newer.
- Git and an internet connection for cloning the repository and downloading the model snapshot.
- Several gigabytes of free disk space. The imported checkpoint contains approximately 2.97 GB of model weights, in addition to the downloaded snapshot, SQLite database, Python environment and temporary files.

The project has not yet published a verified minimum RAM/VRAM requirement for end-user hardware. Do not interpret the small-device engineering target as a guarantee that this full checkpoint will fit or run at a useful speed on every 2 GB or 4 GB device.

### Optional Vulkan support

For Vulkan acceleration, install a working Vulkan loader and a driver for your GPU. On Debian, Mesa's Vulkan drivers are a convenient open-source option for supported GPUs. Proprietary GPU drivers may require the vendor's Debian instructions.

## Quick install and terminal controls

For a complete Debian/Linux user install, use the repository installer. It creates an isolated Python environment under `~/.local/share/sifo/venv`, downloads the latest SIFO SQLite model from this repository's GitHub Releases when the database is absent, verifies each release part using its published SHA-256 digest, assembles the database and runs SIFO's model integrity check.

```bash
git clone --branch olmo3-1b-stage4-sft --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
chmod +x install.sh uninstall.sh
./install.sh
```

The installer requires Python 3.11+, `python3-venv`, `curl` and `wget`. If a required Debian package is missing, install it explicitly with apt (the installer itself must be run as the normal user, not with sudo). Interrupted model downloads can be resumed by running `./install.sh` again; `wget -c` resumes the release parts. An existing model database is never overwritten automatically.

### Native terminal shortcuts

After installation, these commands are available from `~/.local/bin`:

| Command | Action |
|---|---|
| `sifo-start` | Start SIFO native inference in the background and wait for the web UI to answer. |
| `sifo-stop` | Stop only the SIFO process recorded in its PID file. |
| `sifo-status` | Show process, model database and HTTP readiness. |
| `sifo-logs` | Follow the live SIFO server log; press Ctrl+C to leave the log viewer. |
| `sifo-logs --lines 200` | Print the latest 200 log lines and exit. |

Start and open the web chat:

```bash
sifo-start
# Open http://127.0.0.1:11435/ in your browser
```

Stop it when finished:

```bash
sifo-stop
```

The default backend is CPU. To choose another backend or port for a manual start, set the environment variables for that command, for example `SIFO_BACKEND=auto SIFO_PORT=11436 sifo-start`. The default bind address is `127.0.0.1`.

**Process lifecycle is intentionally manual.** These scripts use a PID file, `nohup`, a log file and direct process signals. They do not create or enable systemd units, cron jobs, desktop autostart entries, login hooks, boot startup tasks, or any other autorun mechanism. SIFO starts only when you run `sifo-start` and stops with `sifo-stop` (or Ctrl+C if run in the foreground).

### Uninstall

```bash
./uninstall.sh
```

The default uninstall removes the virtual environment, terminal shortcuts, logs and runtime state but preserves the SQLite model database. To remove the model database and all SIFO data as well, use the explicit destructive option:

```bash
./uninstall.sh --purge
```

The uninstaller asks for confirmation and only operates inside `~/.local/share/sifo` and the SIFO shortcuts it installed in `~/.local/bin`. It does not touch systemd, system services, Ollama, Vulkan drivers or unrelated files.

---

## Install on Debian

Commands below install SIFO in a Python virtual environment under your home directory. They do not install, remove, or reconfigure Ollama, and they do not change system Vulkan settings.

### 1. Install system packages

```bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
```

Check the Python version:

```bash
python3 --version
```

It must report Python 3.11 or newer.

### 2. Clone the SIFO branch

The native OLMo 3 implementation and instructions in this README refer to the `olmo3-1b-stage4-sft` branch.

```bash
git clone --branch olmo3-1b-stage4-sft --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
```

To confirm the branch and working tree:

```bash
git branch --show-current
git status --short
```

### 3. Create a virtual environment and install SIFO

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[import,inference]'
```

The `import` extra provides Safetensors, NumPy, tokenizer and Hugging Face download support. The `inference` extra provides the native inference dependencies, including the model chat-template renderer. PyTorch and Transformers are **not required** for normal SIFO-native CPU inference.

Check that the CLI is available:

```bash
sifo --help
```

### 4. Optional: install Vulkan dependencies

Install the Debian Vulkan loader, tools and Mesa drivers:

```bash
sudo apt install -y libvulkan1 mesa-vulkan-drivers vulkan-tools
```

Check whether the system can see a Vulkan device:

```bash
vulkaninfo --summary
```

Then install SIFO's optional Python Vulkan backend inside the activated virtual environment:

```bash
python -m pip install -e '.[vulkan]'
```

If `vulkaninfo` is unavailable or no compatible adapter is found, use `--backend cpu`. Do not use `--backend vulkan` unless the Vulkan driver and adapter are working. The `auto` setting attempts Vulkan and falls back to CPU when Vulkan initialization fails.

## Download the SIFO model from this GitHub repository

The prebuilt SIFO SQLite model is published in this repository's **GitHub Releases** as numbered 64 MiB parts:

`olmo3-1b-stage4-instruct.sqlite3.part-0000`, `part-0001`, ...

These are the model database artifacts produced for SIFO. The Debian installer downloads them from **this GitHub repository**, not from Hugging Face. The download script always discovers the latest published GitHub Release, so a new release does not require editing a version or tag in the install commands.

### 1. Install download tools

```bash
sudo apt update
sudo apt install -y curl wget python3
```

### 2. Download the latest SIFO SQLite model (resumable)

```bash
set -euo pipefail

REPO="realsifocopypaste333/sifo-ai-model"
MODEL_DIR="$HOME/.local/share/sifo/models"
WORK_DIR="$MODEL_DIR/download"
mkdir -p "$WORK_DIR" "$MODEL_DIR"

# Ask this GitHub repository for its latest published release.
curl -fL --retry 5 --retry-delay 2 \
  "https://api.github.com/repos/$REPO/releases/latest" \
  -o "$WORK_DIR/latest-release.json"

# Download every numbered SQLite part from that release.
python3 - "$WORK_DIR/latest-release.json" "$WORK_DIR" <<'PY'
import hashlib, json, pathlib, subprocess, sys

metadata = json.loads(pathlib.Path(sys.argv[1]).read_text())
directory = pathlib.Path(sys.argv[2])
assets = metadata.get("assets", [])
parts = sorted(
    (asset for asset in assets
     if asset["name"].startswith("olmo3-1b-stage4-instruct.sqlite3.part-")),
    key=lambda asset: asset["name"],
)
if not parts:
    raise SystemExit(
        f"Release {metadata.get('tag_name')} has no SIFO SQLite model parts."
    )

print(f"Downloading SIFO model from GitHub release: {metadata['tag_name']}")
for asset in parts:
    target = directory / asset["name"]
    # -c resumes an existing partial file when the connection was interrupted.
    subprocess.run(
        ["wget", "-c", "--tries=10", "--timeout=30",
         asset["browser_download_url"]],
        cwd=directory,
        check=True,
    )
    expected = (asset.get("digest") or "").removeprefix("sha256:")
    if expected:
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"SHA256 mismatch: {asset['name']}")
    if target.stat().st_size != asset["size"]:
        raise SystemExit(f"Incomplete asset: {asset['name']}")
print(f"Verified {len(parts)} model parts.")
PY
```

If the internet disconnects, run the same block again. `wget -c` continues each incomplete part; the script verifies every completed part against the SHA-256 digest and expected size published in the GitHub Release metadata. It stops if a part is incomplete or fails verification.

### 3. Assemble the SQLite model

Only assemble after the download script reports that all parts are verified:

```bash
cat "$HOME/.local/share/sifo/models/download"/olmo3-1b-stage4-instruct.sqlite3.part-* \
  > "$HOME/.local/share/sifo/models/olmo3-native.sqlite3"
```

The numbered part filenames are zero-padded, so shell sorting keeps the original byte order. Keep the part files until the assembled database has passed verification; they are also the resume cache if you need to download again.

### 4. Verify the downloaded SIFO database

```bash
sifo model-info-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3"

sifo model-verify-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3"
```

Proceed only when model verification reports `"ok": true`. This workflow downloads the prebuilt SIFO SQLite model artifact from GitHub Releases; it does not fetch model weights from Hugging Face or re-import an upstream checkpoint.

## Verify the model in SQLite

Inspect the imported model:

```bash
sifo model-info-olmo3
```

Verify stored tensors, assets, layer inventory and tokenizer:

```bash
sifo model-verify-olmo3
```

A successful verification reports `"ok": true` and includes integrity and tensor-count information. If verification fails, do not proceed as though the model were ready; retain the error output and investigate the import/database.

## Generate text with SIFO Native

This is the direct native inference command. It reads the checkpoint from SQLite and runs the SIFO OLMo 3 graph. Start with CPU to avoid depending on GPU drivers:

```bash
sifo model-generate-olmo3 \
  --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \
  --model-id olmo3-1b-stage4-instruct \
  --prompt "Hello. Briefly explain what SQLite is." \
  --max-tokens 64 \
  --backend cpu
```

The generated text is printed to the terminal. You can change the prompt and token limit:

```bash
sifo model-generate-olmo3 \
  --prompt "Explain how SQLite-Git orchestration works." \
  --max-tokens 128 \
  --context-tokens 2048 \
  --backend cpu
```

The command defaults to the native database and model ID shown above, so `--db` and `--model-id` can be omitted when using the default installation.

Available backend choices:

- `--backend cpu` — use SIFO's CPU reference graph.
- `--backend auto` — attempt SIFO's Vulkan dense-matmul backend, then fall back to CPU if Vulkan cannot initialize.
- `--backend vulkan` — require Vulkan; fail if no compatible Vulkan backend is available.

Generation options include `--temperature`, `--top-k`, `--top-p`, `--seed`, `--context-tokens` and `--tensor-cache-mib`. Use `sifo model-generate-olmo3 --help` to see the options available in the installed revision.

## Run the SIFO-native HTTP API

SIFO can serve the imported model through its own Ollama-compatible HTTP subset. This is a SIFO server process; it does not require the Ollama daemon.

In terminal 1:

```bash
cd ~/sifo-ai-model
source .venv/bin/activate
sifo ollama-native-serve \
  --host 127.0.0.1 \
  --port 11435 \
  --context-tokens 2048 \
  --backend cpu
```

Keep this terminal running. The server loads the SQLite checkpoint and routes generation requests to SIFO's native OLMo 3 graph.

The server listens on localhost by default. Keep it bound to localhost unless you have deliberately configured network access and appropriate security controls.

### Open SIFO Web Chat

The native server also serves a built-in responsive chat interface at its root URL. After starting the server, open this address in a browser on the same machine:

```text
http://127.0.0.1:11435/
```

The web app sends chat requests to the same-origin `/api/chat` endpoint, which invokes the SIFO-native OLMo 3 executor. It does not call an external AI service and does not require the Ollama daemon.

Included features:

- Responsive desktop and mobile layout.
- Multiple conversation threads, with recent chat history stored in that browser's local storage.
- New conversation control and suggested prompts.
- Temperature, top-p and maximum-new-token settings.
- Markdown-style response rendering and a loading indicator.

Conversation history is kept in the browser's local storage; it is not currently synchronized to the SQLite database or shared between browsers. The current native executor completes a response before returning it, so the web interface shows a loading indicator rather than true token-by-token streaming.

**Security:** the server currently has no user authentication. Keep the default `127.0.0.1` binding. Do not expose port 11435 directly to the public internet. Remote/LAN access should only be configured behind an authenticated, appropriately secured reverse proxy.


## Use the API with curl

In terminal 2, check the SIFO service:

```bash
curl http://127.0.0.1:11435/
curl http://127.0.0.1:11435/api/version
curl http://127.0.0.1:11435/api/tags
```

Send a chat request:

```bash
curl http://127.0.0.1:11435/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "sifo/olmo3:stage4",
    "messages": [
      {"role": "user", "content": "Explain SQLite in simple terms."}
    ],
    "stream": false,
    "options": {
      "temperature": 0.2,
      "num_predict": 64
    }
  }'
```

Or use the generate endpoint:

```bash
curl http://127.0.0.1:11435/api/generate \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "sifo/olmo3:stage4",
    "prompt": "What is SQLite-Git?",
    "stream": false,
    "options": {"num_predict": 64}
  }'
```

The current bridge implements a limited Ollama-compatible API subset. It returns a completed generation as one content chunk when streaming is enabled; it does not yet stream each generated token as soon as it is produced.

## Optional: use the Ollama CLI as a client

The Ollama CLI is optional. It is only a client in this setup; SIFO remains the inference server.

With the SIFO HTTP server still running, open another terminal where the Ollama CLI is installed and point it at SIFO:

```bash
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
```

This directs that CLI invocation to SIFO's API endpoint. It does **not** make the stock Ollama daemon load SQLite tensors or execute the model. Do not confuse client/protocol compatibility with a native Ollama model runner.

## Use a different database location

Set `SIFO_HOME` before running SIFO to change the default data directory:

```bash
export SIFO_HOME="$HOME/.local/share/sifo"
```

Or pass an explicit database path to the model commands:

```bash
sifo model-info-olmo3 --db /path/to/olmo3-native.sqlite3
sifo model-verify-olmo3 --db /path/to/olmo3-native.sqlite3
sifo model-generate-olmo3 \
  --db /path/to/olmo3-native.sqlite3 \
  --prompt "Test the native model." \
  --max-tokens 32 \
  --backend cpu
```

Make sure the user running SIFO has read/write access to the database and its parent directory.

## Run tests

Install development dependencies:

```bash
python -m pip install -e '.[dev]'
```

Run the test suite:

```bash
pytest -q
```

The optional reference test environment installs PyTorch and Transformers. It is useful for comparing SIFO's graph against the upstream implementation, but is not required to run the normal native CPU inference command:

```bash
python -m pip install -e '.[dev,reference]'
pytest -q
```

Vulkan tests require a working Vulkan-capable system and the optional `vulkan` extra.

## Portable .sifomodel packages

SIFO provides an initial portable `.sifomodel` directory package containing a manifest, SQLite tensor shard(s), tensor inventory and integrity hashes.

Export a model:

```bash
sifo model-export-sifo \
  --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \
  --model-id olmo3-1b-stage4-instruct \
  --output ./olmo3-stage4.sifomodel
```

Import a package into another SIFO database:

```bash
sifo model-import-sifo \
  --db ~/.local/share/sifo/models/imported.sqlite3 \
  --package ./olmo3-stage4.sifomodel
```

Use `--replace` only when intentionally replacing an existing model ID. Package checksums provide integrity verification, not publisher authenticity; signed package metadata remains future work.

## Architecture

```text
Prompt
  |
  v
SIFO tokenizer (asset stored in SQLite)
  |
  v
SQLiteNativeOLMo3Model
  |-- bounded tensor cache
  |-- embedding row reads
  |-- streamed projection tiles
  |-- output vocabulary row reads
  |
  v
OLMo3CPUReferenceGraph
  |-- OLMo 3 decoder layers
  |-- Q/K normalization and RoPE
  |-- grouped-query causal attention
  |-- sliding-window/full-attention KV cache
  |-- gated MLP and residual paths
  |
  v
logits -> sampling -> token decode
  |
  v
Generated text
```

The SQLite database is the model/tensor store. Git tracks source, schemas, manifests, policies and reproducible engineering history; model weights and large database files should not be committed to Git.

More design documents:

- [Universal model factory and adapter contract](docs/UNIVERSAL-MODEL-FACTORY.md)
- [SIFO model package and Ollama compatibility bridge](docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md)
- [Ollama compatibility contract](docs/OLLAMA-COMPATIBILITY.md)
- [Tiered storage and memory](docs/TIERED-STORAGE-AND-MEMORY.md)
- [Federated orchestration and Model Council](docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Skill and plugin system](docs/SKILL-PLUGIN-SYSTEM.md)
- [Engineering roadmap](ROADMAP.md)

## Current status and limitations

### Verified in the repository's full-checkpoint acceptance workflow

- The pinned OLMo 3 Stage 4 checkpoint is imported into an isolated SQLite database.
- The acceptance workflow verifies the expected tensor and asset inventory and database integrity.
- Native SIFO CPU outputs are compared with the upstream Transformers implementation for the workflow's configured hidden-state/logit parity checks.
- The workflow runs a real prompt through `sifo model-generate-olmo3 --backend cpu` and checks that generation returns text.
- The generation smoke test is a short bounded test; it does not establish long-form response quality, multi-turn chat quality, production throughput or low-memory qualification.

See the [native OLMo 3 full-checkpoint acceptance workflow](.github/workflows/native-olmo3-checkpoint-acceptance.yml) and [GitHub Actions runs](https://github.com/realsifocopypaste333/sifo-ai-model/actions).

### Implemented, but still experimental

- Native SQLite-backed OLMo 3 CPU reference graph and autoregressive text generation.
- Bounded tensor cache and tiled/on-demand SQLite reads for large projection matrices.
- SIFO-owned Ollama-compatible HTTP subset with native executor wiring.
- Optional Vulkan acceleration for dense matrix multiplication.

### Not yet production-qualified

- Multi-turn chat quality and end-to-end testing with the real checkpoint through the HTTP bridge.
- Token-by-token streaming, request cancellation and full Ollama API coverage.
- Full Vulkan execution of attention, RoPE, normalization and KV-cache operations.
- Measured RAM/VRAM limits, performance benchmarks and qualification on the intended low-resource hardware.
- Production packaging, robust service management and signed model-package metadata.

The SIFO-native CPU generation path is real and has passed the repository's configured acceptance checks. That is not the same as claiming that every API feature, GPU operator, hardware target or production deployment is complete.

## Legacy paths

The previous GGUF/llama.cpp/FUSE/Ollama-backed route is retired and disabled for the OLMo 3 native workflow. Do not use the retired `model-setup-ollama-olmo3`, `model-serve-gguf`, `model-build-virtual-gguf` or related commands as the SIFO-native installation path.

SIFO's native path imports the original checkpoint into SQLite and runs the model through SIFO's own graph. It does not require GGUF conversion, a FUSE mount, llama.cpp or the Ollama daemon.

## Uninstall

Run the repository uninstaller:

```bash
./uninstall.sh
```

By default, it removes the SIFO virtual environment, terminal shortcuts, logs and runtime state while preserving the SQLite model database. To remove the model and every SIFO data file too, explicitly run:

```bash
./uninstall.sh --purge
```

The uninstaller requests confirmation and never uses systemd. It does not uninstall or modify Ollama, system Vulkan drivers, or unrelated files.

## License

The SIFO project is AGPL-3.0-or-later. The selected model checkpoint and each third-party dependency retain their own licenses. Review those licenses before redistribution.
