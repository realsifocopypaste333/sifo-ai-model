> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

# Vulkan Max: GPU-Resident OLMo 3 Execution Design

**Status:** Engineering design / implementation plan  
**Target branch:** `sifo-ai-native-004`  
**Baseline commit:** `77f155e0b73bc56a2b3f00397d812fb9d0a9f45e`  
**Scope:** OLMo 3 native inference on wgpu/WGSL over Vulkan. This document defines work to be done; it does not claim the target is implemented.

## 1. Goal and definition of done

When a compatible physical Vulkan GPU is available, all transformer model arithmetic for OLMo 3 must execute on that GPU. Activations and KV state must remain in device buffers between operators. The CPU may perform tokenization, SQLite reads, bounded source-weight staging, scheduling/control flow, and the final token/result boundary.

**GPU-resident** means:
- A graph operator consumes and returns device tensor handles, not NumPy arrays.
- The output buffer of one operator can be bound directly as the input of the next operator.
- No routine device-to-host readback occurs between transformer operators.
- KV keys and values are allocated and updated on the device and consumed by attention without copying the cache to host.
- The only normal generation readback is the minimal sampled token ID (or another explicitly documented API output).
- Any unsupported operator, failed allocation, or dispatch error in forced/required Vulkan mode fails with an actionable error. It never silently executes model arithmetic on CPU.

This does **not** require the entire checkpoint to fit in VRAM. SQLite remains the source of truth; weights may be staged in bounded tiles and cached on the GPU within an explicit memory budget.

## 2. Verified baseline and constraints

At baseline commit `77f155e`:
- CI has three successful jobs, including a Vulkan shader/dispatch smoke job using Mesa's software Vulkan driver and an OLMo 3 CPU-reference parity job.
- The existing shader specification explicitly describes the current execution path as Vulkan-compute-only rather than a GPU-resident graph: operator inputs are staged from host and results are read back between graph operations; host KV storage/ordering remains in use.
- `DeviceTensor` and `DeviceTensorFactory` provide owned GPU buffer handles and explicit upload/readback boundaries.
- PR #16 added a bounded resident MatMul dispatch foundation for DeviceTensor inputs. Its own scope statement says projection routing, resident tiling, KV/attention, sampling, and end-to-end forced-Vulkan inference remain outstanding.
- `olmo3_graph.py` is documented as a NumPy CPU reference layer, not a qualified end-to-end generator.

Therefore CI-green is not evidence of physical-GPU full-model inference or a GPU-resident transformer.

## 3. Target architecture and data flow

```text
Prompt
  -> CPU tokenizer / token IDs
  -> CPU embedding lookup + bounded SQLite weight tile staging
  -> Vulkan upload boundary
  -> GPU DeviceTensor hidden state
  -> [per transformer layer, entirely on GPU]
       input RMSNorm
       Q/K/V projections
       Q/K RMSNorm
       RoPE
       GPU KV-cache append
       causal / sliding-window GQA attention
       output projection + residual
       post-attention RMSNorm
       gate/up projections + SiLU + multiply
       down projection + residual
  -> GPU final norm + logits projection
  -> GPU sampling
  -> read back only selected token ID
  -> CPU detokenizer / API response
```

The CPU reference graph remains independent and is used for numerical comparison. Do not make the reference graph call device operators or mutate the GPU execution path.

## 4. Component contracts

### 4.1 DeviceTensor and memory ownership
- Keep one explicit Vulkan device identity per tensor; reject cross-device use and use-after-close.
- Track allocation bytes centrally. Enforce a live VRAM budget with a runtime reserve; release accounting exactly once on close.
- Define command submission/lifetime rules so buffers are not destroyed while queued work still references them.
- Support explicit views/slices only when offset, alignment, dtype, and binding limits are validated.
- Make upload and readback visible API boundaries; no implicit conversion to NumPy.

**Acceptance:** allocation accounting returns to baseline after repeated inference/cancellation; cross-device, closed-handle, out-of-budget, and in-flight lifetime tests fail safely.

### 4.2 GPU operator API
Create a consistent DeviceTensor API for RMSNorm, linear/projection (including tiled weights), residual add, multiply, SiLU, RoPE, attention, final norm/logits, and sampling.
- Operators validate shapes, dtype, layout, device identity, alignment, and device limits before dispatch.
- GPU outputs are DeviceTensor objects.
- No operator accepts a DeviceTensor and silently converts it to NumPy.
- Keep CPU reference functions separate; make backend selection explicit.

**Acceptance:** operator tests chain output handles directly into the next operator and assert no readback call occurs.

### 4.3 SQLite-to-GPU weight streaming
- SQLite remains canonical storage.
- Read bounded row/column tiles into bounded host staging memory; upload tiles to reusable GPU allocations.
- Implement tiled resident MatMul so large OLMo projections do not fail merely because a full matrix exceeds one storage binding.
- Cache weights by checkpoint identity, tensor name, tile range, dtype/quantization, and device identity.
- Apply eviction under the live VRAM budget; do not keep duplicate unbounded host copies.
- BF16 and packed INT8 formats must have documented layouts/scales and numerical tests.

**Acceptance:** peak host staging and device cache are bounded and observable; large projection results match the CPU reference within dtype-specific tolerances.

