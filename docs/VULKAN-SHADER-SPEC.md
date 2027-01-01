# Vulkan shader specification

> **Mandatory inference backend policy:** Prefer a compatible physical Vulkan compute GPU whenever one is available. Only when no compatible physical Vulkan GPU exists, select Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan remains the compute API in both cases. Never silently switch model arithmetic to ordinary CPU execution, OpenGL, SwiftShader, or another backend. If Mesa Vulkan is unavailable or any mandatory Vulkan operator, allocation, shader, dispatch, or device operation fails, stop with a clear diagnostic. CPU remains permitted for SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and independent CPU-reference tests.

## Current implementation scope

The current SIFO runtime uses **wgpu + WGSL on Vulkan** for dense matrix
multiplication, batch-one matrix-vector projection, RMSNorm, SiLU, residual and
other elementwise operations, RoPE, grouped-query causal attention, and token
sampling. The default weight path keeps source BF16 words lossless and decodes
them in the projection shader. Persistent weight caching, bounded GPU tile
streaming, reusable scratch buffers, device-limit checks, per-operator dispatch
telemetry, and CPU-reference comparisons are implemented.

The native OLMo 3 device path uses a DeviceTensor-chained Vulkan graph.
Hidden activations, Q/K/V, attention intermediates, residual/MLP intermediates,
the KV ring cache, final hidden states, logits, and sampling remain device
resident across their dependent operators. The graph reads embeddings and
bounded projection-weight tiles from SQLite/host memory, uploads those bounded
inputs, and performs GPU-to-GPU copies for projection shards and KV updates.
The selected scalar token ID is the normal generation readback boundary.
Weights may be cached when the safe device budget admits them; otherwise they
are streamed in bounded tiles without changing the Vulkan compute backend.
CPU remains responsible for SQLite/checkpoint I/O, bounded host staging,
embedding-row retrieval, tokenizer work, random-number generation, and HTTP/
control flow. P6-SOFTWARE validates the full pinned checkpoint and CPU-reference
parity on Mesa Vulkan. Physical-GPU qualification and physical-hardware
performance acceptance remain separate and NOT_RUN. The runtime compiles WGSL
through wgpu rather than shipping a separately maintained GLSL/SPIR-V shader
bundle.

Every kernel must declare bindings, scalar parameters, tensor layout/dtype, alignment, push constants, workgroup dimensions and required device features. Runtime dimensions and bounds checks are mandatory. Check dispatch dimensions against queried device limits.

Initial operator contracts: matmul A[M,K] x B[K,N] -> C[M,N]; residual/add with explicit broadcast rules; normalization with exact checkpoint epsilon; attention with positions, causal mask, KV layout, head mapping and context bounds.

Query device features/extensions and support capability-based paths. Compile GLSL reproducibly to SPIR-V, record compiler version/source hash, validate SPIR-V, and compare against CPU reference. Never assume device 0, queue family 0, or optional features.

## Runtime GPU memory admission, resident cache, and tile streaming

The native OLMo 3 launcher defaults to Vulkan. Adapter selection prefers a
compatible physical Vulkan GPU; only when none is available does it select
Mesa Lavapipe/llvmpipe. Other software adapters are rejected.

### GPU memory admission (no fixed VRAM minimum)

- There is no fixed 2 GiB or other minimum dedicated-VRAM requirement. A physical GPU is eligible when it exposes a working Vulkan compute adapter and the active Vulkan working set can be safely allocated.
- Admission is based on live device-memory information when available, bounded Vulkan buffers, runtime reserves, and actual allocation results. The full model does not need to fit in VRAM; model tensors may be streamed from SQLite through bounded host-RAM staging into reusable Vulkan buffers.
- Integrated/UMA GPUs share host memory. Their budget is derived from measured available system memory with a conservative shared-memory cap; the cap is not a minimum requirement.

### Live allocation budget

