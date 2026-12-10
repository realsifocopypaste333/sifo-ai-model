# Architecture — SQLite-first out-of-core model

## Source-of-truth split

- Git: source code, schema migrations, pinned upstream OLMo source revision, model manifests, import recipes, workflows, policies, and skills.
- SQLite: canonical model tensor chunks, tensor metadata, quantization metadata, import state, checksums, runtime state, events, and audit records.
- Filesystem: source checkpoint staging, user workspaces, SQLite database files, and bounded temporary artifacts.
- Ollama: existing optional user-managed service; never modified automatically and not required by the SQLite-native path.

## Model pipeline

Already-trained OLMo 1B checkpoint + tokenizer/config -> verified importer -> optional block quantization -> SQLite tensor chunks -> bounded layer loader -> compute backend -> generation.

Do not use random initialization as the default. Do not require GGUF. Do not load the entire checkpoint into RAM/VRAM.

## Execution

The runtime streams tensor chunks for the active layer into a bounded staging area, executes that layer, then evicts its weights when safe. Activations and KV cache are managed separately. Prefetch is conditional on measured memory headroom. Disk-backed storage reduces resident weight memory but does not eliminate memory required by activations, temporary tensors, KV cache, or the compute backend.

## Resource policy

Target 2 GB RAM + 2 GB VRAM/UMA through quantization, batch size 1, constrained context, bounded cache/staging, and KV-cache controls. UMA is shared memory and must not be double-counted. Compatibility is established only by measured end-to-end tests.

## Backend boundary

SQLite stores tensors; it does not compute them. A chunk-aware PyTorch reference adapter can establish correctness. Vulkan support requires a compatible compute backend and explicit operator coverage. Ollama does not directly consume SQLite BLOB tensors; SIFO must not pretend otherwise or silently export GGUF.

## Failure behavior

Imports are resumable and checksum-verified. Runtime has bounded queues, cancellation, timeouts, and structured errors. If the configured memory/backend cannot execute a model, fail clearly and report measured limits.


## Vulkan compute backend

The Vulkan backend is an optional compute adapter behind the same bounded layer-loader interface. SQLite remains the canonical weight store. The runtime reads verified chunks into bounded host staging, uploads only active tiles/layers into reusable Vulkan buffers, dispatches operators, and reuses allocations only after GPU completion synchronization. Device/queue/memory selection must query actual capabilities; no hard-coded first GPU, queue family 0, or memory type 0. See [Hybrid Vulkan–SQLite runtime design](VULKAN-SQLITE-RUNTIME.md) for memory ownership, synchronization, shader requirements, KV-cache estimates, and acceptance tests.


## Proposed runtime module boundaries

The Vulkan implementation is split into device discovery, resources/staging, pipeline/synchronization, and kernels under `sifo.backends.vulkan`. SQLite chunk loading and bounded LRU belong to `sifo.runtime.layer_loader`; the pinned OLMo graph and KV cache belong to `sifo.runtime.olmo`; tokenization and sampling belong to `sifo.runtime.generation`. These are planned boundaries, not existing completed modules. The four-file prototype is a design sketch only; see the review in [Vulkan–SQLite runtime design](VULKAN-SQLITE-RUNTIME.md).


## Ollama and client integration boundary

SIFO's SQLite/Vulkan inference engine is independent of Ollama. The preferred integration is a separate OpenAI-compatible HTTP service; stock Ollama Modelfile `ADAPTER` is not an executable backend hook. A native Ollama fork is a separate optional project. See [Ollama integration](OLLAMA-INTEGRATION.md).
