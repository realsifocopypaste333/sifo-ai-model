# Vulkan shader specification

## Current implementation scope

The current SIFO runtime uses **wgpu + WGSL** to compile and execute real Vulkan
compute pipelines for dense matrix multiplication and batch-one matrix-vector
projection. BF16 and per-output-channel INT8 weight paths, persistent device
weight caching, reusable scratch buffers, bounds-checked dispatch, and CPU
reference comparisons are implemented and exercised by the Vulkan smoke test.

This is **not yet a full GPU-resident OLMo transformer**. Each dense projection
currently reads its result back to the host; RMSNorm, Q/K normalization, RoPE,
attention, KV-cache updates, MLP elementwise operations, residuals, embeddings,
and sampling remain on CPU. The rest of this document defines the additional
operator and acceptance gates; it must not be read as a claim that those stages
are already implemented. The current runtime compiles WGSL through wgpu rather
than shipping a separately maintained GLSL/SPIR-V shader bundle.

Every kernel must declare bindings, scalar parameters, tensor layout/dtype, alignment, push constants, workgroup dimensions and required device features. Runtime dimensions and bounds checks are mandatory. Check dispatch dimensions against queried device limits.

Initial operator contracts: matmul A[M,K] x B[K,N] -> C[M,N]; residual/add with explicit broadcast rules; normalization with exact checkpoint epsilon; attention with positions, causal mask, KV layout, head mapping and context bounds.

Query device features/extensions and support capability-based paths. Compile GLSL reproducibly to SPIR-V, record compiler version/source hash, validate SPIR-V, and compare against CPU reference. Never assume device 0, queue family 0, or optional features.

## Runtime GPU memory admission and CPU safety fallback

The native launcher prefers Vulkan, but Vulkan is not mandatory when the selected
device cannot safely hold the complete active working set. On supported Linux
hardware, runtime admission uses a live free-memory counter matched to the selected
adapter (DRM VRAM counters or `nvidia-smi`; UMA uses host `MemAvailable`). If the
adapter cannot be matched unambiguously or free memory cannot be verified, the
runtime chooses the CPU reference path rather than guessing from nominal VRAM.

The current SIFO device-memory policy is:

- On a dedicated/discrete GPU, reserve 30% of measured currently free VRAM for
  the desktop, driver and other processes. Do not impose a separate fixed 2 GiB
  SIFO cap; the live free-memory snapshot is the admission ceiling.
- On an integrated GPU/UMA adapter, retain a stricter shared-memory limit:
  at most 50% of currently available system memory and no more than 2 GiB.
- Keep a further runtime reserve (up to 128 MiB) for pipeline/driver resources.
- Limit the persistent weight cache to at most 80% of the remaining allocation
  budget; cached weights and all reusable scratch buffers share one aggregate
  allocation ceiling.
- In `auto` mode, reject a model for Vulkan selection if its complete
  projection plus vocabulary working set does not fit; the CPU reference path
  avoids predictable per-token upload thrashing.
- In explicitly forced `vulkan` mode, do not fall back to CPU solely because
  the persistent weight cache is smaller than the model. Stream bounded
  projection tiles through reusable Vulkan scratch buffers and keep the
  allocation budget enforced. This guarantees a Vulkan dispatch attempt, not
  that the whole model fits in VRAM or that streaming is fast. Real device
  allocation failures remain fatal in forced mode; never overcommit memory
  or hide an out-of-memory error.
- Convert device allocation failures to a Vulkan backend error. Retry on CPU only
  before response text has been emitted; never duplicate already-streamed output.

For a discrete GPU with 8 GiB currently free, SIFO budgets up to 70% of that
free snapshot, then reserves runtime memory; the persistent weight cache is
limited to 80% of the remaining aggregate allocation budget. On UMA, the
separate 2 GiB / 50%-of-free guard prevents the GPU path from claiming a large
fraction of shared system RAM. A free-memory counter is a startup snapshot,
not a guarantee against another process allocating memory later; allocation
failures still trigger the CPU recovery path.

