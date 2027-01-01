> **KEBIJAKAN RUNTIME ABSOLUT — SEMUA FASE P0–P6**  
> 1. Jika GPU fisik kompatibel Vulkan tersedia, runtime WAJIB memilih GPU fisik tersebut.  
> 2. Jika tidak ada GPU fisik kompatibel Vulkan, runtime WAJIB otomatis menggunakan Mesa Lavapipe/llvmpipe (Software Vulkan). Ini fallback operasional wajib, bukan opsi khusus CI.  
> 3. Jika kedua jalur Vulkan gagal diinisialisasi atau dieksekusi dengan aman, runtime WAJIB berhenti (fail-closed) dengan error yang jelas dan dapat ditindaklanjuti.  
> 4. Fallback komputasi aritmetika/inferensi model ke CPU DILARANG. CPU hanya untuk tokenisasi, I/O SQLite/bobot dan staging terbatas, scheduling/alur kontrol, API, serta decoding teks.  
> 5. Dilarang diam-diam beralih ke CPU untuk aritmetika model, OpenGL, SwiftShader, atau backend non-Vulkan lain.  
> 6. Aturan ini berlaku tanpa pengecualian pada P0, P1, P2, P3, P4, P5, P6, pengembangan, tes, CI, packaging, installer, dan runtime produksi.  
>
> Aturan ini normatif dan mengesampingkan teks historis atau instruksi fase yang bertentangan. Software Vulkan adalah fallback runtime wajib saat GPU fisik kompatibel tidak tersedia; hasilnya tidak boleh disebut akselerasi GPU fisik.

# Vulkan GPU-Resident Inference: Engineering Contract and Acceptance Plan

> Status: implementation contract and verification plan. This document does **not** assert that the complete GPU-resident transformer is implemented. The active target is branch `sifo-ai-native-004`.

## 1. Purpose and non-negotiable backend policy

SIFO owns its inference execution path. When a compatible physical Vulkan compute device is present, **all model arithmetic must execute on Vulkan**. CPU model inference is permitted only when no compatible physical Vulkan device exists. Low VRAM, failed allocation, unsupported kernels, dispatch errors, device loss, or a slower benchmark are hard errors; none may silently move model arithmetic to CPU.

CPU work remains legitimate for SQLite/file I/O, checksum verification, bounded decompression and host-RAM staging, tokenization, sampling/control flow where explicitly designed, logging, and CPU reference tests. A host staging buffer is a transport boundary, not a CPU inference backend.

## 2. Definition of GPU-resident

A runtime is not GPU-resident merely because it uploads weights or dispatches one matrix multiplication. For this project, the term requires:

1. Model weights are uploaded from verified SQLite chunks into reusable Vulkan buffers.
2. Embeddings and all intermediate hidden states remain in device memory.
3. Q/K/V projections, attention score/value computation, masks/positional transforms, output projection, normalization, residual paths, MLP, final norm and vocabulary logits execute on Vulkan.
4. KV-cache is allocated, updated and read on the device across prefill and token-by-token decode.
5. Operator outputs are consumed by subsequent GPU operators without routine host readback.
6. Host readback is limited to explicitly required outputs (for example final logits needed by a CPU sampler, if sampling is not yet a GPU kernel), diagnostics, and test/reference instrumentation. Any such boundary must be documented and measured.
7. Tensor lifetime, command completion and cancellation are synchronized so no in-flight command references freed or overwritten memory.

If any transformer block still executes model arithmetic on CPU, or activations are copied to host between operators as the normal execution path, the full GPU-resident acceptance gate has not passed.

## 3. Supported target and source of truth

The active reference target is OLMo 3 1B Stage 4 Instruct. Its pinned configuration, tensor inventory, tokenizer assets, attention schedule, sliding-window rules, positional encoding, normalization, activation and cache semantics are authoritative. Do not infer architecture behavior from a generic OLMo description or substitute the legacy OLMo-1 implementation.

SQLite remains the canonical model store. Do not add a second authoritative mmap/data sidecar. The runtime must use the repository's SQLite checkpoint/store interfaces, verify chunk metadata and checksums, and preserve dtype/shape/byte-length invariants.

## 4. Execution pipeline and ownership

```text
SQLite tensor catalog + checksummed chunks
       | bounded reads / backpressure
       v
bounded host staging + decompression buffers
       | Vulkan transfer commands
       v
reusable device-local weight buffers
       |
       v
GPU embedding -> transformer blocks -> final norm -> logits
                  |                         |
                  +---- device KV-cache ----+
       |
       v
minimal output boundary -> sampler/tokenizer -> generated text
```

Ownership rules:

- SQLite reader owns database cursors and bounded host chunks; it never owns GPU allocations.
- Upload scheduler owns staging-ring slots until transfer completion.
- Vulkan resource manager owns device buffers, descriptor resources and completion values.
- Graph executor owns logical tensor handles and operator dependencies, not raw allocations.
- KV-cache manager owns per-request cache regions and their sequence metadata.
- Generation session owns cancellation state, token history and stop conditions.
- A buffer may be reused only after the fence/timeline semaphore proves that all commands referencing it have completed.

