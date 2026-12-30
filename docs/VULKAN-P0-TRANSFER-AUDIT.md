> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

# P0 CPU↔GPU Transfer Audit

**Status:** PARTIAL — static source audit complete; runtime byte/count instrumentation and benchmark capture remain pending.  
**Branch:** `sifo-ai-native-004`  
**Design:** [Vulkan Max execution plan](VULKAN-MAX-EXECUTION-PLAN.md)  
**Scope:** Read-only source audit. No inference implementation was changed by this audit.

## Executive finding

The runtime has two different execution surfaces:

1. `VulkanBackend` exposes resident `DeviceTensor` operators, including resident MatMul and device-operator dispatch.
2. The current `OLMo3CPUReferenceGraph` still passes NumPy arrays through the graph. The NumPy overloads of Vulkan operators stage those arrays to GPU, dispatch, and return NumPy results. The graph's KV cache is also NumPy-backed.

Therefore the current model graph is **Vulkan-compute with host-mediated operator boundaries**, not a DeviceTensor-chained GPU-resident graph. The resident MatMul foundation is real, but this graph does not yet route its activations through that API.

## Source evidence and boundary map

| Stage | Current representation / owner | GPU work | Host boundary / finding |
|---|---|---|---|
| Tokenization and prompt IDs | Python/CPU | None | CPU by design |
| Embedding lookup | NumPy array from SQLite-backed model | No device-resident embedding lookup in the graph path | `_forward_token_impl` calls `model.embedding_row(token_id)`; host array becomes initial hidden state |
| Q/K/V projections | NumPy inputs and NumPy outputs | Vulkan projection kernels through `linear` / `linear_many` | Each projection uses NumPy overloads; inputs are uploaded and results read back |
| Q/K RMSNorm | NumPy | Vulkan RMSNorm kernel | NumPy overload returns host array |
| V reshape / data movement | NumPy | None | Host reshape and array operations |
| RoPE | NumPy Q/K and NumPy frequency array | Vulkan RoPE kernel | NumPy overload uploads inputs and reads Q/K outputs back |
| KV append and storage | `OLMo3KVCache` NumPy arrays (FP16 by default) | None for cache ownership/update | `append` writes K/V into host arrays |
| GQA attention | NumPy query and host K/V spans | Vulkan attention kernel | Host K/V spans are packed to FP16/uint32 and uploaded for attention; attention output returns to host |
| Attention output projection | NumPy | Vulkan projection kernel | Host input/output boundary repeats |
| Post-attention norm and residual | NumPy | Vulkan norm / binary kernels | Each NumPy operator call stages and reads back |
| MLP gate/up/down | NumPy | Vulkan projections, SiLU, multiply | Each operator returns NumPy; host-side graph composes results |
| Final norm | NumPy | Vulkan RMSNorm kernel | Result read back to host |
| Vocabulary/logits projection | NumPy hidden, NumPy logits output | Vulkan tiled weighted MatMul | Each vocabulary tile result is copied into host `output` array |
| Sampling | NumPy logits | Vulkan sampling kernel | Full logits are already host-resident and uploaded for sampling; selected token ID returned to CPU |
| Detokenization / response | CPU | None | CPU by design |

## Important implementation details

### DeviceTensor support is not yet graph residency

- `device_tensor.py` provides explicit `upload`, `empty`, and `readback` operations.
- `VulkanBackend.matmul_device` accepts resident `DeviceTensor` inputs and returns a `DeviceTensor`; its implementation dispatches directly against the buffers.
- The backend also has device variants for several elementwise operators and RMSNorm.
- However, `OLMo3CPUReferenceGraph._project`, `_forward_token_impl`, `logits`, and the helper operators are typed and composed around NumPy arrays. The graph does not carry DeviceTensor handles from one transformer node to the next.
- The presence of a resident operator API therefore must not be reported as end-to-end graph residency.

### KV cache is host-resident

`OLMo3KVCache` allocates `np.empty` arrays for keys and values, appends with NumPy assignment, and exposes NumPy spans to attention. The Vulkan attention path converts those spans to FP16 packed host arrays before dispatch. This confirms host KV payload ownership and repeated host-to-device transfer for attention.

### Sampling boundary

The current graph constructs a host NumPy logits vector across vocabulary tiles. `sample_logits` then receives that vector and dispatches the sampling shader. The selected token ID is returned as a Python integer. This is not yet the target design of GPU-resident logits followed by only token-ID readback.

### CPU model-arithmetic fallback audit — current branch check

The current branch source was re-checked after the earlier historical audit note. No `auto_fallback_to_cpu` retry path or CPU-inference retry branch was found in `ollama_native_bridge.py` or `ollama_native_executor.py`; the CLI explicitly rejects CPU model arithmetic when Vulkan is required/unavailable. The absolute backend rule is now physical Vulkan first, automatic Mesa Lavapipe/llvmpipe when no compatible physical Vulkan GPU exists, and fail-closed if neither Vulkan path can run safely. CPU model arithmetic is forbidden. Keep regression tests that prove these conditions on every branch-head CI run.

