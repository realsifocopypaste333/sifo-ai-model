# SIFO AI Model — Native SQLite-Git Inference

SIFO is a local-first model storage, inference and orchestration platform. Model tensors and runtime state live in SQLite; Git versions source code, schemas, manifests, policies and orchestration history. Supported models execute through SIFO's own native CPU/Vulkan runtime.

The native model target is the **SIFO Stage 4 OLMo 3 1B Instruct checkpoint** published at `ArchSpace-Collection/OLMo3-1B-stage4-instruct`. This is the checkpoint configured for this SIFO project, not the generic AllenAI OLMo upstream repository. SIFO imports its BF16 Safetensors weights and assets into SQLite and executes them through the native runtime. The native CPU generation path and full-checkpoint acceptance checks are implemented; Vulkan acceleration is currently limited to dense matrix multiplication.

> **Status:** Native SQLite-backed CPU text generation has passed the repository's full-checkpoint acceptance workflow. The runtime is still experimental, not a production-qualified chat product. See [Current status and limitations](#current-status-and-limitations).

## Contents

- [What SIFO does](#what-sifo-does)
- [Requirements](#requirements)
- [Install on Debian](#install-on-debian)
- [Import the OLMo 3 model](#import-the-olmo-3-model)
- [Verify the model in SQLite](#verify-the-model-in-sqlite)
- [Generate text with SIFO Native](#generate-text-with-sifo-native)
- [Run the SIFO-native HTTP API](#run-the-sifo-native-http-api)
- [Use the API with curl](#use-the-api-with-curl)
- [Optional: use the Ollama CLI as a client](#optional-use-the-ollama-cli-as-a-client)
- [Use a different database location](#use-a-different-database-location)
- [Run tests](#run-tests)
- [Portable .sifomodel packages](#portable-sifomodel-packages)
- [Architecture](#architecture)
- [Current status and limitations](#current-status-and-limitations)
- [Legacy paths](#legacy-paths)
- [Uninstall](#uninstall)
- [License](#license)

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

## Download and import the SIFO OLMo checkpoint

The model repository used by this project is:

`ArchSpace-Collection/OLMo3-1B-stage4-instruct`

This is the Stage 4 Instruct checkpoint selected for SIFO; do not substitute `allenai/OLMo-1B` or another generic upstream OLMo model.

### Resumable download of the latest published revision

Use `wget -c` so interrupted individual files continue from the existing partial file when the command is run again. The script below resolves the current Hugging Face revision first, records that immutable commit SHA, then downloads every file at that exact revision. It includes the model weights, tokenizer/configuration assets and `SHA256SUMS` required by SIFO's importer.

Install the download utilities:

```bash
sudo apt install -y wget curl
```

Run from the activated SIFO virtual environment:

```bash
set -euo pipefail

MODEL_REPO="ArchSpace-Collection/OLMo3-1B-stage4-instruct"
CACHE_ROOT="$HOME/.local/share/sifo/downloads/olmo3-stage4-instruct"

# Resolve latest main to an immutable commit; every file below uses this SHA.
REVISION="$(curl -fsSL "https://huggingface.co/api/models/$MODEL_REPO" \
  | python -c 'import json,sys; print(json.load(sys.stdin)["sha"])')"
MODEL_DIR="$CACHE_ROOT/$REVISION"
mkdir -p "$MODEL_DIR"
printf '%s\n' "$REVISION" | tee "$MODEL_DIR/REVISION" "$CACHE_ROOT/LATEST"

# Get the complete file inventory for that exact revision.
curl -fsSL "https://huggingface.co/api/models/$MODEL_REPO/tree/$REVISION?recursive=true&expand=false" \
  -o "$MODEL_DIR/.file-list.json"

python - "$MODEL_DIR/.file-list.json" "$MODEL_DIR" "$MODEL_REPO" "$REVISION" <<'PY'
import json, pathlib, subprocess, sys
listing, destination, repo, revision = sys.argv[1:]
root = pathlib.Path(destination)
items = json.loads(pathlib.Path(listing).read_text())
files = sorted(item["path"] for item in items if item.get("type") == "file")
if not files:
    raise SystemExit("Hugging Face returned no files; check repository access and revision.")
base = f"https://huggingface.co/{repo}/resolve/{revision}"
for relative in files:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    # Run wget in the target directory: -c resumes the existing partial file.
    subprocess.run(
        ["wget", "-c", f"{base}/{relative}"],
        cwd=target.parent,
        check=True,
    )
print(f"Downloaded {len(files)} files into {root}")
PY
```

If the connection drops, run the same download block again. It resolves the latest revision again; if the model publisher has not updated the revision, `wget -c` resumes the existing partial files. If a new revision was published in the meantime, use its newly recorded SHA and a fresh directory so files from different revisions are never mixed.

For a private/gated repository, authenticate with Hugging Face first and configure `wget`/ `curl` authorization; do not paste access tokens into shell history or commit them.

### Import the downloaded revision into SQLite

Use the exact SHA recorded in `REVISION`:

```bash
REVISION="$(cat "$HOME/.local/share/sifo/downloads/olmo3-stage4-instruct/$(cat "$HOME/.local/share/sifo/downloads/olmo3-stage4-instruct/LATEST")/REVISION")"
sifo model-import-olmo3 \
  --source-dir "$HOME/.local/share/sifo/downloads/olmo3-stage4-instruct/$REVISION" \
  --revision "$REVISION"
```

The importer validates the checkpoint layout, BF16 tensor metadata, required assets and upstream SHA256 checksums before committing the model to SQLite. It streams tensor bytes in bounded chunks; model weights are not placed in Git and are not converted to GGUF.

The default database path is:

```text
~/.local/share/sifo/models/olmo3-native.sqlite3
```

Keep the downloaded directory: it is the resumable source snapshot and can be reused for a later import or verification. Import does not overwrite an existing model ID; use a separate database/model ID for a distinct revision unless you deliberately follow the replacement procedure.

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

To remove the Python environment, leave the repository directory and delete the local clone:

```bash
deactivate 2>/dev/null || true
cd ..
rm -rf sifo-ai-model
```

The model database and downloaded checkpoint are stored separately under `~/.local/share/sifo` by default. If you also want to delete those files, inspect that directory first and remove it deliberately:

```bash
du -sh ~/.local/share/sifo
# Only if you intentionally want to delete the SIFO database, downloads and state:
rm -rf ~/.local/share/sifo
```

This does not uninstall or modify Ollama or system Vulkan drivers.

## License

The SIFO project is AGPL-3.0-or-later. The selected model checkpoint and each third-party dependency retain their own licenses. Review those licenses before redistribution.
