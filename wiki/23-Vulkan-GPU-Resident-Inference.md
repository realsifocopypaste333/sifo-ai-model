> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6**  
> 1. If a compatible physical Vulkan GPU exists, the runtime MUST use it.  
> 2. If no compatible physical Vulkan GPU exists, the runtime MUST automatically use Mesa Lavapipe/llvmpipe (software Vulkan). This is the mandatory operational fallback, not a CI-only option.  
> 3. If neither Vulkan path can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is FORBIDDEN. CPU is permitted only for tokenization, SQLite/weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Never silently switch to CPU model arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This rule applies without exception to P0, P1, P2, P3, P4, P5, P6, development, tests, CI, packaging, installers, and production runtime.  
>
> This is normative and overrides any contradictory historical or phase-specific wording. Software Vulkan is the required runtime fallback when compatible physical Vulkan hardware is absent; do not label it physical-GPU acceleration.

# Vulkan GPU-Resident Inference

This chapter is the operator-facing overview of SIFO's Vulkan execution contract. For the complete engineering specification, test matrix and release gates, see [Vulkan GPU-Resident Acceptance](../docs/VULKAN-GPU-RESIDENT-ACCEPTANCE.md).

## Current status

**Implemented and software-Vulkan verified for the documented OLMo 3 reference scope; physical-GPU qualification and Vulkan-max performance acceptance remain open.** The active integration branch is `sifo-ai-native-004`. The DeviceTensor-chained graph keeps intermediate activations, Q/K/V, attention and MLP intermediates, KV ring cache, final hidden state, logits and sampling on the device across dependent operators. Weights are kept in a bounded Vulkan resident cache when safe, or streamed from SQLite in bounded tiles. P4/P5/P6-SOFTWARE implementation and pinned-checkpoint Mesa Vulkan parity are recorded in the shader specification. Do not interpret this as physical-GPU qualification or a completed Vulkan-max performance release.

The active reference model is OLMo 3 1B Stage 4 Instruct. SQLite is the canonical model store.

## Mandatory backend rule

Prefer a compatible physical Vulkan compute GPU. If none exists, automatically use Mesa Lavapipe/llvmpipe (software Vulkan) as the mandatory runtime fallback. CPU model inference is forbidden even when no physical GPU exists. If Mesa software Vulkan is unavailable or fails safely, stop with a clear error. Low memory, unsupported operators, failed allocations, and runtime errors must never trigger CPU model arithmetic.

CPU may handle SQLite/file I/O, bounded host-RAM staging and decompression, tokenization, request control flow, logging and reference tests. Host staging is a data-transfer mechanism, not CPU inference.

## What full GPU residency means

- Weights are streamed from verified SQLite chunks into reusable Vulkan buffers.
- Embeddings and intermediate hidden states remain on the device.
- QKV, positional transforms, attention, normalization, residual paths, MLP and logits execute on Vulkan.
- KV-cache is allocated and maintained on the device across prompt prefill and token-by-token decode.
- Consecutive operators consume device buffers without routine host readbacks.
- Synchronization prevents reuse/free of resources still referenced by submitted GPU work.

Uploading weights or passing a shader smoke test is not sufficient. If normal inference copies activations to CPU between operators or performs transformer arithmetic on CPU, the GPU-resident gate is still open.

## Data path

```text
SQLite tensor chunks -> bounded RAM staging -> Vulkan upload
       -> device weights -> embedding -> transformer blocks
                              |             |
                              +-- KV-cache -+
       -> final norm/logits -> minimal output boundary -> text generation
```

The runtime must bound all read/decompression/cache/staging queues and apply backpressure. Each chunk is verified before upload. SQLite remains the source of truth; a parallel mmap sidecar must not become authoritative.

## Verification and acceptance

The release gate requires all supported OLMo operators on Vulkan, device-resident activations and KV-cache, no routine inter-operator readbacks, SQLite prompt-to-text generation, numerical parity, bounded memory, cancellation safety, and recorded performance on named hardware.

A smoke test is only a smoke test. Report separate states for device detection, shader smoke, individual operator parity, full graph execution and accepted GPU-resident inference.

See [Troubleshooting](11-Troubleshooting.md) for runtime diagnostics and [Engineering Reference Index](13-Engineering-Reference-Index.md) for related specifications.

## P0/P1 engineering audit update — 2026-12-30

| Phase | Current status | Verified work | Remaining acceptance evidence |
|---|---|---|---|
| P0 transfer audit | CI verification PASS; overall P0 remains PARTIAL pending target checkpoint profile | Transfer-accounting regression tests, Vulkan smoke, and OLMo 3 reference parity passed in CI run #2003 | Run the existing OLMo 3 SQLite checkpoint on the target Vulkan device and retain evidence for the locked P0 transfer, timing, host-staging, resident-allocation and host-KV audit across prefill and multi-token decode |
| P1 tensor lifecycle and VRAM budget | PARTIAL | Device ownership/metadata validation; allocation budget; queue-idle-before-destroy; factory shutdown retirement; allocation release callbacks | Exact-commit CI for repeated lifecycle regression; full inference cancellation/shutdown coverage; physical-device memory/lifetime evidence |

P1 lifecycle regression coverage was expanded with 25 repeated allocate/close cycles and simulated cancellation cleanup, asserting allocation/release balance after each cycle. The test is in `tests/test_device_tensor.py`; its CI result must be checked against the exact branch head before calling the gate passed.

**Important distinction:** unit tests for counters do not constitute a full-checkpoint transfer profile. Mesa software Vulkan CI does not constitute physical-GPU qualification. The OLMo 3 software-Vulkan reference graph is DeviceTensor-chained and device-resident for its documented scope. Physical-device qualification and performance acceptance remain separate.