### 4.4 GPU KV-cache and attention
- Replace host-resident K/V payloads in the generation path with device-owned K/V pages or ring buffers.
- Store logical length, capacity, absolute position, sliding-window policy, and page/ring metadata separately from payload.
- Append only new K/V tokens; never read the cache back for attention.
- Support OLMo 3's configured sliding/full attention schedule and grouped-query head mapping.
- Handle wraparound, chunked prefill, decode, context limits, reset, cancellation, and memory admission.

**Acceptance:** multi-token prefill and token-by-token decode match CPU reference; tests cover ring wrap, window eviction, full-attention layers, and long-context boundaries with zero KV readback.

### 4.5 End-to-end OLMo 3 graph
- Route every transformer arithmetic node through the DeviceTensor API.
- Keep hidden states, Q/K/V, attention outputs, MLP intermediates, residuals, and logits on GPU.
- Keep embeddings and weight I/O as explicit bounded host-to-device staging boundaries where required.
- Add a forced-Vulkan execution mode that rejects missing operators and never falls back to CPU model arithmetic.
- Record per-operator dispatch, upload, readback, allocation, cache-hit, and peak-memory telemetry.

**Acceptance:** a complete prompt plus multi-token generation runs with forced Vulkan; telemetry proves there is no routine inter-operator readback and no CPU arithmetic fallback.

### 4.6 Sampling and output boundary
- Apply temperature, repetition penalty, top-k/top-p, and random sampling on GPU.
- Read back only the selected token ID per decode step (or document a demonstrably smaller required result boundary).
- Keep tokenizer and text decoding on CPU.

**Acceptance:** sampling behavior matches deterministic CPU reference cases for fixed random inputs and parameter edge cases.

## P0 audit status (2026-12-30)

**PARTIAL — static source audit completed; runtime transfer instrumentation is still pending.** See [P0 CPU↔GPU Transfer Audit](VULKAN-P0-TRANSFER-AUDIT.md). The current graph uses NumPy arrays across operator boundaries, stores KV in host NumPy arrays, and uploads/reads back around Vulkan compute calls. The resident DeviceTensor operator API exists but is not yet wired through the OLMo graph. P0 is not complete until per-operator transfer counts/bytes and reproducible prefill/decode measurements are captured.

## P0 telemetry progress (2026-12-30)

**PARTIAL.** Static transfer mapping is documented, and first-pass transfer counters are implemented for NumPy-backed operator dispatch, explicit DeviceTensor boundaries, and the legacy MatMul path. The OLMo graph labels prefill and decode phases. Counter tests have been added, but GitHub Actions is still pending and no full-checkpoint transfer profile has been captured. Specialized weight-cache/tiled upload accounting, latency/synchronization metrics, and sampling-specific phase attribution remain open. See [P0 CPU↔GPU Transfer Audit](VULKAN-P0-TRANSFER-AUDIT.md).

## 5. Implementation sequence (dependency order)

| Phase | Deliverable | Depends on | Exit gate |
|---|---|---|---|
| P0 | Baseline instrumentation and GPU/CPU boundary audit | Existing runtime | Written transfer map; tests quantify every upload/readback |
| P1 | DeviceTensor lifetime, allocator and budget hardening | P0 | Leak, lifetime, device-identity and budget tests pass |
| P2 | Device operator API and resident tiled projection | P1 | Chained operator tests pass without readback |
| P3 | Device KV-cache and resident GQA attention | P1-P2 | Prefill/decode, ring/window and CPU parity tests pass |
| P4 | Full OLMo 3 layer graph on DeviceTensor | P2-P3 | Every transformer node is device-resident; forced mode fails closed |
| P5 | GPU final logits and sampling | P4 | Multi-token generation returns only token IDs across boundary |
| P6-SOFTWARE | End-to-end software qualification | P5 | Full-checkpoint parity, Mesa software-Vulkan test, fail-closed/lifecycle checks and software benchmark report pass |

Do not start a dependent phase as "complete" while its predecessor's exit gate is failing. Work may be developed in parallel only when interfaces are agreed and tests remain isolated.

## 6. Required test matrix

1. **Unit:** operator numerical parity, shape/dtype/layout validation, alignment, device ownership, allocation lifetime.
2. **Graph:** chained DeviceTensor operations; assert no calls to readback between operators.
3. **KV:** prefill, decode, ring wrap, sliding window, full attention, reset, cancellation, context boundary.
4. **Model parity:** same checkpoint, tokenizer, prompt, precision and sampling settings; compare intermediate tensors and logits with CPU reference using documented tolerances.
5. **Forced Vulkan:** missing kernel, insufficient VRAM, allocation failure and dispatch failure must raise; assert no CPU model operator was invoked.
6. **CI software Vulkan:** compile and execute kernels for portable smoke coverage. Label it software-driver coverage, not physical GPU qualification.
7. **P6 software Vulkan:** run the full checkpoint on Mesa software Vulkan and record adapter/driver, device limits, memory budget, checkpoint identity, precision, prompt, generated tokens, latency, throughput and peak memory. Label results as software-driver correctness/performance only; do not claim hardware acceleration.

## 7. Performance and correctness gates

Do not set arbitrary performance claims before a reproducible baseline exists. First capture current per-operator transfer counts, bytes, latency, and peak memory. The initial correctness gate is CPU-reference parity within explicit per-dtype tolerances. The initial residency gate is zero routine GPU-to-CPU readbacks inside a transformer layer and no host KV payload. Performance optimization follows only after these gates pass.

Every benchmark report must identify whether it used Mesa software Vulkan or a physical GPU. Never combine the two result classes.

