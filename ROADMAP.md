# SIFO Roadmap

## Principles

- User-defined SQLite + Git architecture, not conventional whole-model GGUF serving.
- SQLite is the canonical model/tensor store; Git versions code, schemas, manifests, workflows, policies, and skills.
- Initial model: already-trained AllenAI OLMo 1B checkpoint and its tokenizer/configuration.
- Load only active tensor chunks; bounded RAM cache, bounded VRAM staging, layer-at-a-time execution, prefetch/eviction.
- No mandatory GGUF conversion and no random-weight replacement model as the default.
- Existing Ollama Vulkan installation is user-managed and must remain untouched.
- Memory profiles are measured separately: 4 GB system RAM + 2 GB discrete VRAM is the primary constrained benchmark; 2 GB RAM + 2 GB VRAM is a separate stretch profile. UMA shares physical memory and is not counted as two independent pools. None is a guaranteed fit. Quantization, context/KV-cache limits, and measured resource budgets are required.
- No hidden downloads, telemetry, or destructive actions.

## Phase 0 — Correct model foundation

- [x] Keep the existing clean Python/CLI foundation.
- [x] Set the model target to pretrained OLMo 1B, not OLMo 3 7B and not a from-scratch model.
- [ ] Pin official OLMo source and checkpoint revisions; record license and provenance.
- [ ] Define SQLite tensor schema, chunk format, quantization metadata, checksums, and migrations.
- [x] Implement incremental Safetensors checkpoint-to-SQLite ingestion using bounded tensor slices (per-tensor commits; persisted job resume remains pending).
- [ ] Exclude model databases, checkpoints, caches, and generated artifacts from Git.

## Phase 1 — SQLite out-of-core storage

- [x] Tensor catalog and per-layer tensor metadata (SQLite metadata accessors and checkpoint layer listing are available).
- [ ] Bounded-size tensor chunks with checksums and optional compression.
- [ ] Resumable transactional importer and integrity verification.
- [ ] Lossless reconstruction tests and quantized error tests.
- [ ] Bounded LRU cache, metrics, and predictable eviction.\n- [ ] Keep SQLite chunk BLOBs canonical; do not require a parallel mmap `.data` store. Account for SQLite/OS page cache and decompression/conversion copies in memory measurements.\n- [ ] Validate tensor shape metadata with JSON and strict size bounds; never use `eval` for tensor metadata.

## Phase 2 — Real inference runtime

- [x] SQLite OLMo checkpoint adapter reads imported config/tokenizer and exposes per-layer tensor streams; transformer execution remains pending.
- [ ] Layer-at-a-time tensor execution (checkpoint exposes bounded chunk streams; operator execution remains pending).
- [x] Implement conservative host/device/UMA admission planner and KV-cache estimator (hardware Vulkan measurements are injected; real Vulkan discovery remains pending).
- [ ] Optional prefetch with backpressure and cancellation.
- [x] NumPy FP32 reference generation path and optional wgpu-native Vulkan tiled matmul dispatch are implemented; target-device parity, resource-budget queries, and full GPU layer residency remain pending.
- [ ] Vulkan backend modules: device discovery, resource manager, staging ring, pipeline/descriptor management, kernels, and explicit cleanup.
- [ ] Reusable device-local buffers, transfer/compute barriers, fences or timeline semaphores, and safe buffer reuse.
- [ ] Optional PyVulkan dependency and reproducible GLSL-to-SPIR-V build; keep CPU/import path independent of Vulkan.
- [x] Runtime-dimension 16x16 WGSL matmul kernel compiled by wgpu-native for Vulkan; shader/device execution and operator-by-operator parity validation remain pending.
- [x] Add dimension-aware matmul scratch estimator with dtype/workspace/double-buffer accounting (planner only; no shader dispatch).
- [x] Implement initial conservative memory admission and UMA sharing policy; [ ] integrate queried Vulkan heaps, staging allocations, driver overhead, and allocator feedback.\n- [ ] Reuse allocations safely with explicit completion synchronization; never assume buffer destruction/reuse is safe immediately after queue submission.\n- [ ] Benchmark distinct 4 GB RAM + 2 GB discrete-VRAM, 2 GB RAM stretch, and UMA profiles; record peak RSS, page-cache effects, device heap use, latency, and tokens/second.
- [ ] No mandatory GGUF or whole-model loading.

## Phase 3 — Git orchestration

- [ ] Versioned model manifests, upstream revisions, workflows, policies, and skills.
- [ ] Safe import/conversion provenance and reproducible operations.
- [ ] Atomic schema migrations, rollback, and audit trail.
- [ ] Keep large binary weights and runtime databases outside Git.

## Phase 4 — Deterministic local coding engine

- [ ] Python AST inspection, Ruff, pytest, and LSP diagnostics.
- [ ] C/C++ (clangd), Rust (rust-analyzer), Go (gopls) adapters.
- [ ] Rule engine and bounded repair proposals.
- [ ] Verify every repair with tests; no model token required for deterministic checks.

## Phase 5 — Existing services and agent adapters

- [ ] Read-only Ollama detection/status; no install or Vulkan configuration changes.
- [ ] Optional read-only bridge to existing Ollama service, separate from SQLite-native execution.
- [ ] SIFO standalone OpenAI-compatible HTTP service on a separate port; do not hijack Ollama's 11434.\n- [ ] Validate HTTP request schemas, streaming/cancellation, runtime lifecycle, concurrency admission, sanitized errors, and model readiness before exposing the service.
- [ ] Optional Ollama HTTP API-compatible routes for clients; document that this does not register SIFO as a stock Ollama model backend.
- [ ] Native Ollama fork/backend integration only if explicitly requested; first pin upstream and prove a real supported integration boundary. A JSON-lines Python script and Modelfile `ADAPTER` are not a backend. Isolate it from the user's installed Ollama/Vulkan setup.
- [ ] Hermes Agent tool-call bridge with permission scopes, timeouts, cancellation, and audit.

## Phase 6 — Benchmarks and hardening

- [ ] End-to-end generation from SQLite-resident OLMo 1B.
- [ ] Measure peak RSS, VRAM/UMA, I/O, latency, tokens/s, and output quality.
- [ ] Test 2 GB RAM + 2 GB VRAM/UMA constraints honestly on real hardware.
- [ ] Compare SQLite/Vulkan against a comparable Ollama/llama.cpp configuration; make no speed or memory superiority claim without measurements.
- [ ] Offline tests, security review, reproducible Debian Testing packaging.

## Acceptance gates

A feature is complete only after its implementation and tests pass. Never claim out-of-core support based only on storing BLOBs: the real inference runtime must consume the SQLite chunks and demonstrate bounded memory.

## Inference implementation note

The CPU autoregressive engine and optional Vulkan matrix-multiplication backend
are implemented in `src/sifo/runtime/olmo_engine.py` and
`src/sifo/runtime/vulkan_backend.py`. The Vulkan kernel is WGSL compiled by
wgpu-native for Vulkan (not a hand-written SPIR-V binary). Full transformer
operators currently execute in a hybrid CPU/Vulkan path; attention softmax,
RoPE, KV cache, and sampling remain host-side. See
`docs/OLMO-INFERENCE.md`. Do not mark inference validated until generation
is compared against the pinned official OLMo implementation on the imported
checkpoint and the target Vulkan device.
