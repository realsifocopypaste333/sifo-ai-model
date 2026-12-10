# SIFO Roadmap — OLMo 3 1B Stage 4 Instruct SFT

## Primary target

- Hugging Face: `ArchSpace-Collection/OLMo3-1B-stage4-instruct`.
- Variant: OLMo 3 1B Baseline — Stage 4 Instruct SFT.
- Architecture: `Olmo3ForCausalLM`, BF16 Safetensors, official Transformers implementation, no remote code for this baseline checkpoint.
- Context capacity 65,536; training sequence 32,768; sliding window 4,096; attention schedule `[SWA, SWA, SWA, Full]`; vocabulary 100,278 real tokens.
- Stage 3/4 YaRN applies only to Full-Attention layers. SWA layers keep original RoPE and the 4,096-token local window.
- Pin an immutable 40-character HF revision before importing. Do not commit weights.
- Older `allenai/OLMo-1B` code is legacy only. Do not pass OLMo 3 tensors through the legacy importer or engine.

## Non-negotiable constraints

- SQLite is the canonical tensor/checkpoint store; Git versions code, schemas, migrations, manifests, workflows, policies and skills.
- Keep model weights, local SQLite databases, caches and generated artifacts outside Git.
- Preserve exact model/tokenizer/chat-template provenance and checksums.
- Existing Ollama Vulkan installation is user-managed: never install, update, rebuild, restart, patch or reconfigure it.
- User requires Vulkan as the target compute backend. Do not silently switch the intended runtime to CPU. A CPU/reference implementation may be used only as a correctness oracle when explicitly requested, never as a replacement for the Vulkan target.
- Minimum constrained-device test target: 2 GB RAM + 2 GB discrete VRAM; 4 GB system RAM is preferred. UMA is one shared physical pool. UMA is one shared physical pool. These are targets, not guarantees.
- No hidden downloads, telemetry, destructive actions or model substitutions.

## Phase 0 — Model identity and reproducibility

- [x] Select OLMo 3 1B Stage 4 Instruct SFT as the sole primary checkpoint.
- [ ] Resolve and pin the exact HF commit SHA.
- [ ] Verify repository license, config, architecture, Safetensors index/shards, tokenizer and chat template.
- [ ] Record model card facts and SHA256SUMS/checkpoint hashes in a manifest.
- [ ] Verify the HF model-card loading snippet against the exact repository ID; it currently shows a different ID in its code block.
- [ ] Record the checkpoint provenance and any community repackaging relationship without calling it an official AllenAI-hosted artifact.

## Phase 1 — OLMo 3 SQLite ingestion

- [x] Retain the SQLite tensor store, chunk checksums and compressed BLOB storage.
- [x] Add a dedicated OLMo 3 importer and CLI import/inspection commands validating `model_type=olmo3`, `Olmo3ForCausalLM`, and immutable revision format (automated tests and real pinned-snapshot import still pending).
- [ ] Import all tokenizer, tokenizer_config, special token, chat-template, generation config and model config assets.
- [ ] Persist model config, attention schedule, sliding-window size, RoPE/YaRN parameters, dtype and source provenance.
- [ ] Stream Safetensors in bounded slices; never materialize the whole checkpoint in RAM.
- [ ] Add resumable import journal, per-shard verification and whole-model integrity verification.
- [ ] Add safe, optional block quantization with calibration/error measurements; preserve BF16 source as the canonical imported representation unless a quantized derivative is explicitly requested.
- [ ] Add migration and compatibility tests. Do not reuse OLMo 1B-specific tensor-name assumptions.

## Phase 2 — Correct OLMo 3 runtime

- [ ] Implement a model-specific checkpoint adapter for OLMo 3 config and tensor naming.
- [ ] Implement OLMo 3 embeddings, projections, normalization and MLP exactly as in the pinned reference implementation.
- [ ] Implement the repeating `[SWA, SWA, SWA, Full]` attention schedule and per-layer sliding-window mask.
- [ ] Implement RoPE for SWA layers and YaRN only for Full-Attention layers, using exact config values.
- [ ] Implement KV-cache allocation/eviction that respects 4,096-token local windows and full-attention cache semantics.
- [ ] Apply the exact tokenizer and chat template with role/turn termination semantics.
- [ ] Implement batch-1 generation, cancellation, sampling and bounded context.
- [ ] Compare logits and generated tokens with the pinned official Transformers reference on deterministic test prompts.
- [ ] Never label inference complete until a prompt sent to the SQLite model produces verified non-placeholder text.

