> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

# Architecture — OLMo 3 1B Stage 4 Instruct, SQLite-first

> **Mandatory inference backend policy:** Prefer a compatible physical Vulkan GPU. If none exists, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). This is the required runtime fallback, not CPU inference. If software Vulkan is unavailable or cannot safely admit/execute the workload, fail closed with a clear diagnostic. CPU model arithmetic is forbidden in every case; CPU may perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, API handling, and independent reference tests.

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

The runtime reads verified SQLite chunks into bounded host-RAM staging, uploads them to Vulkan, and executes model arithmetic through a DeviceTensor-chained Vulkan graph. The verified OLMo 3 software-Vulkan path keeps hidden activations, Q/K/V, attention intermediates, residual/MLP intermediates, the KV ring cache, final hidden states, logits, and sampling device-resident across dependent operators. Model weights are retained in a bounded Vulkan resident cache when safe, or streamed from SQLite in bounded tiles. Host work remains limited to I/O, staging, tokenization, control flow and API handling. Activations, attention scratch, KV cache, quantization workspace, SQLite page cache and Vulkan driver allocations require separate budgets.

The exact OLMo 3 graph must implement:
- embeddings and projections matching the pinned model config;
- the 3:1 sliding-window/full-attention schedule;
- 4,096-token local sliding-window masks;
- original RoPE on SWA layers and configured YaRN on Full-Attention layers only;
- exact normalization/MLP semantics;
- correct KV-cache layout and context accounting;
- the exact tokenizer and chat template.

## Vulkan backend boundary

The Vulkan backend is mandatory on every machine. Prefer a compatible physical Vulkan GPU; when none is available, use Mesa Lavapipe/llvmpipe software Vulkan. Never use CPU for model arithmetic. The current DeviceTensor-chained OLMo 3 graph and full pinned-checkpoint software-Vulkan parity are documented as implemented for P4/P5/P6-SOFTWARE in `VULKAN-SHADER-SPEC.md`. These results do not qualify a physical GPU or establish Vulkan-max performance. Physical-device qualification and performance acceptance remain separate gates. Missing operators, unsafe memory admission, allocation failures or Vulkan runtime errors must fail closed. The CPU graph is a correctness oracle only. Explicit Vulkan requests must fail clearly if no safe Vulkan adapter is available.

## Resource policy

Benchmark 4 GB system RAM + 2 GB discrete VRAM as the primary constrained profile and 2 GB RAM + 2 GB VRAM as stretch-only. UMA shares physical memory and must not be double-counted. BF16 source weights are not assumed to fit. Quantized derivatives require recorded provenance, calibration and quality measurements. Context length, batch size, concurrency and cache budgets must be conservative and measured on the actual device.

## Ollama and agent integration

## Current implementation status

The OLMo 3 reference graph uses a DeviceTensor-chained Vulkan execution path. Device-resident state includes intermediate activations, Q/K/V, attention and MLP intermediates, the KV ring cache, final hidden states, logits and sampling state. Weights are cached on Vulkan only when admitted by the memory budget; otherwise they are streamed in bounded tiles from SQLite. P4/P5/P6-SOFTWARE and pinned-checkpoint Mesa Vulkan parity are recorded as verified in the shader specification. Physical-GPU qualification and Vulkan-max performance acceptance remain NOT_RUN. Do not conflate software-Vulkan verification with physical-GPU qualification.

SQLite is not an Ollama model format. Stock Ollama cannot be assumed to execute SQLite BLOB tensors or arbitrary Python runners. Keep Ollama untouched. A future standalone SIFO OpenAI-compatible service is the preferred boundary for Hermes Agent when it is backed by the SQLite/Vulkan runtime. Tool calling requires explicit parser/schema/permission/cancellation tests; an instruct chat template alone is not proof of tool-call compatibility.

## Failure behavior

Reject wrong model types, architecture mismatch, missing shards, mutable revisions, invalid tensor metadata, checksum mismatch, memory-budget overflow and unsupported operators. Never silently substitute OLMo 1, OLMo 2, another OLMo 3 variant, GGUF, another provider, or CPU inference for the required Vulkan target.