On supported Linux NVIDIA/AMD hardware, the runtime matches the selected Vulkan
adapter to \`nvidia-smi\` or DRM memory counters. It records total and currently-free memory when the driver exposes reliable counters. Allocation budgets are derived from the live free-memory snapshot; when no reliable counter is available, the runtime uses a conservative bounded host-RAM staging budget and relies on actual Vulkan allocations as the final authority.
Unknown or ambiguous adapters fail closed instead of borrowing another GPU's
memory numbers.

- Dedicated GPU: start from currently free VRAM, reserve 5% for concurrent
  driver/desktop activity (bounded to 32–128 MiB), and never allocate beyond
  the remaining safe budget.
- UMA: use at most 50% of currently available shared memory and no more than
  2 GiB, with a separate runtime reserve.
- The default persistent weight-cache ceiling is 75% of the safe allocation
  budget. The remaining 25% is reserved for active input/weight/output tiles,
  staging, and transient compute buffers. \`SIFO_VULKAN_WEIGHT_CACHE_MIB\` can
  explicitly lower the cache; it cannot raise it above the safe 75% ceiling.
- The default storage-binding ceiling is 128 MiB, further limited by Vulkan/
  WebGPU device limits and by one-sixteenth of the current safe allocation
  budget. Upload tiles therefore shrink automatically when free VRAM shrinks.
  \`SIFO_VULKAN_MAX_BINDING_MIB\` can explicitly lower this ceiling.

A memory counter is a startup snapshot, not a reservation against other GPU
processes. Every Vulkan buffer still has to allocate successfully. If persistent
weight allocation or scratch pressure makes a resident cache unsafe, the runtime
releases the affected model's cached weights and retries that matrix using the
reusable streaming buffer. This retry keeps matrix computation on Vulkan; it
changes only the weight-residency strategy. It does not overcommit VRAM.

### Mandatory physical-first Vulkan selection and Mesa software fallback

- In explicitly forced \`vulkan\` mode (the default), the runtime does not reject
  a model merely because its complete projection + vocabulary weight set exceeds
  the resident cache. It uploads bounded tiles from the SQLite/host-memory path
  into reusable Vulkan buffers and dispatches the projection on the GPU.
- If the full working set fits the safe cache, weights are retained in VRAM to
  avoid repeated transfers. If it does not fit, weights are streamed by tile.
- If a live allocation fails after startup, the runtime demotes persistent
  weights and retries via tile streaming. If even one active tile cannot be
  allocated, forced mode returns a clear Vulkan error; it never silently runs
  the matrix on CPU.
- `auto` mode must select a compatible physical Vulkan GPU first. Only if no compatible physical Vulkan GPU exists may it select Mesa Lavapipe/llvmpipe. It must not choose ordinary CPU arithmetic because full weight residency does not fit or a benchmark is unfavorable; use bounded Vulkan tile streaming or return an explicit Vulkan admission/dispatch error.
- \`SIFO_REQUIRE_VULKAN=1\` makes a Vulkan request fail closed when hardware,
  memory admission, shader initialization, or dispatch validation fails.

These rules cover the Vulkan projection and non-projection compute
pipelines used by the native OLMo graph. Supported transformer arithmetic is
dispatched to Vulkan; a missing shader or dispatch failure is an error, not
permission to run that operator on ordinary CPU. SQLite reads, embedding-row
retrieval, bounded host staging, tokenization, and HTTP orchestration remain
host work. Activations and KV state are chained on the device; weight tiles
may still require SQLite reads and uploads when they are not admitted to the
persistent cache.

## End-to-end OLMo 3 GPU-resident execution gate

Implementation status (2026-12-30): the DeviceTensor OLMo 3 graph, resident KV/GQA, output-head projection, GPU-side sampling, repeated decode integration, and full pinned-checkpoint Mesa Vulkan parity are implemented and verified for the P4/P5/P6-SOFTWARE scopes. This is not yet a physical-GPU qualification or a Vulkan-max release claim. The remaining requirements below are the release-hardening and physical-hardware acceptance checklist; completed software-scope work must not be described as outstanding CPU execution.

1. **Device tensor ownership and lifetime.** Introduce typed device tensors/buffers with explicit shape, strides, dtype, alignment, usage flags, ownership, and bounded pooling. Keep hidden states, Q/K/V, attention context, MLP intermediates, logits, and KV-cache pages on the device across consecutive operators. Host readback is permitted only for token selection/output, diagnostics explicitly requested, and bounded checkpoint/debug paths.
2. **Projection and normalization fusion.** Retain full projection weights on the device under an admission budget based on the complete actual working set (including KV cache, scratch buffers, staging and fragmentation headroom). Fuse compatible RMSNorm + linear projection paths where parity permits. Never evict/re-upload weights on every token.
3. **Position and attention kernels.** Implement checkpoint-exact Q/K RMSNorm, RoPE/YaRN for every attention type, grouped-query causal attention, sliding-window masking, and stable softmax. Keep Q/K/V and attention context device-resident.
4. **KV cache.** Implement GPU-side append/read of ring-window and full-context KV blocks, correct absolute positions, safe wraparound, bounded memory, and explicit reset on cancellation/error. Avoid per-token CPU copies.
5. **MLP, residual and embedding.** Implement exact SiLU-gated MLP, residual adds, final norm, token embedding lookup, output-head projection and device-side logits preparation. Sampling may begin on GPU only after deterministic parity and random-state semantics are defined.
6. **Command scheduling and transfers.** Batch multiple operators in command encoders, reuse bind groups/pipelines and staging buffers, avoid queue-wide waits in the token loop, and use asynchronous readback only at actual host-consumption boundaries. Never make a readback asynchronous while the next CPU operator still depends on its contents.
7. **Capability and memory policy.** Probe physical-device limits/features, validate workgroup/storage limits, and reserve headroom. Prefer a compatible physical Vulkan GPU; only when none exists, use Mesa Lavapipe/llvmpipe. If neither Vulkan option is available or memory/capabilities are insufficient, stop with a clear error. Never fall back to ordinary CPU model arithmetic, OpenGL or SwiftShader. Expose adapter, features, cache residency, dispatch count, upload/readback bytes, synchronization waits, evictions and fallback counters.
8. **Correctness and performance acceptance.** Compare every operator and full logits against the CPU reference on fixed fixtures and real OLMo 3 checkpoints; include tolerances by dtype and edge cases (long context, SWA wrap, full attention, batch-one decode, prefill chunking, cancellation, OOM and restart). Benchmark warm/cold prefill tokens/s, decode tokens/s, p50/p95 token latency, peak device memory, upload/readback bytes per generated token and CPU utilization. Record GPU model, driver, Vulkan API, compiler/runtime versions, power mode, clock and test command. Do not accept performance based on matmul microbenchmarks alone.

### Definition of Vulkan max

A Vulkan-max release must show the decoder graph's supported operators running on the physical Vulkan device, no CPU model-inference fallback on Vulkan-capable hardware, and no routine host readback between decoder operators. It must pass CPU-reference parity and demonstrate a reproducible end-to-end decode/prefill improvement on named hardware. A machine without a compatible physical Vulkan GPU may select CPU and must report that hardware limitation before generation. A machine with a Vulkan GPU must never silently degrade to CPU. Until these conditions are met, describe the runtime as **Vulkan-accelerated dense projections**, not a full Vulkan transformer.