## 8. Out of scope for this work item

- Replacing the SQLite model store.
- Adding Ollama or llama.cpp as an inference engine.
- Changing model architecture, checkpoint, tokenizer, or story/product scope.
- Claiming all checkpoint weights must remain permanently in VRAM.
- Broad refactors unrelated to the OLMo 3 Vulkan execution path.

## 9. Completion checklist

- [ ] Transfer/readback baseline recorded.
- [ ] DeviceTensor lifetime and memory budget tests pass.
- [ ] Resident operator chain and tiled projection pass.
- [ ] GPU KV-cache and attention pass prefill/decode parity.
- [ ] Full OLMo 3 layer graph is GPU-resident.
- [ ] Final logits and sampling execute on GPU.
- [ ] Forced Vulkan has no silent CPU arithmetic fallback.
- [ ] Full-checkpoint CPU-reference parity passes.
- [ ] P6 software Vulkan qualification report attached, including fail-closed and lifecycle evidence.
- [ ] Benchmark report is explicitly labelled as Mesa software-driver performance; no physical-GPU claim.

**Completion rule:** SIFO Vulkan Max is complete only when every checklist item is checked with reproducible test evidence. CI success alone is not the completion criterion.

## P2 implementation progress (2026-12-30)

P0 profiling is paused by project direction; engineering focus has moved to P2.

The resident operator surface already accepts `DeviceTensor`: RMSNorm, SiLU, binary add/multiply, and MatMul dispatch without converting tensor payloads to NumPy. The Vulkan native smoke test chains resident operations and checks numerical parity after a single explicit output readback.

This increment adds `matmul_device_tiled()`: it accepts an ordered set of resident FP32 or BF16 weight-column tiles, validates device identity, K dimensions, dtype, and per-tile storage-binding limits, and returns resident output shards. It does not read activations, weights, or outputs back to the host. The new opt-in Vulkan smoke coverage checks two-tile projection parity and asserts that readback counters do not increase during the tiled dispatch itself.

**Verification boundary:** implementation and test have been committed, but this new smoke assertion is not marked passed until the corresponding GitHub Actions run completes. This does not claim full OLMo graph integration, KV-cache residency, physical-GPU qualification, or P2 completion of every future projection format. P0 remains paused rather than being reported complete.

### P2 CI follow-up

The first run after the tiled projection change executed the real wgpu/Vulkan smoke job successfully on Mesa software Vulkan. The overall Python job failed during test collection because the existing transfer telemetry test imported the obsolete class name `VulkanBackend`; the implementation class is `VulkanComputeBackend`. The test import and references have now been corrected. A new CI run is required to verify the corrected suite and the tiled projection assertion together.

## Current execution directive (2026-12-30)

**Single active workstream: P2 only.** The previously verified P2 baseline remains **PASSED**; do not downgrade it because other phases are stopped. Continue only P2-level code work and P2 regression tests when requested.

**Stopped by explicit project direction (not pending/queued):** P0 profiling/audit follow-up, P1 follow-up, P3 KV-cache, P4 full graph integration, P5 logits/sampling, and P6 end-to-end qualification. Do not start, schedule, or describe these as pending work while P2 is the sole focus. Historical P0 audit notes above record what was done at the time; this directive supersedes their former “pending” wording as a current work queue.

## P2 code verification expansion (2026-12-30)

P2 remains the only active workstream. The resident tiled projection smoke coverage now exercises both FP32 and BF16 resident weight tiles. It also chains each FP32 tiled projection shard directly into resident SiLU and asserts the readback counter remains unchanged until the final output boundary. BF16 words are encoded as uint16, decoded by the Vulkan MatMul shader, accumulated into FP32 output, and compared with a CPU reference built from the BF16-rounded weights.

The new verification is committed in `tests/test_vulkan_native_smoke.py`. CI must execute the updated commit before this expansion is marked green. Do not interpret software Vulkan CI as physical-GPU qualification. P0 and P3-P6 remain stopped by explicit project direction.

## P2 resident operator API expansion (2026-12-30)

Added explicit DeviceTensor entry points for last-dimension bias, RoPE, grouped-query attention, and GPU sampling in `src/sifo/runtime/vulkan_backend.py`. RoPE returns resident Q/K outputs; GQA consumes resident FP32 queries plus FP16 KV payloads packed into uint32 words; sampling returns a resident one-element token-ID tensor so the only required host boundary is explicit scalar readback for tokenization. The real Vulkan smoke test now checks CPU-reference parity for these operators and asserts no readback occurs during their dispatch.

This extends P2 operator API coverage; it does not claim a complete OLMo graph or GPU KV-cache implementation. Those belong to stopped later phases. The new commits require CI execution before being marked verified.

## P2 remaining-work continuation (2026-12-30)

P2 scope is limited to the DeviceTensor operator API and resident tiled projection. This increment adds direct resident chaining coverage for RMSNorm -> SiLU -> residual add -> last-dimension bias -> multiply, checks that the readback counter remains unchanged throughout the chain, compares the final result against a NumPy reference, and verifies invalid bias width is rejected. RoPE resident dispatch remains covered separately. FP32 and BF16 resident tiled projection parity remains covered.

To keep phase boundaries explicit, newly introduced resident GQA/KV and resident sampling entry points/tests were removed from the P2 implementation; those are outside the active P2 scope. Existing NumPy compatibility tests for attention/sampling remain unchanged. P0 and P3-P6 remain stopped by explicit project direction.