## P0 measurement gap

This is a **static source audit**, not a measured runtime profile. Existing backend statistics include counters for upload/readback bytes and dispatches, but this audit did not execute a checkpoint-backed generation and did not collect:
- upload/readback call counts by operator;
- upload/readback bytes by operator and phase (prefill vs decode);
- synchronization/wait time and per-operator latency;
- peak host staging bytes, peak resident tensor bytes, and KV host bytes;
- complete generation totals over a reproducible prompt and token count.

The P0 exit gate is not met until an instrumented, reproducible run records these measurements. A software Vulkan run must be labeled separately from a physical GPU run.

## Recommended next actions

1. Add structured transfer events/counters at the shared upload/readback and operator dispatch boundaries, with operator and phase labels.
2. Add a deterministic test using fake queues/backends that asserts exact upload/readback counts and bytes for a small operator sequence.
3. Run a checkpoint-backed prefill plus multi-token decode profile and save the raw machine-readable summary.
4. Confirm bridge fallback behavior under required Vulkan and add a regression test that required mode fails closed.
5. Use the measured baseline to prioritize P1/P2; do not start claiming residency based only on DeviceTensor unit tests.

## P0 checklist

- [x] Identify the graph's current NumPy/DeviceTensor execution surfaces.
- [x] Map CPU/GPU ownership for embedding, projections, normalization, RoPE, KV, attention, MLP, logits and sampling.
- [ ] Instrument upload/readback counts and bytes by operator.
- [ ] Capture reproducible prefill/decode measurements.
- [ ] Verify required-Vulkan fail-closed behavior with a regression test.

**P0 status: PARTIAL.** Static transfer map is documented; quantitative runtime baseline is still outstanding.


## Transfer telemetry implementation (2026-12-30)

The first instrumentation slice is now committed:

- `VulkanBackend.set_telemetry_phase("prefill" | "decode")` labels subsequent transfer counters. The OLMo graph sets this at the start of `prefill_tokens` and `forward_token`.
- NumPy-backed Vulkan operator dispatch records tensor input upload calls/bytes and output readback calls/bytes by phase and operator.
- Explicit `DeviceTensor` upload/readback boundaries are counted.
- The legacy NumPy MatMul path records activation upload, streamed weight upload (when present), and output readback. Uniform/parameter uploads are tracked separately as `parameter_upload_bytes`.
- `cache_stats()` exposes the counters with the existing backend telemetry.
- Added `tests/test_vulkan_transfer_stats.py` for aggregation, phase separation, and invalid input handling.

Counter names include:
- Aggregate: `upload_calls`, `upload_bytes`, `readback_calls`, `readback_bytes`, `parameter_upload_bytes`.
- Per phase/operator: `transfer_{phase}_{operator}_{upload|readback}_{calls|bytes}`.

**Limitations / remaining work:**
- The backend now records synchronous operator-boundary latency and blocking queue-wait time by phase/operator. Unit coverage verifies aggregation, but no full-checkpoint runtime profile has yet validated these values end to end.
- Dense weight uploads performed through specialized cached/tiled projection paths still need a complete byte-level audit by operator/phase; `weight_uploads` remains a separate aggregate counter.
- Prefill/decode labels are applied at graph entry points. Prompt logits and sampling may inherit the current graph phase; sampling-specific attribution still needs its own phase label.
- Peak host staging, peak resident tensor allocation, and host KV payload high-water marks are not yet captured as a reproducible generation profile.
- This environment did not execute pytest locally. GitHub Actions push run is pending; results must be checked before declaring tests green.
- No full-checkpoint runtime profile has been collected, so P0 remains PARTIAL.

Commits:
- Backend transfer counters: `94f0292202b07ae25300c15150f29499987ffb41`
- Readback double-count correction: `28d28b624bdf14fcbd23b9d7cc4dd45611de65ce`
- MatMul transfer coverage: `596ee4cf17214099dbff50b68017409529638a0f`
- Graph prefill/decode phase labels: `48cf6f328563e37f719fe150e89f39e05a420095`
- Counter tests: `187781a09d7618e78ad6b9483245866a8026510e`


## Re-audit and evidence reconciliation (2026-12-30)

This section supersedes the earlier telemetry note that said the transfer-counter tests were still awaiting CI. The counter tests are present on the verified P2 CI commit and were included in its successful full Python suite.

### P0 checklist — current verified state

