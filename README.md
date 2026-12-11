# SIFO AI Model

**SQLite-first, Git-orchestrated local AI model runtime.**

The primary checkpoint target is **[ArchSpace-Collection/OLMo3-1B-stage4-instruct](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct)** — the community-published OLMo 3 1B Baseline, Stage 4 Instruct SFT checkpoint. It is a BF16 Safetensors checkpoint using the official Transformers `Olmo3ForCausalLM` implementation and does not require remote code.

This repository is being migrated from the older `allenai/OLMo-1B` implementation. The existing OLMo-1-specific importer/runtime must **not** be used on OLMo 3 weights. OLMo 3 import, architecture validation, inference parity, Vulkan execution, and agent tool calling have separate acceptance gates; none is considered complete merely because the checkpoint can be downloaded or stored.

## Primary model profile

| Property | Target |
|---|---|
| Hugging Face ID | `ArchSpace-Collection/OLMo3-1B-stage4-instruct` |
| Variant | OLMo 3 1B Baseline — Stage 4 Instruct SFT |
| Architecture | `Olmo3ForCausalLM` |
| Weight format | Safetensors, BF16 |
| Context capacity | 65,536 tokens (not the recommended constrained-device context) |
| Training sequence | 32,768 tokens |
| Attention | `[SWA, SWA, SWA, Full]` |
| Sliding window | 4,096 tokens |
| Vocabulary | 100,278 real tokens |
| Transformers | `>=4.57.6,<5` per model card |
| Remote code | Not required for this baseline checkpoint |

The model card states that Stage 3/4 apply YaRN only to Full-Attention layers; SWA layers retain original RoPE and their 4,096-token local window. Preserve these semantics exactly. Do not assume the legacy OLMo engine implements them.

## Non-negotiable design goals

- Debian Testing / GNU/Linux first; Python 3.
- SQLite is the canonical local store for chunked model tensors, tokenizer/config assets, manifests, checksums, and operational state.
- Git versions source, schemas, migrations, model manifests, pinned upstream revisions, workflows, policies, and skills. Large weights, databases, caches, and generated artifacts stay outside Git.
- Use the selected pretrained OLMo 3 1B Stage 4 Instruct SFT checkpoint; do not initialize replacement random weights.
- Stream Safetensors into bounded SQLite chunks; avoid whole-checkpoint copies where possible.
- Runtime must implement OLMo 3's exact attention schedule, sliding-window masking, RoPE/YaRN behavior, normalization, tokenizer, and chat template. Unsupported behavior must fail explicitly.
- Existing Ollama Vulkan installation is user-managed and must never be reinstalled, rebuilt, restarted, or reconfigured by SIFO.
- Keep SQLite-native inference distinct from Ollama. Stock Ollama does not directly execute SQLite BLOB checkpoints; use a separately validated compatible export/backend or a separate SIFO API service.
- Minimum constrained-device test target: 2 GB system RAM + 2 GB VRAM; 4 GB system RAM is preferred. UMA is one shared physical pool, not additive. These are test targets, not guarantees.
- FLOSS-first, no hidden downloads or telemetry.

## Architecture

1. **Pinned model source** — exact HF repository, immutable commit SHA, model card, license, config, tokenizer and checksum manifest.
2. **SQLite tensor store** — tensor metadata, dtype/shape, quantization metadata, checksummed BLOB chunks, tokenizer/chat-template assets and import state.
3. **Out-of-core loader** — bounded chunk reads, bounded host cache, layer-aware staging, prefetch/backpressure and eviction.
4. **OLMo 3 inference runtime** — correct OLMo 3 block semantics, 3:1 sliding-window/full-attention schedule, 4,096-token SWA, YaRN on full-attention layers, KV cache and sampling.
5. **Vulkan compute backend** — explicit device/resource selection, bounded staging and operator-by-operator parity against a trusted reference. Do not describe matrix-multiply acceleration as full-GPU inference.
6. **Git orchestration** — versioned manifests, schemas, migrations, workflows, policies and skills.
7. **Agent/API integration** — separate OpenAI-compatible SIFO endpoint, then Hermes Agent tool-call bridge with permission scopes, cancellation and audit.
8. **Ollama integration boundary** — preserve the installed Ollama/Vulkan setup. Any Ollama-compatible artifact or backend is a separate, explicitly validated integration; SQLite is still canonical.