## P3 implementation progress (2026-12-30)

P3 implementation has started on `sifo-ai-native-004` within the previously locked scope. Added `DeviceKVCache`, a fixed-capacity token-major FP16 ring whose key/value payloads are allocated as DeviceTensors. Resident K/V append uses Vulkan GPU-to-GPU buffer copies, including wraparound and retention of the newest capacity-sized window; no host staging or KV readback is used by append.

Added resident GQA dispatch over the ring buffers. The existing online-softmax attention kernel now supports the token-major ring layout and logical-to-physical slot mapping while retaining the original host-array attention path for compatibility. Added logical reset and request-cancel operations.

The opt-in Vulkan smoke test now exercises multi-token append across ring wrap, sliding-window prefill parity, subsequent decode parity with full attention, explicit output-only readback, and reset/cancel state handling. **This increment is not marked passed until the current GitHub Actions run completes successfully.** P3 is in progress, not complete. No P4-P6 work is included.


## P3 CI verification (2026-12-30)

**P3 exit gate: PASSED on CI run [52665085530](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52665085530), commit `b7824cd1a4c0bb8513f3d34e5eaea631b49349b6`.** All three jobs completed successfully: real wgpu/Vulkan smoke on Mesa software Vulkan, Python test suite, and OLMo 3 CPU-reference parity. The Vulkan smoke test includes the P3 DeviceKVCache section: multi-chunk prefill across ring wrap, sliding-window GQA parity, decode after wrap with full attention, oversized-prefill retention, no readback during K/V append or attention dispatch, and reset/cancel state checks. The test currently shares one opt-in smoke-test function with earlier operator coverage; the P3 assertions execute as part of that passing test.

This closes the P3 implementation/CI gate for the isolated DeviceKVCache and resident GQA component. It does **not** mean the KV cache is wired into the OLMo generation graph, nor that a full OLMo layer executes on DeviceTensor; those are P4 scope. CI used Mesa software Vulkan, not a physical GPU. P0 profiling remains paused; no P4-P6 work is claimed here. This verification supersedes earlier statements in this document that P3 was stopped or awaiting CI.


## P2 and P3 final verification status (2026-12-30)

**P2: PASS. P3: PASS (isolated component/CI exit gates).** The detailed evidence, exact commits, CI job results, test coverage, and repeatable local commands are maintained in [VULKAN-P2-P3-VERIFICATION.md](VULKAN-P2-P3-VERIFICATION.md).

- P2 passed on commit `974dd5b5a3258efa0218b30e1f72ad1f1f4db615`, Actions run [52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033), with Python, OLMo 3 CPU-reference parity, and Mesa software Vulkan smoke jobs all successful.
- P3 passed on commit `b7824cd1a4c0bb8513f3d34e5eaea631b49349b6`, Actions run [52665085530](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52665085530), with the same three jobs all successful. P3 smoke assertions cover DeviceKVCache prefill/ring wrap, sliding-window GQA parity, decode after wrap, oversized prefill retention, no readback during append/attention, and reset/cancel.
- Both Vulkan runs used Mesa software Vulkan. They are not physical-GPU qualification.
- P3 completion is limited to the isolated DeviceKVCache/resident GQA component. It does not claim integration into the complete OLMo generation graph; that remains P4.

**Status precedence:** This dated verification supersedes earlier historical text in this plan that described P3 as stopped, pending, or awaiting CI. Those notes document the execution direction at the time and are not the current phase status. P0 profiling remains paused. No P4, P5, or P6 implementation is claimed by this verification.


## P4 scope and acceptance contract (defined 2026-12-30)

**P4 title: Full OLMo 3 Transformer Layer Graph on DeviceTensor.**  
**Target branch:** `sifo-ai-native-004`  
**Status:** SCOPE DEFINED — implementation has not started.  
**Prerequisites:** P2 and P3 component/CI exit gates passed; see [P2/P3 verification record](VULKAN-P2-P3-VERIFICATION.md).

### P4 objective

Integrate the already-tested P2 resident operators and P3 `DeviceKVCache`/resident GQA into a separate OLMo 3 device execution graph. P4 must execute every transformer-block arithmetic operation on Vulkan DeviceTensor buffers, without NumPy conversion or routine device-to-host readback between operators or layers.

This phase is graph integration, not another isolated operator demo. A small deterministic OLMo 3 configuration must run through multiple actual layers and compare its final hidden states with the independent CPU/Transformers reference.

### Exact P4 in-scope execution path

1. **Explicit input boundary:** accept token IDs and model/config metadata on CPU. Embedding lookup may remain CPU-side in P4; upload the resulting hidden-state tensor once into the device graph. Weight reads from SQLite may use bounded host staging and upload tiles explicitly.
2. **Per-layer input normalization:** resident RMSNorm on hidden state.
3. **Q/K/V projections:** resident tiled linear projections from bounded FP32/BF16 weight tiles. Preserve configured head dimensions and Q/K/V layouts.
4. **Q/K normalization:** apply the checkpoint's Q/K RMSNorm semantics on device before/at the correct head reshape boundary.
5. **RoPE:** resident RoPE using the layer's actual attention type, position, theta and scaling configuration (including the supported OLMo 3 YaRN profile).
6. **KV update:** append only the new K/V tokens into that layer's own `DeviceKVCache`; do not rebuild or upload the entire past cache.
7. **Attention:** resident causal GQA over the device KV cache, respecting each layer's sliding-window or full-attention policy.
8. **Attention output path:** resident output projection and residual addition.
9. **Post-attention normalization:** resident RMSNorm with the correct OLMo 3 checkpoint ordering.
10. **Gated MLP:** resident gate/up projections, SiLU, elementwise multiply, down projection, and residual addition.
11. **Post-feedforward normalization:** resident RMSNorm with the exact reference graph ordering.
12. **Layer stack:** repeat for every configured layer while keeping hidden state and intermediates resident across layer boundaries.
13. **P4 output boundary:** return the final-layer hidden state through one explicit, documented readback for parity/debug/API integration. P4 does not calculate final norm/logits or sample tokens.