## Phase 3 — Vulkan runtime and memory budget

- [ ] Keep Vulkan mandatory for the target execution path; explicit Vulkan failure must fail clearly, never silently fall back to CPU.
- [ ] Query actual Vulkan device, heaps, extensions and memory budget; do not assume the first adapter is the right GPU.
- [ ] Implement bounded host staging, device buffers, synchronization, fences and safe buffer reuse.
- [ ] Implement and validate each operator required by OLMo 3; current tiled matmul alone is insufficient.
- [ ] Compare Vulkan operator outputs against the reference implementation within defined tolerances.
- [ ] Account for weights, activations, attention scratch, KV cache, allocator/driver overhead and SQLite/OS page cache.
- [ ] Enforce batch 1 and a conservative configurable context on constrained devices.
- [ ] Measure peak RSS, GPU heap use, latency and tokens/second on actual hardware.
- [ ] Report when 4 GB RAM + 2 GB VRAM or the 2 GB stretch profile cannot fit; do not claim a guaranteed fit.

## Phase 4 — Git and SQLite orchestration

- [x] Add SQLite-backed orchestration state for registered repositories, plans, tasks, results and audit events.
- [x] Add typed, allowlisted Git actions and read-only SQLite inspection actions; model output cannot execute shell.
- [x] Add explicit approval gate for Git mutations and versioned workflow/policy definitions.
- [ ] Expand the seed planner corpus into reviewed training and held-out evaluation datasets.
- [ ] Fine-tune OLMo 3 with a pinned, reproducible recipe and evaluate tool-plan accuracy/safety.
- [ ] Version model manifests, immutable source revisions, conversion/quantization recipes and schema migrations.
- [ ] Atomic import state transitions, rollback, resume and audit records.
- [ ] Keep large binary weights and runtime databases outside Git.
- [ ] Provide deterministic CLI operations for resolve, download, verify, import, inspect and generation.

## Phase 5 — SIFO API and Hermes Agent

- [ ] Implement a separate SIFO OpenAI-compatible endpoint; do not hijack Ollama port 11434.
- [ ] Support chat messages, tokenizer chat template, streaming, cancellation, request admission and structured errors.
- [ ] Add Hermes Agent adapter with tool-call parsing, JSON schema validation, allowlisted tools, permission scopes, timeout, cancellation and audit log.
- [ ] Verify tool-call selection and arguments against a deterministic tool suite; a chat template alone does not prove reliable tool calling.
- [ ] Test multi-turn chat and context accounting at the actual selected context length.

## Phase 6 — Ollama integration boundary

- [x] Keep the pipeline separate from the user's installed Ollama/Vulkan service; no service, environment or Vulkan configuration changes are made.
- [x] Add a SQLite-canonical export path: temporary Safetensors staging, OLMo 3 GGUF conversion through llama.cpp, Q4_K_M/Q8_0 quantization, and Ollama GGUF model creation.
- [x] Add a SIFO SQLite-Git system profile to the generated Modelfile and a post-create /api/chat smoke test that requires a valid typed status action.
- [ ] Run the full conversion against the pinned source checkpoint and verify the exact installed Ollama build loads it.
- [ ] Run the prompt smoke test on the user's target machine and inspect ollama ps; this is not yet proof of Vulkan execution.
- [ ] Keep SQLite as canonical; record source revision and quantization settings for every exported derivative.
- [ ] Do not claim stock Ollama can load SQLite BLOBs or arbitrary Python runners.
- [ ] Prefer SIFO's separate OpenAI-compatible endpoint for Hermes if the SQLite/Vulkan runtime is the inference engine. A direct Ollama path is a separate backend and must be tested.

## Phase 7 — Validation and hardening

- [ ] Offline unit/integration tests for importer, SQLite integrity, config parsing, tokenizer, chat template, attention masks and cache behavior.
- [ ] Numerical parity against official Transformers.
- [ ] Vulkan compilation and target-device operator parity.
- [ ] Prompt-to-text end-to-end generation from SQLite.
- [ ] Hermes tool-call integration tests.
- [ ] Benchmark the 2 GB RAM + 2 GB discrete VRAM minimum target; 4 GB system RAM is preferred. Include UMA as shared memory.
- [ ] Security review, Debian Testing packaging and reproducible operation docs.

## Acceptance gates

A downloaded or imported model is not an inference-ready model. A compiled shader is not a validated Vulkan runtime. An OpenAI-compatible route is not a working agent. Each phase requires implementation and its own verification. Do not silently use the old OLMo engine, another model, or CPU fallback to make a command appear successful.