Use explicit RAII/context-managed ownership in native code where possible. Destroy resources in reverse dependency order: wait/retire work, free descriptor references, destroy pipelines/layouts, destroy buffers, free memory, destroy pools/device/instance.

## 5. SQLite-to-Vulkan streaming

### Required behavior

- Query tensor metadata before payload reads; validate model ID, tensor name, rank, dimensions, dtype, layout, declared byte length and chunk inventory.
- Read only bounded chunks or tiles needed by the active layer/operator.
- Verify each chunk checksum before it can be consumed by an upload.
- Decompress into a bounded staging allocation; never reconstruct every full tensor in RAM during ordinary inference.
- Apply backpressure when staging slots, host memory budget, upload queue or device allocations are exhausted.
- Keep the source SQLite database immutable during inference, or use a transaction/snapshot policy that guarantees consistent reads.
- Treat cache eviction as a resource-lifetime operation: do not evict data still referenced by an in-flight transfer/dispatch.
- Record read, verify, decompress, upload and wait timings separately.

### Boundedness contract

All queues and caches must have explicit byte and item limits. Limits must be configurable and visible in diagnostics. A queue-full condition pauses the producer; it must not allocate an unbounded secondary list. Cancellation must wake blocked producers/consumers and close cursors deterministically.

### Data integrity

Reject malformed shape JSON, negative/overflowing dimensions, unsupported dtype, byte-length mismatch, missing chunks, checksum mismatch and invalid tensor references before dispatch. Never use `eval` to parse shape metadata. Quantized representations must declare version, packing, scale/zero-point scheme and reconstruction behavior; lossless import remains the reference source.

## 6. Vulkan device and resource requirements

Device selection must enumerate physical devices and compute-capable queue families, then evaluate features, limits, extensions, memory heaps and device-local/host-visible memory types. Do not assume the first physical device, queue family zero or memory type zero.

For every buffer:

- Create the buffer with correct transfer/storage/uniform usage flags.
- Query `VkMemoryRequirements`; honor allocation size, alignment and `memoryTypeBits`.
- Apply an explicit memory budget with driver/runtime headroom.
- Prefer device-local memory for frequently accessed compute data when available.
- Use host-visible staging allocations for transfers; flush/invalidate non-coherent mapped ranges as required.
- Handle UMA as one shared physical-memory budget, not separate RAM and VRAM pools.
- Reuse allocations and descriptor resources where possible; avoid per-token/per-layer churn.
- Report device name, API/driver version, queue family, memory heaps, selected features and budget decisions.

A swapchain/window surface is not required for headless compute. Vulkan initialization, shader loading, allocation and dispatch failures must produce actionable errors and preserve the original cause.

## 7. Operator coverage and numerical contract

The pinned OLMo graph requires verified implementations for:

- token embedding lookup;
- input/final normalization exactly matching the checkpoint;
- Q, K and V projections;
- positional/rotary transforms as specified by the pinned model;
- causal and sliding-window attention masks;
- attention score, scaling, softmax and value aggregation;
- attention output projection and residual path;
- MLP gate/up/down projections and exact activation;
- KV-cache append, indexing, masking and read;
- final normalization and vocabulary projection/logits.

Each operator contract must specify input/output shapes, strides, layouts, dtypes, supported dimensions, alignment, dispatch geometry, numerical precision, error bounds and aliasing rules. Shader bounds checks must cover non-multiple workgroup dimensions. Avoid assuming a single contiguous layout or hard-coding one matrix size.

Use a correctness-first implementation before tiling/shared-memory optimizations. Compile GLSL/HLSL to SPIR-V reproducibly; record compiler version, flags and source hashes, validate SPIR-V, and treat generated binaries as build artifacts. Do not silently substitute an unsupported kernel.

## 8. KV-cache and generation lifecycle

The KV-cache is device-resident state scoped to a generation session. Its metadata must include model/revision, layer, batch, head layout, sequence position, context/window policy, dtype/quantization and allocation generation.

Required behavior:

- Prefill writes K/V for the prompt using the exact model attention semantics.
- Decode appends exactly one position per generated token and reads only valid causal/window positions.
- Sequence positions and cache lengths remain consistent after EOS, stop sequence, request cancellation or error.
- Cache capacity is admitted before generation; context overflow returns a clear error or follows an explicitly documented truncation policy.
- Cache memory is not reused until all GPU work referencing it has completed.
- A cancelled session releases or checkpoints its state deterministically; another request must never inherit stale K/V entries.

Do not quote a generic KV-cache estimate as a guaranteed requirement. Derive capacity from the pinned config (layers, KV heads, head dimension, dtype, batch and context), then include alignment, metadata and allocator overhead.

## 9. Cancellation, errors and recovery

