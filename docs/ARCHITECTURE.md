# Architecture — OLMo 3 1B Stage 4 Instruct, SQLite-first

## Source-of-truth split

- Git: source code, schema migrations, pinned OLMo 3 upstream revision, model manifest, import recipes, workflows, policies and skills.
- SQLite: canonical OLMo 3 tensor chunks, tensor metadata, quantization metadata, tokenizer/config/chat-template assets, checksums, import state, runtime state, events and audit records.
- Filesystem: user-selected Hugging Face staging directory, SQLite database files, bounded temporary artifacts and user workspaces.
- Ollama: existing optional user-managed service. It must not be installed, updated, restarted, patched or reconfigured by this project.

## Canonical model pipeline

`ArchSpace-Collection/OLMo3-1B-stage4-instruct` (pinned immutable HF revision) -> verified Safetensors importer -> SQLite tensor chunks + tokenizer/config/chat template -> OLMo 3-specific bounded loader -> Vulkan operator backend -> generation -> SIFO API -> Hermes Agent.

The selected checkpoint is the community-hosted OLMo 3 1B Baseline Stage 4 Instruct SFT artifact. It uses `Olmo3ForCausalLM`, BF16 Safetensors, a 65,536-token context capacity, 4,096-token sliding window, and repeating `[SWA, SWA, SWA, Full]` attention pattern. YaRN applies only to Full-Attention layers; SWA layers retain original RoPE. Preserve exact config and tokenizer assets.

## Import and storage

The dedicated `sifo.importers.olmo3_safetensors` importer validates the OLMo 3 model type/architecture and streams bounded Safetensors slices into SQLite. It is intentionally separate from the legacy `hf_olmo` importer. The CLI exposes `model-import-olmo3` and `model-info-olmo3`.

Importing is not inference. The current `OLMoEngine` is specific to the older OLMo 1 architecture and must never be used for this checkpoint. The new OLMo 3 runtime is a separate implementation and remains an acceptance gate.

## Execution

The target runtime must read verified chunks for the active layer into bounded host staging, execute the layer, and evict/reuse weights only after compute completion. Activations, attention scratch, KV cache, quantization workspace, SQLite page cache and Vulkan driver allocations need separate budgets.

The exact OLMo 3 graph must implement:
- embeddings and projections matching the pinned model config;
- the 3:1 sliding-window/full-attention schedule;
- 4,096-token local sliding-window masks;
- original RoPE on SWA layers and configured YaRN on Full-Attention layers only;
- exact normalization/MLP semantics;
- correct KV-cache layout and context accounting;
- the exact tokenizer and chat template.

## Vulkan backend boundary

The existing Vulkan prototype accelerates tiled matrix multiplication only. It is not complete OLMo 3 inference. A production backend must query the actual device and memory heaps, implement every required operator, bound staging/activations/KV cache, synchronize before buffer reuse, and compare operator outputs against a trusted reference. Explicit Vulkan requests must fail clearly if unavailable; never silently route the target path to CPU.

## Resource policy

Benchmark 4 GB system RAM + 2 GB discrete VRAM as the primary constrained profile and 2 GB RAM + 2 GB VRAM as stretch-only. UMA shares physical memory and must not be double-counted. BF16 source weights are not assumed to fit. Quantized derivatives require recorded provenance, calibration and quality measurements. Context length, batch size, concurrency and cache budgets must be conservative and measured on the actual device.

## Ollama and agent integration

SQLite is not an Ollama model format. Stock Ollama cannot be assumed to execute SQLite BLOB tensors or arbitrary Python runners. Keep Ollama untouched. A future standalone SIFO OpenAI-compatible service is the preferred boundary for Hermes Agent when it is backed by the SQLite/Vulkan runtime. Tool calling requires explicit parser/schema/permission/cancellation tests; an instruct chat template alone is not proof of tool-call compatibility.

## Failure behavior

Reject wrong model types, architecture mismatch, missing shards, mutable revisions, invalid tensor metadata, checksum mismatch, memory-budget overflow and unsupported operators. Never silently substitute OLMo 1, OLMo 2, another OLMo 3 variant, GGUF, another provider, or CPU inference for the required Vulkan target.