- [x] Static source map of NumPy and DeviceTensor paths, including embeddings, projections, normalization, RoPE, KV, attention, MLP, logits and sampling.
- [x] First-pass transfer counters for instrumented NumPy operator paths, explicit DeviceTensor upload/readback, and legacy MatMul; prefill/decode phase labels are applied by the graph.
- [x] Unit coverage for aggregation, byte/call counts, phase separation and invalid telemetry labels/inputs. `tests/test_vulkan_transfer_stats.py` is present on commit `974dd5b5a3258efa0218b30e1f72ad1f1f4db615` and included in its successful full Python suite.
- [x] Required-Vulkan fail-closed selection has regression coverage in `tests/test_vulkan_defaults.py` for unsafe initialization, explicit CPU conflict, and no silent CPU restart on dispatch failure. These tests were included in the same successful full Python suite.
- [ ] Complete audit of every specialized cached/tiled projection upload path and attribution of weight-transfer bytes by operator/phase.
- [ ] Queue wait/synchronization and per-operator latency measurements.
- [ ] Peak host staging, peak device resident allocation and host KV payload measurements.
- [ ] Reproducible checkpoint-backed prefill plus multi-token decode profile with raw machine-readable output, exact checkpoint/prompt/token count, adapter/driver and command.
- [ ] Sampling-specific phase attribution and a complete per-generation transfer summary.

### P0 CI evidence

The P0 transfer-counter and fail-closed regression tests are part of the full Python suite that passed on commit `974dd5b5a3258efa0218b30e1f72ad1f1f4db615`, workflow run [52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033): **609 passed, 2 skipped**. The earlier P0 instrumentation commit's own workflow run [52661825008](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52661825008) was cancelled; do not report that run as a pass. The later successful full-suite run is the evidence for the tests included at that commit.

### P0 verdict

**PARTIAL — instrumentation and regression-test slices are verified; the P0 quantitative runtime baseline is not complete.** No checkpoint-backed prefill/decode transfer profile or latency/peak-memory report is attached. Software Vulkan smoke is not a substitute for this profile or for physical-GPU qualification.


## P1 lifecycle re-check (2026-12-30)

The current branch source is more advanced than the earlier three-test summary:
- `DeviceTensor.close()` waits for submitted queue work before destroying the buffer and releases its allocation callback exactly once.
- `DeviceTensorFactory.close()` waits once when live tensors remain, retires all outstanding caller-owned handles, and releases their accounting.
- Tests now cover queue-idle-before-destroy ordering, factory shutdown with outstanding handles, fail-closed behavior when queue completion cannot be proven, and accounting for open/preclosed tensors.

A further regression test was added in commit `2f0c1f9d648ad249c71611476c3a46f39bcb3f10`: 25 repeated allocate/close cycles, simulated request-cancellation cleanup via `finally`, queue wait count, and allocation/release balance after each cycle. This is test source evidence only until CI runs on that exact commit.

Remaining P1 qualification:
- The test simulates caller cancellation cleanup; it is not a full OLMo graph cancellation test.
- Physical-GPU repeated inference/cancellation and device-memory high-water qualification remain unmeasured.
- Backend shutdown must continue to be exercised by the backend-level suite on the exact new commit.

**P1 verdict: PARTIAL pending CI for the new repeated-lifecycle regression and backend-level lifecycle verification.**


## P0/P1 implementation follow-up (2026-12-30)

### P0 telemetry code added

The latest implementation adds distinct phase/operator upload attribution for:
- `matmul_weight_cached`: packed weight buffers created directly from host data and retained in the resident weight cache.
- `matmul_weight_tiled`: streamed tile uploads through the bounded scratch buffer path.

The backend now also exposes:
- `peak_host_staging_bytes`: largest explicitly observed simultaneous NumPy input/weight staging sample at instrumented operator boundaries.
- `peak_device_buffer_bytes`: high-water mark of backend-accounted cached weights + resident DeviceTensor allocations + scratch buffers.
- `host_kv_bytes` and `peak_host_kv_bytes`: current and high-water host K/V allocation reported by the OLMo graph.
- Sampling phase labels `sampling_prefill` and `sampling_decode`, separate from transformer prefill/decode work.

These are instrumentation values, not yet a checkpoint-backed performance profile. The host-staging high-water value is the maximum observed staging sample at instrumented boundaries; it is not a process-wide RSS measurement. Peak device bytes are backend-accounted allocations, not a vendor driver's total VRAM usage.

### P1 lifecycle race fixes

- Individual tensor retirement is serialized with a per-handle lifecycle lock so concurrent `close()` calls cannot destroy or release the same allocation twice.
- Factory allocation and live-handle registration now happen under the same lock, preventing shutdown from missing a just-created buffer.
- Factory shutdown marks itself closed and snapshots live handles under lock, then waits/retires outside that lock. This avoids lock inversion with a concurrent caller-owned tensor close.
- A failed queue-completion wait reopens the factory for a safe retry and does not destroy buffers.

Regression tests cover concurrent double-close, allocation racing with factory shutdown, concurrent tensor/factory close, repeated lifecycle cleanup and accounting balance.

**Verification boundary:** these changes require the new head's Python suite and Vulkan smoke CI. P0 still requires a reproducible checkpoint-backed profile on the intended runtime/device. P1 physical-GPU lifetime qualification remains separate from CI.