The graph must use the actual model configuration for layer types, head counts, KV head counts, head dimension, normalization, RoPE and sliding-window settings. Do not hardcode a single toy architecture into production dispatch.

### Required architecture boundaries

- Implement a separate device graph/runner (for example `OLMo3DeviceGraph`); do not convert the independent `OLMo3CPUReferenceGraph` into a GPU graph or make the reference call device operators.
- Pass `DeviceTensor` handles between operators. No implicit `np.asarray(DeviceTensor)`, readback, or CPU arithmetic fallback is permitted inside the transformer graph.
- Keep one `DeviceKVCache` per transformer layer, with cache policy derived from that layer's configured attention type.
- Make weight tile loading explicit and bounded. Respect the device binding limit and memory budget; release temporary activation/weight buffers deterministically.
- Forced/required Vulkan mode must fail closed on missing kernels, unsupported dtypes/configuration, allocation errors, or dispatch errors. Never silently run a transformer operation on CPU.
- Keep P5-only final norm/logits/sampling APIs out of the P4 completion claim.

### P4 milestone order

| Milestone | Deliverable | Exit evidence |
|---|---|---|
| P4.1 | Device graph contracts, layer/config mapping, weight-tile adapter | Shape/dtype/layout/config validation tests; bounded tile tests |
| P4.2 | One complete resident OLMo 3 decoder block | One-layer hidden-state parity vs independent CPU reference; zero inter-operator readback |
| P4.3 | Per-layer DeviceKVCache and attention schedule integration | Sliding/full attention layers use separate caches and correct policies; prefill/decode parity |
| P4.4 | Multi-layer device graph and deterministic lifetime cleanup | Multi-layer hidden-state parity; allocations return to baseline after close/cancel |
| P4.5 | Forced-Vulkan fail-closed and residency qualification | Missing operator/allocation/dispatch failure tests; no CPU arithmetic fallback; transfer/readback assertions |

### P4 mandatory test matrix

1. **Tiny deterministic reference model:** use a small Transformers OLMo 3 configuration with multiple layers, both sliding-attention and full-attention layer types, Q/K normalization and the supported RoPE scaling profile.
2. **One-block parity:** compare the device block output against the independent CPU reference for identical weights, inputs, positions and dtype tolerances.
3. **Multi-layer parity:** compare final hidden states after the complete configured transformer stack. Do not compare only one isolated operator.
4. **Prefill:** multiple prompt tokens, including chunked prefill, match the CPU reference.
5. **Decode:** append one token at a time across multiple decode steps and compare hidden states while reusing per-layer device KV caches.
6. **Cache policy:** verify sliding-window eviction on sliding layers and retained full-attention context on full layers.
7. **Residency:** snapshot readback counters before graph execution and assert no readback occurs between input upload and the explicit final hidden-state boundary. K/V cache payload must never be read back.
8. **Fail closed:** inject/force missing operator, unsupported configuration, allocation failure and dispatch failure; required Vulkan must raise an actionable error and must not invoke CPU model arithmetic.
9. **Lifetime:** close and cancel after prefill/decode; verify all per-layer cache and temporary DeviceTensor allocations are released and accounting returns to baseline.
10. **Software Vulkan CI:** run the same graph tests on Mesa software Vulkan and label the result as software-driver coverage.
11. **Physical GPU remains separate:** P4 CI success is not physical-GPU qualification; that remains part of later qualification.

### P4 definition of done

P4 is complete only when all of the following are demonstrated in CI:

- A multi-layer OLMo 3 device graph executes end-to-end from uploaded embeddings to final-layer hidden state.
- Every transformer-block arithmetic node is a DeviceTensor/Vulkan operation.
- Each layer uses its own device KV cache and correct sliding/full attention behavior.
- Prefill and token-by-token decode hidden states match the independent CPU/Transformers reference within documented tolerances.
- No routine inter-operator/inter-layer GPU-to-host readback occurs; only the explicitly documented final hidden-state boundary is read back for P4 parity.
- Forced Vulkan fails closed and no CPU transformer arithmetic fallback is observed.
- Device allocations are released correctly after success, error and cancellation.
- The P4-specific tests and all existing Python, Vulkan and OLMo reference CI jobs pass on the exact commit being declared complete.

**P4 excludes:** final RMSNorm/logits projection, GPU sampling, token-ID-only generation boundary, full-checkpoint production qualification, physical-GPU benchmarking and performance claims. These remain P5/P6 work.

**Execution rule:** P4 scope is defined only. Do not mark P4 started or passed until implementation commits and P4-specific CI evidence exist. P2/P3 verification remains unchanged.


## P1 and P2 execution decision and verification (2026-12-30)