See [the OLMo 3 model profile and migration plan](docs/models/OLMO3-1B-OLLAMA.md), [the roadmap](ROADMAP.md), and [Ollama integration boundaries](docs/OLLAMA-INTEGRATION.md).

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
sifo doctor
sifo init
sifo ollama status
sifo db-check
```

## Resolve and download a pinned snapshot

Do not use an empty `$REV` or a floating `main` revision for a reproducible import. Resolve the current commit SHA first, inspect it, then use the same SHA for download and manifest:

```bash
python -m pip install -U huggingface_hub
hf models info ArchSpace-Collection/OLMo3-1B-stage4-instruct --expand sha,config,siblings
```

After recording the returned 40-character SHA in the model manifest:

```bash
hf download ArchSpace-Collection/OLMo3-1B-stage4-instruct \
  --revision <40-character-commit-sha> \
  --local-dir "$HOME/models/OLMo3-1B-stage4-Instruct"
```

The model card's embedded loading snippet contains a different repository ID in its `repo_id` assignment. Use the exact repository ID above and verify the downloaded `config.json`, tokenizer files, and Safetensors before importing.

## Import and inspect the OLMo 3 checkpoint

Install the importer dependencies and import only the pinned local snapshot:

```bash
python -m pip install -e '.[import]'
sifo model-import-olmo3 \
  --source-dir "$HOME/models/OLMo3-1B-stage4-Instruct" \
  --revision <40-character-commit-sha> \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"
sifo model-info-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"
```

The importer validates the OLMo 3 architecture and streams tensors/assets into SQLite. The inspection command checks the stored config, provenance, assets and per-layer tensor counts. It does not run generation.

## Store and mount a GGUF without a persistent GGUF file

After the existing conversion path creates a GGUF artifact, import it into the same SQLite model database. Import streams the file into checksummed SQLite chunks; it does not load the full file into RAM:

```bash
sifo model-import-gguf \
  --source "$HOME/.local/share/sifo/exports/olmo3-1b-stage4-instruct/model-q4_K_M.gguf" \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"

sifo model-verify-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"
```

For a fresh machine, one command resolves and pins the current Hugging Face revision, downloads the complete Stage 4 checkpoint, imports and verifies it in SQLite, converts to Q4_K_M, then stores the GGUF metadata and each quantized tensor separately in SQLite. Any temporary GGUF export is removed automatically:

```bash
python -m pip install -e '.[import,virtual-gguf]'
sifo model-setup-virtual-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3" \
  --download-dir "$HOME/models/OLMo3-1B-stage4-Instruct" \
  --llama-cpp-dir "$HOME/src/llama.cpp" \
  --quantize q4_K_M

sifo model-verify-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"
```

To reuse a specific downloaded revision, pass `--revision <40-character-commit-sha>`. If a verified SQLite checkpoint already exists, the command reuses it and skips the download. It never contacts or changes the installed Ollama service.

For an already imported checkpoint, rebuild only the virtual GGUF derivative with:

```bash
sifo model-build-virtual-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3" \
  --llama-cpp-dir "$HOME/src/llama.cpp" \
  --quantize q4_K_M

sifo model-verify-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"
```

## One-command Debian Testing setup

The dedicated setup script installs the Python extras, checks FUSE/Vulkan prerequisites, checks out a pinned llama.cpp revision, builds a separate Vulkan-enabled `llama-server` and `llama-quantize`, imports the selected OLMo 3 checkpoint into SQLite, converts it to Q4_K_M, and verifies the virtual GGUF. The build defaults to one job to reduce peak build memory.

```bash
bash scripts/setup-sqlite-virtual-olmo3.sh
```

Start the isolated SIFO server (it does not touch the stock Ollama daemon):

```bash
bash scripts/run-sqlite-virtual-olmo3.sh
```

Run a real generation test and require a reported Vulkan GPU layer offload:

```bash
bash scripts/smoke-sqlite-virtual-olmo3.sh
```

The setup script runs this smoke test automatically after importing and verifying the model. In another terminal, direct the Ollama CLI to SIFO:

```bash
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3
```

The setup script refuses to continue if the separate llama.cpp build cannot see a Vulkan device. Override paths with `SIFO_HOME`, `SIFO_MODEL_DB`, `LLAMA_CPP_DIR`, or the documented `SIFO_*` environment variables; the upstream llama.cpp commit is pinned and can be overridden with `SIFO_LLAMA_CPP_COMMIT`.

Install the optional read-only FUSE bridge. On Debian Testing, `fusepy` needs the FUSE 2 compatibility library while the mount helper is provided by FUSE 3:

```bash
sudo apt update
sudo apt install fuse3 libfuse2t64
sudo usermod -aG fuse "$USER"
python -m pip install -e '.[virtual-gguf]'
mkdir -p "$HOME/.local/share/sifo/mnt/olmo3"
sifo model-mount-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3" \
  --mountpoint "$HOME/.local/share/sifo/mnt/olmo3"
