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

### CPU fallback policy needs reconciliation

The native bridge contains an exception path that can retry generation with the CPU graph when `auto_fallback_to_cpu` is enabled and a Vulkan error occurs before output. The design/specification requires forced/required Vulkan to fail closed. P1/P4 work must verify the exact production configuration and ensure a required-Vulkan mode cannot enter this retry path. Do not remove compatibility fallback without checking intended non-forced modes and existing tests.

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
