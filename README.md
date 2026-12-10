# SIFO AI Model

**SQLite-first, Git-orchestrated local AI model runtime.**

SIFO's initial model target is the **already-trained AllenAI OLMo 1B** release. SIFO manages its source/checkpoint provenance and tokenizer, then ingests trained tensors into SQLite and executes them through bounded, out-of-core loading. The project does not make GGUF the canonical model format and does not require whole-model RAM/VRAM loading.

## Non-negotiable design goals

- Debian Testing / GNU/Linux first; Python 3.
- SQLite is the canonical local store for chunked model tensors and operational state.
- Git versions source, schemas, model manifests, pinned upstream revisions, workflows, policies, and skills. Large weights, databases, caches, and generated artifacts stay outside Git.
- Use the pretrained OLMo 1B checkpoint; do not initialize a replacement model from random weights as the default path.
- Read only active tensor chunks from SQLite; bounded RAM cache, bounded VRAM staging, layer-at-a-time execution, optional prefetch and eviction.
- Do not require GGUF conversion or conventional whole-model loading.
- Existing Ollama Vulkan installation is user-managed and must never be reinstalled, rebuilt, or reconfigured by SIFO.
- Minimum design target: 2 GB RAM + 2 GB VRAM/UMA. This is a benchmark target, not a guarantee; quantization, short context, batch 1, and KV-cache budgeting are necessary.
- FLOSS-first, no hidden downloads or telemetry.

## Model source

- Checkpoint/tokenizer: https://huggingface.co/allenai/OLMo-1B
- Source: https://github.com/allenai/OLMo
- Core implementation: https://github.com/allenai/OLMo-core

Pin the exact upstream revision and verify licenses and checksums before importing. Preserve source/checkpoint provenance in the SQLite model manifest and Git metadata.

## Architecture

1. **SQLite tensor store** — tensor metadata, quantization metadata, checksummed BLOB chunks, tokenizer assets, import jobs.
2. **Out-of-core loader** — chunk reads, bounded LRU cache, layer-aware staging, prefetch and eviction.
3. **Inference runtime** — executes active layer tensors without loading the entire model; activations and KV cache have separate budgets.
4. **Git orchestration** — versions code, manifests, schemas, workflows, policies, and skills.
5. **Compute backend** — explicit backend adapter. SQLite is storage, not compute; a real tensor runtime is required.
6. **Resource manager** — measures RAM and GPU/UMA, limits cache/staging/context, and reports actual memory/latency.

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

## Safety and data boundaries

Model selection/download and quantization require explicit configuration. Checkpoint databases and generated runtime files are excluded from Git. Never silently fall back to GGUF, download weights, or alter Ollama/Vulkan. See [SECURITY.md](SECURITY.md).

License: SIFO project AGPL-3.0-or-later. OLMo and third-party components retain their own licenses.