These rules currently cover Vulkan projection weights and Vulkan scratch buffers.
Forced streaming still reads bounded projection tiles from SQLite/host memory
and uploads them to Vulkan as needed; it can be substantially slower than a
fully resident weight set. It does not make the full transformer GPU-resident:
attention, KV cache, normalization, RoPE, activations, residuals, embeddings
and sampling remain on CPU in the current graph. Those operators must be
ported and parity-tested before claiming full Vulkan inference.

## End-to-end OLMo 3 GPU-resident execution gate

This specification is not an implementation claim. The current backend has a synchronous host readback after every dense projection; the decoder graph still executes RMSNorm, Q/K normalization, RoPE, grouped-query attention, KV-cache updates, SiLU-gated activation, residuals, embeddings and sampling on CPU. A Vulkan adapter being selected is therefore not equivalent to full GPU inference.

The GPU-resident implementation is accepted only when all stages below are implemented and measured against the existing CPU reference graph:

1. **Device tensor ownership and lifetime.** Introduce typed device tensors/buffers with explicit shape, strides, dtype, alignment, usage flags, ownership, and bounded pooling. Keep hidden states, Q/K/V, attention context, MLP intermediates, logits, and KV-cache pages on the device across consecutive operators. Host readback is permitted only for token selection/output, diagnostics explicitly requested, and bounded checkpoint/debug paths.
2. **Projection and normalization fusion.** Retain full projection weights on the device under an admission budget based on the complete actual working set (including KV cache, scratch buffers, staging and fragmentation headroom). Fuse compatible RMSNorm + linear projection paths where parity permits. Never evict/re-upload weights on every token.
3. **Position and attention kernels.** Implement checkpoint-exact Q/K RMSNorm, RoPE/YaRN for every attention type, grouped-query causal attention, sliding-window masking, and stable softmax. Keep Q/K/V and attention context device-resident.
4. **KV cache.** Implement GPU-side append/read of ring-window and full-context KV blocks, correct absolute positions, safe wraparound, bounded memory, and explicit reset on cancellation/error. Avoid per-token CPU copies.
5. **MLP, residual and embedding.** Implement exact SiLU-gated MLP, residual adds, final norm, token embedding lookup, output-head projection and device-side logits preparation. Sampling may begin on GPU only after deterministic parity and random-state semantics are defined.
6. **Command scheduling and transfers.** Batch multiple operators in command encoders, reuse bind groups/pipelines and staging buffers, avoid queue-wide waits in the token loop, and use asynchronous readback only at actual host-consumption boundaries. Never make a readback asynchronous while the next CPU operator still depends on its contents.
7. **Capability and memory policy.** Probe physical-device limits/features, validate workgroup/storage limits, and reserve memory headroom. Prefer Vulkan when the complete supported working set fits; automatically choose CPU when memory or required capabilities are insufficient before output is emitted, and report the reason. A diagnostic `SIFO_REQUIRE_VULKAN=1` setting may opt into fail-closed startup for hardware qualification. Expose selected adapter, feature set, cache residency, dispatch count, bytes uploaded/read back, synchronization waits, evictions and fallback counters.
8. **Correctness and performance acceptance.** Compare every operator and full logits against the CPU reference on fixed fixtures and real OLMo 3 checkpoints; include tolerances by dtype and edge cases (long context, SWA wrap, full attention, batch-one decode, prefill chunking, cancellation, OOM and restart). Benchmark warm/cold prefill tokens/s, decode tokens/s, p50/p95 token latency, peak device memory, upload/readback bytes per generated token and CPU utilization. Record GPU model, driver, Vulkan API, compiler/runtime versions, power mode, clock and test command. Do not accept performance based on matmul microbenchmarks alone.

### Definition of Vulkan max

A Vulkan-max release must show the decoder graph's supported operators running on the physical Vulkan device, no CPU fallback in a forced-Vulkan run, and no routine host readback between decoder operators. It must pass CPU-reference parity and demonstrate a reproducible end-to-end decode/prefill improvement on named hardware. Unsupported hardware must select CPU and report the precise capability or memory reason before generation; it must not silently degrade. Until these conditions are met, describe the runtime as **Vulkan-accelerated dense projections**, not a full Vulkan transformer.