Cancellation is cooperative and generation-scoped. It must stop new SQLite reads, stop scheduling new dispatches, unblock bounded queues, wait for or safely retire in-flight GPU work, preserve valid committed conversation/session metadata, and release request-owned resources. It must not destroy shared model weights or invalidate another request's buffers.

Define and test outcomes for: user cancellation, timeout, SQLite read failure, checksum failure, allocation failure, unsupported operator, shader/pipeline failure, device loss and process shutdown. Do not report partial output as a completed answer. Diagnostics should include stage, operator, tensor/model identity where safe, device, requested/available budget and correlation ID; never include secrets or private prompt content by default.

## 10. Performance and memory observability

Report separately:

- process RSS and peak RSS;
- SQLite cache and OS page-cache observations where available;
- host chunk/decompression/staging bytes;
- Vulkan heap usage and configured budget;
- weights, activations, KV-cache, logits and temporary workspace allocations;
- bytes transferred host-to-device and device-to-host;
- transfer/dispatch/wait time per layer and per token;
- prefill latency, decode latency and tokens/second;
- cache hit/miss/eviction and queue backpressure counts.

On UMA, report shared physical memory and avoid adding RAM and VRAM as independent capacities. No universal minimum VRAM, RAM, speed or superiority claim is valid without measurements on named hardware and a reproducible workload.

## 11. Test strategy

### Unit tests (no physical GPU required)

- tensor metadata validation and overflow handling;
- chunk iteration, checksum failure and decompression bounds;
- bounded cache and queue backpressure;
- allocation-budget calculations and UMA accounting;
- graph shape/layout validation;
- cancellation state machine and resource ownership mocks.

### Vulkan integration tests

- enumerate/select device and compute queue;
- exercise memory-type selection and allocation alignment;
- upload/readback test buffers and non-coherent flush/invalidate;
- verify transfer-to-compute and compute-to-compute dependencies;
- test fence/timeline-based safe reuse;
- run every shader on edge dimensions and compare with reference outputs;
- verify device-loss and allocation-failure diagnostics.

### Model-level parity tests

- compare each operator against trusted reference tensors;
- compare full transformer block outputs;
- compare prefill logits and token-by-token decode logits;
- test KV-cache equivalence against uncached recomputation;
- compare end-to-end generated logits/text with pinned reference settings and documented tolerances;
- run from SQLite-resident weights, not an in-memory test-only checkpoint.

A smoke test proves only that a device, shader or dispatch path can initialize/run. It does not prove model inference, GPU residency, parity, or performance.

## 12. Release acceptance gates

Do not mark full Vulkan inference complete until all gates pass:

1. Compatible physical Vulkan device is selected and recorded.
2. No CPU model-arithmetic fallback exists on that machine; injected Vulkan failures fail closed.
3. All required OLMo operators execute on Vulkan.
4. Intermediate activations and KV-cache remain device-resident through the transformer graph.
5. Routine operator-to-operator host readbacks are absent and telemetry confirms the boundary.
6. SQLite chunk streaming is bounded, checksummed and backpressured.
7. Prefill and decode KV-cache tests pass.
8. Cancellation and all failure paths pass without stale state or unsafe reuse.
9. Full prompt-to-text generation passes from SQLite-stored model data.
10. Numerical parity, peak RAM/VRAM/UMA and performance are recorded on named hardware.
11. CI includes CPU-independent tests plus Vulkan hardware integration where available; hardware-unavailable CI is marked skipped, not falsely passed.
12. Documentation, capability reporting and release notes match the verified implementation.

## 13. Current status and reporting language

Current status is **in progress / not yet accepted as fully GPU-resident**. The branch may contain Vulkan device, shader, smoke-test, SQLite streaming or partial operator work, but those milestones must be reported separately.

Use precise labels:

- *Vulkan device detected*: enumeration succeeded.
- *Vulkan smoke test passed*: selected smoke shader/dispatch succeeded.
- *Vulkan operator implemented*: that operator passed its reference tests.
- *Vulkan graph execution passed*: complete supported graph executed on Vulkan.
- *GPU-resident inference accepted*: all release gates above passed.

Never use these labels interchangeably.

## 14. Developer verification checklist

Before changing the runtime, inspect the actual branch implementation and tests. Suggested local checks (adapt names to the repository's current test configuration):

```bash
git status --short
git branch --show-current
python -m pytest -q
```

Run the repository's Vulkan smoke, shader validation and OLMo parity workflows separately. Record the exact command, commit SHA, device/driver and test outcome. A passing Python suite alone does not establish Vulkan hardware correctness.

## Related references

- [Vulkan–SQLite Runtime Design](VULKAN-SQLITE-RUNTIME.md)
- [Vulkan Shader Specification](VULKAN-SHADER-SPEC.md)
- [Memory Budget](MEMORY-BUDGET.md)
- [Tiered Storage and Memory](TIERED-STORAGE-AND-MEMORY.md)
- [Inference Pipeline](INFERENCE-PIPELINE.md)
- [English Wiki: Vulkan GPU-Resident Inference](../wiki/23-Vulkan-GPU-Resident-Inference.md)