**P1 — DeviceTensor lifetime, allocator and budget hardening: PASS at the component/CI gate.**  
P1 is defined as the ownership and memory-safety foundation required before resident operators can be composed:
- DeviceTensor owns its buffer and exposes idempotent `close()`; close destroys the underlying buffer and invokes its release callback once.
- Tensor metadata validates positive dimensions, supported numeric dtype and exact byte count.
- Every tensor records its owning device identity; cross-device use and use-after-close are rejected.
- DeviceTensorFactory validates factory state, rolls back reservations if buffer creation fails, and makes upload/readback explicit.
- Vulkan backend accounts resident tensors, scratch buffers and cached weights against an aggregate safe allocation limit; it reserves runtime headroom, bounds storage bindings, and evicts eligible cached weights under pressure.
- Forced Vulkan fails closed when adapter/memory admission is unsafe.

**P1 evidence in the current branch:** `src/sifo/runtime/device_tensor.py`, `tests/test_device_tensor.py`, and the allocator/budget cases in `tests/test_vulkan_defaults.py` (including aggregate-budget rejection, guarded scratch growth, live-free-VRAM admission, UMA/discrete budget policy, and resident-cache allocation pressure). These tests were included in the successful full Python suite on commit `974dd5b5a3258efa0218b30e1f72ad1f1f4db615`: **609 passed, 2 skipped**. This is a software/CI component gate, not a claim of physical-GPU leak qualification.

**P2 — Device operator API and resident tiled projection: PASS.**  
P2 provides the resident DeviceTensor operator surface (RMSNorm, SiLU, add/multiply, RoPE and MatMul) plus ordered tiled projection for FP32/BF16 weight shards. The resident chain and projection tests assert CPU numerical parity and no intermediate readback; one explicit output readback is allowed for comparison.

**P2 exact CI evidence:**
- Commit: `974dd5b5a3258efa0218b30e1f72ad1f1f4db615`
- Workflow run: [52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033)
- Python suite: **609 passed, 2 skipped**
- OLMo 3 CPU reference parity: **1 passed**
- wgpu Vulkan shader/dispatch smoke: **1 passed**
- Vulkan smoke used Mesa software Vulkan with `SIFO_VULKAN_ALLOW_SOFTWARE=1`; it is not physical GPU qualification.

**Execution order and gate:** P1 is the prerequisite and is recorded PASS at the component/CI level; P2 is recorded PASS with the exact run above. No P1/P2 source rewrite is required merely to restate these already-verified results. P3/P4 work must continue to preserve the same ownership, budget, residency and fail-closed contracts. If a later code change touches P1/P2 runtime paths, rerun the relevant unit tests, full Python suite and Vulkan smoke on that new commit before retaining PASS.

**Status boundary:** This verification does not mean OLMo 3's complete generation graph is GPU-resident. Full transformer-layer integration remains P4; final logits/sampling remain P5; physical-GPU qualification remains P6.


## P0/P1 complete audit reconciliation (2026-12-30)

This dated audit supersedes older phase-direction notes above. It does not change source code or infer completion from a later phase's name.

### P0 — PARTIAL

Verified:
- Static host/device ownership and transfer map exists in `VULKAN-P0-TRANSFER-AUDIT.md`.
- First-pass call/byte counters and prefill/decode labels exist.
- Counter unit tests and required-Vulkan fail-closed regression tests are present on the P2 verified commit.
- Exact CI evidence: commit `974dd5b5a3258efa0218b30e1f72ad1f1f4db615`, run [52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033), Python **609 passed, 2 skipped**.

Not yet verified:
- Complete accounting of specialized cached/tiled projection and weight upload paths.
- Queue wait/synchronization time, per-operator latency, peak host staging, peak resident allocation and host KV memory.
- Reproducible checkpoint-backed prefill plus multi-token decode measurements and a saved raw profile.
- Sampling-specific attribution and end-to-end per-generation transfer totals.

**P0 exit gate remains open.** The static map and first-pass telemetry are useful completed sub-deliverables, not the complete measured baseline.

### P1 — PARTIAL (component coverage passes; full lifetime gate is not proven)

Verified in source/tests:
- DeviceTensor validates positive shape, numeric dtype and exact byte length.
- Device identity and use-after-close checks exist.
- Close is idempotent and destroys the owned buffer; factory upload failure rolls back its reservation.
- Backend tracks resident tensor bytes together with cached weights and scratch buffers, applies a live-memory-derived budget/reserve, bounds storage bindings, and guards allocations.
- Unit tests cover upload/readback, wrong-device and invalid metadata, closed-factory behavior, aggregate allocation rejection, live-free-memory policy, UMA/discrete policy and cache pressure.
- These tests are present on the successful full Python suite at commit `974dd5b5a3258efa0218b30e1f72ad1f1f4db615`, run [52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033).

Gaps against the written P1 acceptance criteria:
- `DeviceTensor` documents that callers must retire queued work before `close()`, but the handle itself does not track in-flight submissions or completion tokens. No test proves that closing a tensor referenced by queued GPU work is safely deferred/rejected.
- No test proves allocation accounting returns to baseline after repeated graph execution, cancellation, exception and backend shutdown with outstanding tensor handles.
- `DeviceTensorFactory.close()` marks the factory closed but does not enumerate/close outstanding caller-owned tensors; backend shutdown destroys the device, but outstanding-handle accounting and orderly retirement are not separately qualified.
- The three tests in `tests/test_device_tensor.py` do not cover those in-flight/cancellation/shutdown cases.