```

The mount exposes only `model.gguf` as a read-only file. Reads are served from SQLite byte ranges and verify the intersecting tensor-chunk checksums. To run inference directly against this virtual file without importing it into Ollama's blob store, use a separate llama.cpp `llama-server` binary (build it with Vulkan support if GPU execution is required):

```bash
sifo model-serve-gguf \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3" \
  --llama-server "$HOME/src/llama.cpp/build-vulkan/bin/llama-server" \
  --port 11435 \
  --ctx-size 2048 \
  --gpu-layers auto
```

The server exposes an OpenAI-compatible API at `http://127.0.0.1:11435/v1`. It verifies every SQLite tensor before launch, mounts the virtual file read-only, and unmounts it when the server exits. For Ollama CLI compatibility, start it with `--ollama-compat --model-name sifo-olmo3`; then use `OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3`. The shim implements model discovery, version/show, chat and generate endpoints, including streaming. It is an Ollama public-API compatibility shim backed by a separate llama.cpp process, **not** the stock Ollama daemon or a model in its default `ollama list`. The installed Ollama/Vulkan service is never changed by these commands.

## Current implementation status

- SQLite storage and bounded Safetensors ingestion primitives exist.
- A dedicated OLMo 3 Safetensors importer and CLI import/inspection commands have been added. They have not yet been run against the real pinned HF snapshot. The legacy `hf_olmo` importer and NumPy inference engine remain specific to the older `OLMoForCausalLM` checkpoint and are **not OLMo 3 compatible**.
- The existing Vulkan adapter currently accelerates tiled matrix multiplication only; attention, RoPE, KV cache and sampling are not a complete OLMo 3 Vulkan runtime.
- GGUF virtual-file code now parses GGUF v2/v3 metadata, stores individual GGML tensors in SQLite, rebuilds the header and exposes read-only FUSE access. The llama.cpp launcher and Ollama CLI public-API compatibility shim are implemented; CI tests use synthetic GGUF fixtures, not the real OLMo 3 quantized checkpoint.
- The OLMo 3 Safetensors importer has not yet been run against the real pinned HF snapshot. Real-checkpoint GGUF import, FUSE mmap behavior, actual Vulkan prompt-to-text generation, memory measurements, numerical parity and Hermes tool calling remain unverified.
- Do not claim the model runs until a real prompt produces verified output from the imported SQLite checkpoint on the target device.

## Uninstall SIFO completely

Run the installed shortcut:

```bash
sifo-uninstall
```

This is a **full uninstall by default**. It stops and removes only the isolated `sifo-ollama.service`, removes the SIFO command shortcuts, and deletes the complete SIFO installation directory, including the SQLite model database, downloaded model data, runtime, virtual environment, logs and local configuration. There is no database-preserving uninstall mode. The system Ollama service, its configuration, and all other Ollama models are left untouched. Run it as the installing user, without `sudo`.

## Safety and data boundaries

Model download/import, quantization, model creation in Ollama, and service integration require explicit operator action. Model weights and local databases never enter Git. Never silently substitute OLMo 2/OLMo 1B, a different OLMo 3 variant, GGUF, CPU inference, or another provider. Never alter the user's Ollama/Vulkan installation.

License: SIFO project AGPL-3.0-or-later. The checkpoint and third-party components retain their own licenses; verify the selected repository's license metadata before distribution.

## SQLite-Git Orchestration (new subsystem)

The repository now includes an approval-gated orchestration engine:
- OLMo/local Ollama can propose typed Git and read-only SQLite actions.
- SQLite persists repository registrations, plans, task states, results and audit events.
- Git operations are restricted to status, diff, log, branches, create-branch, stage and commit.
- SQLite inspection is read-only (table listing, schema inspection and bounded SELECT/CTE queries).
- Every Git mutation requires a separately invoked approval command. Model output is never executed as shell.

See [SQLite-Git Orchestration](docs/SQLITE-GIT-ORCHESTRATION.md). The included JSONL is a seed planner corpus, not a fine-tuned model. OLMo 3 fine-tuning, full OLMo 3 SQLite inference, Vulkan operator parity and end-to-end generation remain separate unfinished gates.


## Create the SIFO Ollama model

