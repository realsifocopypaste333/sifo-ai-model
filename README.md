# SIFO AI Model — Native SQLite-Git Inference

SIFO is a local-first model storage, inference and orchestration platform. Model tensors and runtime state live in SQLite; Git versions source code, schemas, manifests, policies and orchestration history. Supported models execute through SIFO's own native CPU/Vulkan runtime.

The native model target is the **SIFO Stage 4 OLMo 3 1B Instruct checkpoint** published at `ArchSpace-Collection/OLMo3-1B-stage4-instruct`. This is the checkpoint configured for this SIFO project, not the generic AllenAI OLMo upstream repository. SIFO imports its BF16 Safetensors weights and assets into SQLite and executes them through the native runtime. The native CPU generation path and full-checkpoint acceptance checks are implemented. Vulkan is now required by default for startup, but currently accelerates dense matrix multiplication only; attention, RoPE, normalization, KV-cache operations, sampling, and other graph work remain on the CPU. This is a Vulkan-accelerated hybrid runtime, not yet full-GPU inference.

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
- Disk space is checked by `install.sh` on the filesystem that contains `~/.local/share/sifo` before Python dependencies or model parts are installed. The installer reads the published SIFO GitHub Release asset sizes and calculates the required free space for the remaining downloads, full SQLite assembly, a 2 GiB Python/temp reserve, and a 10% safety margin (minimum 512 MiB). Do not use the 2.97 GB source-weight figure as the SQLite database size; the installer measures the actual release artifact.

The native web and media search features use outbound internet access from the SIFO server and are started with natural-language requests in the normal chat composer. Web and news results use DDGS multi-backend lookup. Image search targets 201 unique original raster files, validates their signatures and sizes, deduplicates with SHA-256, records a source manifest, and publishes a 7z archive only after extracting it to a temporary directory and verifying every member against the original SHA-256 digest; 201 local chat previews appear with the archive. Video search uses yt-dlp first, then independent DDGS/Invidious/Piped fallbacks, and renders official YouTube players in batches of up to 50 (up to 2,000 available results per query and 2,000 video cards per conversation). Audio lookup combines YouTube, Odysee, Bilibili, PeerTube, Vimeo and Dailymotion results when available, with provider-specific embeds. Media-search files live in a separate, expiring cache under the SIFO data directory; they are not stored in or mixed with the model SQLite database. Search availability depends on network and external provider access.\n\nThe project has not yet published a verified minimum RAM/VRAM requirement for end-user hardware. Do not interpret the small-device engineering target as a guarantee that this full checkpoint will fit or run at a useful speed on every 2 GB or 4 GB device.

### Vulkan runtime requirements

The default startup backend is `auto`: SIFO tries Vulkan and falls back to the CPU reference backend if Vulkan cannot initialize. The installer installs the Python `wgpu` package, but the operating system still needs a working Vulkan loader and GPU driver for acceleration. On Debian, install `libvulkan1`, `mesa-vulkan-drivers`, and `vulkan-tools` for supported Intel/AMD GPUs. NVIDIA systems may require the appropriate proprietary driver and Vulkan ICD. Verify an adapter with `vulkaninfo --summary`; use `SIFO_BACKEND=vulkan sifo-start` only when Vulkan is intentionally required.

## Quick install and terminal controls

For a complete Debian/Linux user install, use the repository installer. Before installing Python packages or downloading model parts, it checks free space on the actual filesystem containing `~/.local/share/sifo`. It obtains the exact SQLite artifact size from the SIFO GitHub Release asset metadata, accounts for already-downloaded partial files, calculates peak working space, and stops early with the shortfall if the disk is insufficient. It then creates an isolated Python environment, resumes and verifies each part, assembles SQLite, runs SIFO's model integrity check, and removes the temporary part files after successful verification to reclaim disk space.

```bash
git clone --branch sifo-native-ai-002 --single-branch \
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

After the model passes integrity verification, `./install.sh` automatically starts SIFO and asks your desktop's default browser to open the web chat at `http://127.0.0.1:11435/`. It uses `xdg-open` (or `gio open` as a fallback). In a headless terminal session, it prints the URL instead; no browser can be opened without a graphical desktop.

To start SIFO again later (for example, after reboot):

```bash
sifo-start
# Then open http://127.0.0.1:11435/ in your browser
```

Stop it when finished:

```bash
sifo-stop
```