**P1 exit gate remains open.** The component tests pass, but the design's in-flight lifetime and repeated-execution/cancellation accounting requirements are not fully demonstrated. Do not report P1 as unconditionally PASS until these tests and lifecycle behavior are implemented and verified.

### Current phase ledger

| Phase | Audit verdict | Evidence / outstanding gate |
|---|---|---|
| P0 | PARTIAL | Static map + first-pass counters tested; full checkpoint runtime profile and latency/peak-memory attribution missing |
| P1 | PARTIAL | Metadata/ownership/budget components tested; in-flight retirement and repeated cancellation/shutdown accounting missing |
| P2 | PASS | Resident operator and tiled projection CI gate |
| P3 | PASS | Isolated DeviceKVCache/GQA component CI gate |
| P4 | PASS — synthetic Mesa graph | Four-layer DeviceTensor graph, final RMSNorm, incremental prefill/decode parity, and zero in-graph readback; full-checkpoint qualification remains open |
| P5 | IN PROGRESS | Resident DeviceTensor sampling entry point and Mesa smoke assertion committed; GPU vocabulary projection and full generation integration remain open |
| P6 | Not started | Full-checkpoint and physical-GPU qualification |

### Reproducible CI reference

- Full Python suite: `python -m pytest -q`
- P0 telemetry tests: `python -m pytest -q tests/test_vulkan_transfer_stats.py`
- P1 tensor tests: `python -m pytest -q tests/test_device_tensor.py`
- P1/P0 backend policy tests: `python -m pytest -q tests/test_vulkan_defaults.py`
- Vulkan smoke (Mesa software driver in CI): `WGPU_BACKEND_TYPE=Vulkan SIFO_RUN_VULKAN_SMOKE=1 SIFO_VULKAN_ALLOW_SOFTWARE=1 python -m pytest -q tests/test_vulkan_native_smoke.py`

The successful run above verifies the full Python suite and Vulkan smoke on its exact commit. This audit does not claim those same results were rerun on the documentation-only commit. Physical-GPU qualification remains separate.

## P0/P1 re-check execution record (2026-12-30)

This section is the latest audit status and supersedes earlier contradictory phase notes. Scope remains limited to `sifo-ai-native-004`.

### P0 — PARTIAL; runtime exit gate still open

- Static transfer ownership map remains valid.
- Upload/readback call and byte counters, phase/operator attribution, synchronous operator latency, and blocking queue-wait counters exist in the Vulkan backend. Unit tests cover counter aggregation and timing counter shape.
- Required-Vulkan fail-closed regression coverage is present.
- Specialized cached/tiled weight paths still lack complete per-operator/per-phase byte accounting.
- Sampling-specific attribution, peak host staging/device allocation/host KV metrics, and a reproducible full-checkpoint prefill + multi-token decode profile are still missing.

Do not confuse counter unit tests with a measured model-generation baseline. P0 remains PARTIAL until the raw runtime profile is recorded with checkpoint identity, prompt/token count, adapter/driver, precision and command.

### P1 — PARTIAL; lifecycle coverage expanded, CI pending

Current source already waits for queue completion before tensor destruction. Factory shutdown also waits once and retires all live handles, and allocation callbacks release accounting on close. Existing tests cover close ordering, factory shutdown, fail-closed behavior when queue completion is unavailable, and open/preclosed tensor accounting.

Added commit `2f0c1f9d648ad249c71611476c3a46f39bcb3f10` with a regression test for 25 repeated allocation/close cycles, simulated cancellation cleanup via `finally`, queue-wait ordering/count, and per-cycle allocation/release balance. Documentation now distinguishes this deterministic lifecycle test from full OLMo inference cancellation.

**Verification status:** the new test and audit documentation are committed, but no CI result for the new head has yet been observed. P1 remains PARTIAL until the exact commit's Python suite and Vulkan smoke pass, and backend shutdown/cancellation coverage is confirmed. Do not claim physical-GPU lifetime qualification from software CI.

### Current action boundary

P0 measurement remains blocked on a checkpoint-backed runtime profile and complete specialized-weight accounting. P1's next gate is the newly added deterministic lifecycle regression plus exact-commit CI. P2 and P3 retain their previously recorded component-level PASS; this re-check does not change their scope or claim full OLMo graph residency.

## P0/P1 implementation pass — 2026-12-30

Code changes on `sifo-ai-native-004`:
- P0: separate phase/operator counters for cached packed-weight uploads and streamed tiled-weight uploads.
- P0: backend-accounted peak device allocation bytes, observed host staging high-water samples, current/peak host KV bytes, and separate `sampling_prefill` / `sampling_decode` attribution.
- P1: per-tensor lifecycle lock; atomic allocation + live-handle registration; factory shutdown outside the factory lock to prevent lock inversion; safe retry after queue-wait failure.
- Tests: telemetry attribution/high-water tests; concurrent double-close; allocation-vs-shutdown race; concurrent tensor/factory close; repeated cleanup/accounting tests.

**CI gate:** verify the newest branch-head Actions run, not an intermediate push run (GitHub cancels superseded runs). Do not mark P0/P1 complete until the exact final head passes Python and Vulkan CI.

**Remaining external qualification:** P0 still needs a reproducible real-checkpoint prefill + multi-token decode profile on the intended target runtime. P1 still needs physical-GPU repeated-inference/cancellation lifetime evidence. Software Vulkan CI cannot supply either hardware-specific claim.

