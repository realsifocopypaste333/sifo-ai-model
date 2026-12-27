# SIFO AI Model — Native SQLite-Git Inference

**SIFO is a universal pretrained-model conversion and native inference platform.** SQLite stores model tensors and runtime state; Git versions code, schemas, manifests and orchestration policies; SIFO's own CPU/Vulkan runtimes execute each supported model directly from SIFO storage. OLMo 3 Stage 4 is the first reference adapter, not the only supported model family.

> **Current status: native inference is under active implementation and is not yet chat-ready.**
> The previous release and llama.cpp-backed scripts are legacy. They are no longer the target architecture and must not be installed as the final SIFO runtime.

## Fixed project target

- First reference model: **OLMo 3 1B Baseline — Stage 4 Instruct SFT** from `ArchSpace-Collection/OLMo3-1B-stage4-instruct`. The platform must support additional pretrained model families through explicit SIFO architecture adapters; there is no mandatory default model.
- Architecture: `Olmo3ForCausalLM`, not legacy `hf_olmo`.
- Source checkpoint: BF16 Safetensors, pinned immutable Hugging Face revision, stored losslessly in SQLite.
- Attention: 3 sliding-window layers followed by 1 full-attention layer; 4,096-token SWA; original RoPE on SWA layers and YaRN only on full-attention layers.
- Primary hardware qualification target: 4 GB system RAM + 4 GB VRAM with Vulkan. This is an engineering target, not a claim of current qualification or a performance guarantee.
- Debian Testing / GNU/Linux first; FLOSS-first.
- Do not modify the user's existing Ollama service, configuration, Vulkan stack or models.

## Architecture

1. **SQLite tensor store:** complete model tensors, metadata, tokenizer, chat template, provenance and checksums. Tensor reads must be bounded and demand-driven.
2. **Git orchestration:** model manifests, source, schema migrations, policies, tools, tests and reproducible builds. Large weights/databases stay outside Git.
3. **SIFO native model runtime:** exact OLMo 3 graph, tokenizer, prefill/decode, KV cache, sampling and memory manager.
4. **SIFO Vulkan backend:** native kernels for every performance-critical operator, verified against a CPU reference and Transformers/PyTorch oracle.
5. **Tiered storage and smart memory:** optional 7-Zip cold archives, independently compressed/checksummed tensor chunks, SQLite-managed storage catalog, bounded adaptive RAM/VRAM caches and separate KV-cache budgeting. See [Tiered Storage and Memory](docs/TIERED-STORAGE-AND-MEMORY.md).
6. **SIFO API:** SIFO-owned OpenAI-compatible and Ollama-compatible HTTP endpoints. Ollama compatibility is a required drop-in client interface: the normal Ollama CLI can target SIFO through `OLLAMA_HOST`, while SIFO executes inference itself and never proxies to Ollama. See [Ollama compatibility contract](docs/OLLAMA-COMPATIBILITY.md).
7. **Agent orchestration:** persistent SQLite sessions, memory, task plans, permissioned tools, Git workflows, audit trail and approval gates.
8. **Native Intelligence:** bounded read-only repository inspection and deterministic intent parsing adapted from the completed SIFO Super Chat native-intelligence subsystem. See [docs/SIFO-NATIVE-INTELLIGENCE.md](docs/SIFO-NATIVE-INTELLIGENCE.md).

The universal import/Model IR/architecture-adapter contract is in [docs/UNIVERSAL-MODEL-FACTORY.md](docs/UNIVERSAL-MODEL-FACTORY.md). The native `.sifomodel` package and Ollama client bridge contract is in [docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md](docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md). OLMo 3 is the first adapter implementation target, not a hard-coded platform boundary. The authoritative product and engineering plan is in [ROADMAP.md](ROADMAP.md). The federated multi-SQLite/multi-Git architecture and Python auxiliary pretrained Model Council are specified in [docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md](docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md). The extensible, sandboxed skill/plugin contract is specified in [docs/SKILL-PLUGIN-SYSTEM.md](docs/SKILL-PLUGIN-SYSTEM.md).

## Debian quick start (recommended)

Supported first target: Debian 12/13 x86-64 with Python 3.11+, a C++17
compiler and SQLite. The basic CLI and native primitive tests run locally;
the complete OLMo 3 inference and Vulkan runtime are still experimental.

Clone the integration branch with its pinned upstream submodule:

```bash
git clone --branch idtech4-sifo-adaptation --recurse-submodules \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
bash scripts/install-debian-deps.sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev,import,inference]'
```