The default backend is `auto`: SIFO tries Vulkan and automatically falls back to its CPU reference backend when Vulkan is unavailable. To force CPU, run `SIFO_BACKEND=cpu sifo-start`; to require Vulkan with no fallback, run `SIFO_BACKEND=vulkan sifo-start`. Startup waits up to 120 seconds for the HTTP UI to become ready; override this with `SIFO_START_TIMEOUT=180 sifo-start` on slower systems. You can also override the port, for example `SIFO_BACKEND=auto SIFO_PORT=11436 sifo-start`. The default bind address is `127.0.0.1`.

**Process lifecycle is intentionally local and manual.** The installer starts SIFO once after a successful installation; later starts use `sifo-start`. These scripts use a PID file, `nohup`, a log file and direct process signals. They do not create or enable systemd units, cron jobs, desktop autostart entries, login hooks, boot startup tasks, or any other persistent autorun mechanism. Stop SIFO with `sifo-stop` (or Ctrl+C if run in the foreground).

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
python -m pip install -e '.[import,inference,vulkan,websearch]'
```

The `import` extra provides Safetensors, NumPy, tokenizer and Hugging Face download support. The `inference` extra provides the native inference dependencies, including the model chat-template renderer. The `vulkan` extra installs the Python GPU-compute backend. The `websearch` extra installs DDGS for web, news and image search, yt-dlp with its default and Deno JavaScript-runtime extras for YouTube discovery, requests for media-provider access, and py7zr for verified `.7z` image archives. The installer refreshes these search dependencies in its private virtual environment. Web and media results appear inline in the native chat and are never included in prompts sent to the SIFO model. PyTorch and Transformers are **not required** for normal SIFO-native inference.

Check that the CLI is available:

```bash
sifo --help
```

### 4. Verify system Vulkan support

Install the Debian Vulkan loader, diagnostic tools and Mesa drivers where appropriate:

```bash
sudo apt install -y libvulkan1 mesa-vulkan-drivers vulkan-tools
```

Check whether the system can see a Vulkan device:

```bash
vulkaninfo --summary
```

The Python Vulkan backend was installed with the `vulkan` extra in step 3; this step verifies the system driver and adapter.

SIFO defaults to `auto` for native serving: it attempts Vulkan and falls back to the CPU reference backend when Vulkan is unavailable. Use `SIFO_BACKEND=cpu sifo-start` to force CPU, or `SIFO_BACKEND=vulkan sifo-start` to require Vulkan and fail clearly if the adapter is unavailable.

## Model download size, disk-space preflight and SQLite parts

The installer downloads the **prebuilt SIFO SQLite database from this repository's GitHub Releases**. It does not download the model from Hugging Face during this installation path. Release assets use 64 MiB numbered chunks named:

`olmo3-1b-stage4-instruct.sqlite3.part-0000`, `part-0001`, and so on.

### Why there is no hard-coded total part count or GB number

The part count and final SQLite database byte size belong to a particular published SIFO release. They are produced when that release is packaged; they must not be guessed from the source checkpoint's 2.97 GB weight inventory or from the current part number seen in a download log. The installer reads the exact asset list and byte sizes from the selected GitHub Release and validates that part numbering is contiguous from `0000`.

For a release:
- **SQLite database bytes** = sum of the published part asset sizes.
- **Part count** = number of matching numbered part assets.
- **Download bytes remaining** = sum of each asset size minus the corresponding valid local partial file size.
- **Assembly workspace** = one full SQLite database size. The parts remain present while the assembled database is written to a temporary file and atomically renamed.
- **Python/temp reserve** = 2 GiB.
- **Safety margin** = 10% of (remaining download bytes + full database bytes), with a minimum of 512 MiB.

Therefore, before a fresh download with no cached parts, the preflight minimum is:

`2 × SQLite database size + 2 GiB + max(10% × 2 × SQLite database size, 512 MiB)`

If some parts already exist from an interrupted download, their occupied bytes are already reflected in filesystem free space; the installer only counts their remaining bytes as new download demand. This avoids double-counting cached partial downloads.

### What the installer checks

Before creating the virtual environment or downloading model data, `install.sh`:

1. Reads the latest published SIFO release metadata and selects only the SIFO SQLite part assets.
2. Checks part names are contiguous and zero-padded from `part-0000`, and reads every exact asset byte size.
3. Measures free bytes using the filesystem that contains `~/.local/share/sifo` (not the current working directory and not an assumed drive).
4. Accounts for missing download bytes, one full SQLite assembly workspace, 2 GiB for Python/pip temporary work, and the safety margin.
5. Prints the release tag, part count, measured database size in GiB and bytes, cached bytes, remaining download size, assembly workspace, reserve, safety margin, total required free space, and actual free space.
6. Exits before installing Python packages or downloading model parts if free space is insufficient, and reports exactly how many additional GiB are needed.

The check is performed against the install filesystem. If `~/.local/share/sifo` is on a different disk or mounted filesystem, that is the disk whose capacity is checked. The repository checkout's disk is not substituted for the install target.

### Peak and final disk usage

During a fresh installation, downloaded parts and the assembled SQLite database coexist temporarily. That is why the preflight reserves approximately two database copies, plus the Python/temp reserve and safety margin. After the assembled database passes `sifo model-verify-olmo3` with `"ok": true`, the installer deletes that release's temporary part directory. The verified `~/.local/share/sifo/models/olmo3-native.sqlite3` remains. If download or verification fails, the parts are retained so the operation can be resumed or diagnosed.

An already-present SQLite database is never overwritten or downloaded again. In that case, the installer performs a smaller 2 GiB free-space check for the isolated Python environment and temporary installation work.

### Download integrity

Each part must have the exact published size and a published SHA-256 digest. The installer verifies the digest before assembly. It rejects missing digests, non-contiguous numbering, incomplete assets and hash mismatches. Downloads use `wget -c`, so an interrupted part can resume when the installer is run again. After assembly, the native SIFO model verifier must report `"ok": true` before temporary parts are removed.

Run the normal installer; it prints the actual values for the release being installed:

```bash
./install.sh
```

To inspect available disk space manually:

```bash
df -h "$HOME/.local/share"
df -B1 --output=avail "$HOME/.local/share" | tail -n 1
```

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
  --backend vulkan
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

- Responsive desktop and mobile layout with searchable active and hidden conversations.
- Animated collapsible desktop sidebar to maximize the chat area, plus a mobile slide-in drawer.
- Hide a conversation from the active list without deleting its messages; hidden conversations can be restored.
- Export a JSON backup containing both active and hidden conversations.
- Eight themes (Midnight, Classic Dark, Graphite, Ocean, Forest, Sakura, Light and System) with 13 accent colors, selectable font family and font size.
- Temperature, top-p and maximum-new-token settings.
- Markdown-style response rendering, copy-message controls and an animated inference dashboard.
- Live inference status with model name, CPU/Vulkan backend and device, elapsed time, prompt-token progress and generated-token count.
- A Stop control backed by a native cancellation endpoint; the runtime cooperatively stops at safe token-processing boundaries.
- Direct web and news lookup from the chat composer, powered by DDGS multi-backend lookup (automatic backend, then Bing/Brave/Google fallback where available), with up to 12 inline source cards.
- Direct image lookup targeting 201 unique original raster images. SIFO validates public HTTPS downloads, redirect destinations, MIME/signature, 4 MiB per-file and 1 GiB total limits, deduplicates by SHA-256, stores a sources manifest, and builds an integrity-verified `.7z` archive before showing the completed gallery. SIFO re-extracts the archive to a temporary directory and compares every archived file with its original SHA-256 digest. The chat previews use local media-cache URLs; the archive is downloadable from the same message.
- Direct video lookup using yt-dlp first, with DDGS, Invidious and Piped fallback indexes; official YouTube embeds load only when selected. Results are paged in batches of 50, capped at 2,000 per query and per conversation.
- Direct audio/music lookup across YouTube, Odysee, Bilibili, PeerTube, Vimeo and Dailymotion when providers return compatible public result URLs; only allowlisted official provider players are embedded.
- Read-page previews for public HTML/text sources, with private/local IP and redirect checks and a 2 MB response limit.
- Web, media and source-page results are stored as separate chat entries; direct search commands and result entries are excluded from prompts sent to the SIFO model.

Conversation data and display preferences are stored in that browser's local storage. Hiding a conversation only sets a hidden flag; it does not remove the messages from local storage or from JSON backups. The data is still browser-local, is not synchronized to the SQLite model database or shared between browsers, and can be lost if the browser's site data is cleared. The server does not yet use stored conversations as cross-chat AI memory. Web/news/media searches and source-page previews are independent browser chat entries; the native AI only receives normal user and assistant messages, never direct-search commands or search results. The response body is still returned after generation completes, so the status dashboard updates live but assistant text is not yet streamed token by token. A stop request is handled at a safe boundary between model operations; a matrix operation already executing on the CPU/GPU is allowed to finish first.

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

Vulkan tests require a working Vulkan-capable system and the installed `vulkan` extra.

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