## P4 DeviceTensor OLMo 3 graph verification — 2026-12-30

**Phase result: PASS for the synthetic four-layer graph on Mesa software Vulkan.** This record supersedes the older P2-only action-boundary notes above; the active workstream was explicitly changed to P4.

Implemented and verified:
- `OLMo3DeviceGraph` connects Q/K/V projections, Q/K RMSNorm, RoPE, resident FP16 K/V cache, GQA attention, output projection, post-attention RMSNorm, residual, gate/up projections, SiLU, elementwise product, down projection, post-feedforward RMSNorm, residual, and final model RMSNorm.
- Projection uses `SQLiteNativeOLMo3Model.linear_device()` with bounded BF16 row tiles and resident Vulkan MatMul. The smoke fixture supplies deterministic BF16 tiles through an in-memory range-reader stand-in; it does not claim full on-disk checkpoint qualification.
- One-shot three-token prefill matches the CPU reference.
- Incremental two-token prefill followed by a one-token decode matches the same CPU reference while reusing the device KV state.
- Readback counters remain unchanged during both complete graph executions. Readback occurs only at explicit test-oracle boundaries.
- The graph resets KV state after a failed forward and closes request-owned KV buffers and tensors.

### Exact-commit CI evidence

- Commit: `a68994d510d28a2fc7be1bb68564feef0a6efca7`
- Actions run: [52732335966](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52732335966)
- Overall conclusion: **SUCCESS — 3/3 jobs**
- Python suite: **649 passed, 2 skipped**
- Mesa software Vulkan graph/operator smoke: **1 passed**
- OLMo 3 Transformers CPU-reference parity: **1 passed**

The debugging changes corrected missing architecture fields in the synthetic fixture, added final RMSNorm to the resident graph, and made the CPU oracle consume the same BF16-rounded weights as the Vulkan projector.

### P4 scope boundary

P4 is complete at the graph/component level verified above. This is **not** end-to-end GPU-resident inference acceptance. The Vulkan graph test uses a synthetic four-layer model and an in-memory tile source stand-in, not the pinned OLMo 3 1B SQLite checkpoint. Physical-GPU qualification, full-checkpoint SQLite streaming/parity, token embeddings, GPU vocabulary logits and sampling, and full prompt-to-text generation remain outside this P4 result and must not be inferred from the Mesa software run.

## P5 — PASS (resident generation and sampling)

**Verified commit:** `2b941c03c9f5af501dfe7379397a2bad713725df`  
**GitHub Actions:** [52739628379](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52739628379)

P5 is complete for the documented synthetic/CI acceptance scope. The implementation includes:

- Device-resident final-position extraction from the normalized hidden-state tensor.
- SQLite-streamed output-head projection (`lm_head.weight`, including tied embedding weights where configured) into resident FP32 logits.
- Vulkan-resident sampling with scalar token-ID readback only.
- Prompt prefill, repeated one-token decode, KV reuse, output-head projection and sampling integrated in `generate_device()`.
- Per-phase telemetry for prefill, decode, vocabulary projection and sampling.
- Deterministic CPU-reference token parity in the Mesa Vulkan smoke test.

All three CI jobs passed: Python/lint (**650 passed, 2 skipped**), Mesa software Vulkan smoke, and OLMo 3 Transformers reference parity. This is software-Vulkan qualification of the P5 scope, not physical-GPU qualification.

## P6-SOFTWARE — PASS (full pinned OLMo 3 checkpoint)

**Verified source commit:** `d0d33b5a231d31917df27c1c819a10f3a262ddef`  
**GitHub Actions:** [52750533197](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52750533197)

- Full pinned OLMo 3 1B Stage 4 Instruct SQLite checkpoint exercised on Mesa Vulkan (llvmpipe).
- All 16 transformer layers passed CPU-reference parity.
- Final hidden-state max absolute error: 0.00206852; logits max absolute error: 0.00086212; tolerance rtol/atol 0.01.
- Five generated token IDs matched the CPU reference.
- Missing-kernel, allocation, dispatch and device-loss fault injection passed fail-closed checks; no CPU model-arithmetic retry occurred.
- Repeated sessions, cancellation and exception cleanup passed.
- Token-level upload/readback, dispatch and queue-wait telemetry passed.

The recorded five-token Mesa run took 100.73 seconds (approximately 0.04964 tokens/s), with 5,278 dispatches, 12,791,750,968 upload bytes and 20 readback bytes. These are software-driver measurements, not physical-GPU performance claims.

**P6-SOFTWARE is PASS. Physical-GPU qualification remains NOT_RUN.** It is a separate hardware validation and is not required to relabel the software result.

## Remaining work after P6

- P0 remains PARTIAL until a reproducible full-checkpoint prefill + multi-token decode profile is captured with complete per-operator/per-phase transfer attribution and peak memory metrics.
- P1 remains PARTIAL until the exact current branch-head Python and Vulkan CI results, plus the required lifecycle coverage, are verified together.
- Physical Vulkan GPU qualification remains NOT_RUN until tested on compatible physical hardware.
- Weight streaming/cache performance and GPU residency should be improved only with parity, memory-pressure and fail-closed regression coverage.

The adapter policy is unchanged: use a compatible physical Vulkan GPU first; only when none is available, use Mesa Lavapipe/llvmpipe. If neither is available or Vulkan fails, fail closed. Do not silently use CPU model arithmetic, OpenGL or SwiftShader.