Compile and execute the clean-room C++17 runtime primitive tests:

```bash
bash scripts/build-native-debian.sh
```

Initialize and inspect the local SIFO orchestrator:

```bash
sifo init
sifo doctor
sifo db-check
sifo orch repo add "$PWD"
sifo orch repo inspect "$PWD"
```

For the complete Debian guide—including Vulkan driver checks, optional OLMo 3
checkpoint import, experimental generation, testing, data locations and
troubleshooting—read [docs/DEBIAN-INSTALL.md](docs/DEBIAN-INSTALL.md).

**Current scope:** the C++ memory-budget and bounded task-scheduler primitives
are compiled and tested in CI. They are not yet wired into SQLite tensor I/O,
the OLMo 3 graph or Vulkan command submission. Do not interpret the primitive
test or a successful checkpoint import as proof of production inference or
4 GB RAM / 4 GB VRAM qualification.

## id Tech 4 upstream build (optional)

The branch pins the official id Software Doom 3 source in
`third_party/idtech4`. It is the id Tech 4 family Doom 3 codebase, not the
Quake 4 source tree. The upstream build is legacy 32-bit code and uses Python
2.7/SCons 2.5.1; do not install those obsolete tools into Debian's system
Python. Use the reproducible Ubuntu 20.04 container workflow:

1. Open the repository's **Actions** tab.
2. Select **id Tech 4 maximum native build**.
3. Inspect the run for the branch commit.
4. Download the artifact only after all targets and SHA-256 checks pass.

The workflow targets the client, dedicated server, base game, D3XP, monolithic
runtime and demo. It is independent of the SIFO-native AI runtime. Exact build
status is shown by GitHub Actions; never assume a queued or failed run produced
binaries. See [docs/IDTECH4-PORTING.md](docs/IDTECH4-PORTING.md).

## Development setup

The lightweight base package is Python 3.11+ and does not install a heavyweight inference framework by default:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev,import]'
```

Install the optional reference oracle only in a development environment:

```bash
python -m pip install -e '.[reference]'
```

The reference extra contains PyTorch, Transformers (4.57.6 or newer, below 5) and Safetensors. It is used to compare SIFO's own operators with the official OLMo 3 implementation; it is not the final constrained-device runtime.

Vulkan prototyping dependencies:

```bash
python -m pip install -e '.[vulkan]'
```

## Import the official OLMo 3 checkpoint into native SQLite

Install the native import/runtime dependencies and run the revision-pinned setup:

```bash
python -m pip install -e '.[import,inference]'
sifo model-setup-native-olmo3
sifo model-info-olmo3
sifo model-verify-olmo3
```

The setup resolves the Hugging Face branch to an immutable 40-character commit SHA before downloading, retains the revision-scoped local snapshot, and imports BF16 Safetensors directly into `~/.local/share/sifo/models/olmo3-native.sqlite3`. Setup refuses to overwrite an existing model ID. The importer verifies the SQLite database, assets, tokenizer, tensor checksums, all 16 layers, exact native parameter shapes and BF16 weight types before promotion. No training, GGUF conversion, llama.cpp, FUSE mount or stock-Ollama model creation is involved.

## Portable SIFO model packages

The first streaming .sifomodel directory importer/exporter is implemented. It packages model metadata, tensor inventory and independently checksummed SQLite tensor shards; import verifies shard hashes, tensor metadata, chunk checksums and whole-tensor hashes before atomically promoting the staged model.

Export an imported model:

```bash
sifo model-export-sifo --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \\
  --model-id olmo3-1b-stage4-instruct --output ./olmo3-stage4.sifomodel
```

Import it into another SIFO store:

```bash
sifo model-import-sifo --db ~/.local/share/sifo/models/imported.sqlite3 \\
  --package ./olmo3-stage4.sifomodel