OLMo 3 Safetensors must not be assumed to load through Ollama's limited Safetensors architecture importer. SIFO therefore uses the OLMo 3 conversion support in a current `llama.cpp` checkout, exports the SQLite-canonical checkpoint to a temporary Safetensors folder, converts it to GGUF, quantizes it, then creates an Ollama model from GGUF.

On Debian Testing, the repository includes a one-command setup script. It creates isolated Python environments for SIFO and llama.cpp, builds only the llama.cpp CPU quantizer in a separate directory, reuses an already-imported SQLite checkpoint when present, and then uses the existing Ollama API. It never installs, restarts or reconfigures Ollama/Vulkan:

```bash
sudo apt install git cmake build-essential python3-venv
bash scripts/setup-ollama-olmo3.sh
```

Defaults can be overridden with `SIFO_MODEL_DB`, `SIFO_MODEL_DOWNLOAD_DIR`, `SIFO_MODEL_OUTPUT_DIR`, `SIFO_OLLAMA_MODEL_NAME`, `SIFO_QUANTIZE`, and `LLAMA_CPP_DIR`. If an output already exists, set `SIFO_OVERWRITE=1` deliberately.

For manual preparation, the converter/quantizer can also be built separately. These are conversion-only CPU tools; they do not alter the existing Ollama installation or its Vulkan configuration:

```bash
sudo apt install git cmake build-essential python3-venv
git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$HOME/src/llama.cpp"
cmake -S "$HOME/src/llama.cpp" -B "$HOME/src/llama.cpp/build" -DGGML_VULKAN=OFF
cmake --build "$HOME/src/llama.cpp/build" --target llama-quantize -j1
python3 -m venv "$HOME/src/llama.cpp/.venv-convert"
"$HOME/src/llama.cpp/.venv-convert/bin/pip" install -r "$HOME/src/llama.cpp/requirements/requirements-convert_hf_to_gguf.txt"
```

The CPU-only build above is sufficient for conversion tools. For the separate SIFO inference runner with Vulkan acceleration, build a second llama.cpp tree (this does not touch the installed Ollama service):

```bash
sudo apt install libvulkan-dev glslc
cmake -S "$HOME/src/llama.cpp" -B "$HOME/src/llama.cpp/build-vulkan" \
  -DGGML_VULKAN=ON -DCMAKE_BUILD_TYPE=Release
cmake --build "$HOME/src/llama.cpp/build-vulkan" \
  --target llama-server -j2
```

The converter environment and the source-to-GGUF step need more disk/RAM than the final inference target. The 2 GB RAM + 2 GB VRAM target applies to inference, not model conversion.

```bash
sifo model-setup-ollama-olmo3 \
  --llama-cpp-dir "$HOME/src/llama.cpp" \
  --quantize q4_K_M \
  --name sifo-sqlite-git-orchestrator
```

For a checkpoint already imported into SQLite:

```bash
sifo model-export-ollama-olmo3 \
  --create \
  --llama-cpp-dir "$HOME/src/llama.cpp" \
  --quantize q4_K_M \
  --name sifo-sqlite-git-orchestrator
```

The generated Ollama Modelfile installs the SIFO SQLite-Git system prompt and a conservative 2,048-token context. This is an interim compatibility route only: it creates a separate GGUF-backed Ollama model and therefore does not satisfy the final SQLite-only, no-persistent-GGUF architecture in ROADMAP.md. Do not treat it as completion of the SQLite-backed virtual GGUF integration.

After setup completes, use the model directly:

```bash
# Ordinary local chat
bash scripts/use-sifo-ollama.sh chat

# Ask it to plan actions for a Git repository (planning only)
bash scripts/use-sifo-ollama.sh plan /absolute/path/to/repository "Check status"

# Inspect the returned run ID, then explicitly approve it
bash scripts/use-sifo-ollama.sh show RUN_ID
bash scripts/use-sifo-ollama.sh approve RUN_ID
```

The wrapper uses the existing Ollama service and never starts, stops, installs or reconfigures Ollama/Vulkan. The model returns typed JSON plans; the SIFO runtime validates them and persists plans/results in SQLite. Git mutations remain approval-gated.

The active roadmap does not include training, LoRA, SFT, or adapter creation. The selected Stage 4 Instruct checkpoint is already pretrained. Work is focused on complete lossless SQLite extraction, a SQLite-backed virtual GGUF reader, the Ollama runner integration, and the persistent SQLite-Git agent loop. The native SIFO SQLite-to-Vulkan inference runtime remains a separate unfinished path.