```

Use --replace only when intentionally replacing an existing model ID. Package checksums provide integrity verification, not publisher authenticity; signed package metadata remains future work.

The native Ollama protocol adapter is present as an injected-executor boundary. It does not proxy to Ollama or llama.cpp. It is not yet wired to a complete OLMo 3 graph, so it must not be advertised as a working chat server yet.

## SIFO-native Ollama-compatible server

Once the real OLMo 3 checkpoint is imported and the experimental native graph can run it, start SIFO's own Ollama-compatible API (this does not start or reconfigure the Ollama daemon):

```bash
python -m pip install -e '.[inference,vulkan]'
sifo ollama-native-serve --port 11435 --context-tokens 2048 --backend auto
```

In another terminal, point the official Ollama CLI at SIFO:

```bash
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
```

The bridge exposes the Ollama tags/show/chat/generate protocol subset and calls the SIFO native graph directly. Common sampling options are mapped; unsupported options are rejected. The current adapter returns a completed generation as one streamed content chunk, not token-by-token streaming. Existing Ollama services, models, ports and Vulkan settings are left untouched. The optional SIFO Vulkan backend accelerates dense matrix products through its own wgpu/Vulkan device; RoPE, attention softmax and KV bookkeeping remain on CPU. It is not yet a fully Vulkan-resident graph. This path remains experimental until real-checkpoint parity and hardware qualification are established.

## Experimental native CPU path

A first OLMo 3 CPU reference graph is now implemented for the selected decoder block: Q/K RMSNorm, default and YaRN RoPE, GQA causal attention, sliding-window KV ring buffers, post-attention/post-MLP RMSNorm residuals, SiLU-gated MLP, tiled output projection, and autoregressive sampling. Embedding rows and output-vocabulary tiles are read from SQLite on demand rather than loading the full embedding matrix.

The experimental command below uses the same native SQLite database default. It remains experimental until the full official checkpoint generates and passes all hardware gates:

```bash
sifo model-generate-olmo3 --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \\
  --model-id olmo3-1b-stage4-instruct --prompt "Explain SQLite-Git orchestration" \\
  --max-tokens 128 --context-tokens 2048 --backend auto
```

This is an initial native reference implementation. A dedicated CPU reference CI job now compares every hidden state and logits against the official Transformers Olmo3ForCausalLM implementation on a tiny four-layer OLMo 3 configuration. This validates graph operators using synthetic weights only; it is not evidence of generation from the full 1B checkpoint. The optional Vulkan backend accelerates dense matrix products only; performance qualification and production release remain unfinished. Do not treat this command as a production-qualified model yet.

## Current implementation status

- SQLite model storage, streaming Safetensors import primitives, and first .sifomodel package import/export implementation exist.
- Tiered-storage policy is specified: 7-Zip for cold archives only, independently addressable compressed tensor chunks for live reads, and SQLite-managed bounded RAM/VRAM cache policy. The complete archive pipeline and adaptive cache manager are not yet implemented.
- Federated multi-database/multi-repository coordination and the universal model factory are specified; the initial fail-closed adapter registry is implemented, but family-specific importers and native execution adapters remain incomplete.
- OLMo 3 checkpoint importer and strict model profile exist; the real pinned checkpoint still needs full source-to-SQLite validation.
- A native OLMo 3 parameter-name contract, byte-bounded tensor staging, and on-demand SQLite embedding/output row reads have been added.
- The first OLMo 3 CPU reference graph and experimental autoregressive generation command exist; they have not yet been parity-qualified on the real checkpoint.
- The old `OLMoEngine` supports the different original OLMo architecture and is **not** an OLMo 3 inference engine.
- Existing Vulkan code only demonstrates tiled matrix multiplication; it is **not** a complete OLMo 3 Vulkan backend.
- The Ollama protocol adapter has no upstream inference proxy and requires an injected SIFO-native executor; it is not yet connected to OLMo 3 generation.
- Full-checkpoint CPU parity and real prompt-to-text generation, full Vulkan graph operator parity, AMD target-hardware RSS/VRAM measurements and production packaging remain unfinished.

Do not describe this repository as inference-ready until a real prompt produces verified output through SIFO's own native SQLite-backed graph and the full acceptance gates pass.

## Legacy paths disabled

The prior llama.cpp/GGUF/FUSE/Ollama-backed bundle is retired. The offline and online installers, legacy runners, stock-Ollama helpers and LoRA specialization scripts now fail closed; the corresponding CLI commands are disabled. They do not modify existing model files, databases, Ollama, Vulkan or user data.

## Full uninstall of the old SIFO installation

If the legacy SIFO installation was partially installed, use the uninstall script as the installing user (never with `sudo`):

```bash
wget -O /tmp/sifo-uninstall.sh \
  https://raw.githubusercontent.com/realsifocopypaste333/sifo-ai-model/olmo3-1b-stage4-sft/packaging/uninstall.sh
chmod +x /tmp/sifo-uninstall.sh
/tmp/sifo-uninstall.sh
```

It removes the SIFO directory, its user service and shortcuts. It does not stop, uninstall, reconfigure or remove the system Ollama installation or its models.

## Licensing

The SIFO project is AGPL-3.0-or-later. The selected model checkpoint and every third-party dependency retain their own licenses; verify those licenses before redistribution.
