# P5 / P6 Execution Contract — OLMo 3 Vulkan

**Target repository:** `realsifocopypaste333/sifo-ai-model`  
**Target branch:** `sifo-ai-native-004`  
**Design baseline:** `797e3c00d45101e80b8bfd4e7ee7b0d10dd89910`  
**P4 code baseline:** `a68994d510d28a2fc7be1bb68564feef0a6efca7`

This document locks the existing P5/P6 phase definitions in
`docs/VULKAN-MAX-EXECUTION-PLAN.md`. It does not expand scope or redefine
P4. P4 remains accepted only for the synthetic four-layer DeviceTensor graph
on Mesa software Vulkan.

## Non-negotiable constraints

- Preserve the OLMo 3 1B Stage 4 Instruct checkpoint contract, SQLite as the
  canonical model store, the existing DeviceTensor graph, and the P4 CPU
  reference parity boundary.
- Do not replace wgpu/WGSL-on-Vulkan, change model architecture/tokenizer,
  add another authoritative model store, or introduce CPU arithmetic fallback
  when Vulkan is required.
- Keep all intermediate activations, logits, and KV state resident on the
  selected Vulkan device. Host work is limited to SQLite/checksum reads,
  bounded staging, tokenization/control flow, RNG value generation, and the
  explicitly documented token-ID output boundary.
- No routine logits or activation readback is permitted.

## P5 — GPU final logits and sampling

**Phase goal:** extend the P4 resident OLMo 3 layer graph through vocabulary
logits and token selection. The phase exit gate is multi-token generation
whose only normal device-to-host output is the selected token ID.

### Ordered implementation

1. **Final hidden-state contract**
   - Consume the final-normalized DeviceTensor returned by P4.
   - For prefill, select only the final prompt position on-device; do not
     read back the sequence or project every prompt position unnecessarily.
   - For decode, consume the single newest hidden-state row.
   - Keep tensor shape, dtype, device identity, and ownership explicit.

2. **Vocabulary projection**
   - Resolve the output head exactly from the pinned checkpoint configuration:
     use `lm_head.weight`, or `model.embed_tokens.weight` when embeddings
     are tied.
   - Reuse `SQLiteNativeOLMo3Model.linear_device()` and its bounded SQLite
     row-tile staging; do not materialize the full vocabulary matrix in host RAM
     or require the entire output head to fit in VRAM.
   - Return FP32 logits as a DeviceTensor on the same Vulkan device.
   - Preserve source BF16 tile semantics and compare against the CPU reference
     using the exact BF16-rounded weights.

3. **Resident sampler**
   - Add a DeviceTensor-input sampling entry point using the existing Vulkan
     sampling kernel/contract; logits must not be uploaded from NumPy.
   - Keep temperature, repetition penalty, Top-K, Top-P, and categorical
     selection semantics aligned with the current sampler.
   - Define deterministic test behavior through an explicit random input.
   - Keep token-history metadata on the host only as small control data; upload
     only the bounded repeat-token indices needed by the sampler.
   - Produce a one-element device token-ID result. Read back only that scalar
     token ID at the generation boundary.

4. **Generation integration and telemetry**
   - Connect P4 graph output -> last-position extraction -> tiled output-head
     projection -> resident sampler -> scalar token-ID readback.
   - Exercise prefill followed by repeated one-token decode while reusing the
     same KV state.
   - Attribute vocabulary projection, sampling, upload/readback bytes, dispatch
     count, queue waits, and peak allocation to P5 telemetry.
   - Fail closed for missing kernels, invalid vocabulary metadata, unsupported
     sampling parameters, allocation failures, and dispatch errors.

### P5 test order and exit gate

Run the following order, using Mesa software Vulkan first:

1. CPU-only unit tests for output-head selection, tied embeddings, tile bounds,
   last-position selection, sampler parameter validation, and ownership.
2. Mesa/lavapipe Vulkan shader compile and operator smoke tests with
   `WGPU_BACKEND_TYPE=Vulkan SIFO_RUN_VULKAN_SMOKE=1
   SIFO_VULKAN_ALLOW_SOFTWARE=1`.
3. DeviceTensor tests proving logits never cross to host before sampling and
   that only the one-token result is read back.
4. CPU-reference parity for logits and deterministic sampling, including
   temperature zero, Top-K, Top-P, repetition penalty, and edge vocabulary
   dimensions.
5. Multi-token synthetic prefill/decode integration and regression suite.

**P5 PASS requires:** resident output-head logits, resident sampling, exact
CPU-reference parity within documented dtype tolerances, multi-token decode,
zero routine logits/activation readback, scalar token-ID-only output, and all
required CI jobs green on the exact commit.

Mesa software Vulkan is a correctness/portability target only. It must be
reported as software-driver coverage, never as physical-GPU acceleration or
hardware qualification. P5's explicit smoke-test path uses the software opt-in;
P6's normal runtime policy is physical-Vulkan-first and automatically permits
Mesa Lavapipe/llvmpipe only when no usable physical Vulkan adapter exists.
Other software adapters remain rejected.

## P6 — Full-checkpoint and software-Vulkan qualification (P6-SOFTWARE)

**Phase goal:** qualify the unchanged P5 execution path on the pinned real
OLMo 3 1B Stage 4 Instruct SQLite checkpoint using Mesa software Vulkan
(Lavapipe/llvmpipe) as the required deterministic test device. This is the
user-selected P6 target; a physical GPU is explicitly out of scope for this
phase. P6 does not introduce new model features or alter P5.

### Ordered qualification

1. Verify checkpoint identity, config, tensor inventory, tokenizer assets,
   SQLite chunk metadata, checksums, and output-head/tied-embedding metadata.
2. Run full-checkpoint prefill and multi-token decode from SQLite-backed
   bounded tile reads; do not substitute synthetic in-memory weights.
3. Compare intermediate layer outputs, final hidden states, logits, and
   deterministic generated-token sequences against the pinned CPU reference.
4. Run on a named Mesa software Vulkan adapter with the software-adapter test
   opt-in enabled. Record backend type, Mesa/LLVM driver, adapter identity,
   Vulkan API/runtime versions, device limits, memory budget, checkpoint
   identity, precision, prompt and generation settings. Keep production's
   default rejection of software adapters unchanged.
5. Prove forced Vulkan fails closed on injected missing-kernel, allocation,
   dispatch, and device-loss failures; no CPU model-arithmetic fallback.
6. Record warm/cold prefill latency, decode p50/p95 latency, tokens/second,
   peak host RSS, host staging high-water, device allocation/peak, KV/logits
   memory, upload/readback bytes per generated token, dispatches and queue waits.
   Label every measurement as software-driver performance, never hardware speed.
7. Publish reproducible commands, raw test outcomes, parity tolerances, and a
   benchmark report that separates Mesa software results from physical-GPU
   results.

**P6-SOFTWARE PASS requires:** full SQLite checkpoint prompt-to-text generation,
intermediate-layer and final CPU-reference parity, Mesa software-Vulkan execution,
fail-closed behavior, bounded memory/streaming, lifecycle/cancellation correctness,
and a complete reproducible software-driver qualification report. Physical-GPU
execution and hardware-acceleration claims are not P6-SOFTWARE requirements.

## Phase boundaries

- P5 is implementation plus synthetic/CI correctness. It does not claim
  full-checkpoint or physical-GPU acceptance.
- P6-SOFTWARE is qualification of the unchanged P5 architecture on the real
  checkpoint and Mesa software Vulkan. Physical-GPU qualification is a separate
  future hardware phase, not a blocker or claim for this user-selected scope.
- P4 remains unchanged and must continue passing its existing regression tests.


## P5 implementation and CI verification — 2026-12-30

P5 implementation is complete on this branch.

- `OLMo3DeviceGraph.select_last_position()` copies only the final normalized
  hidden-state row with a GPU-to-GPU buffer copy.
- `OLMo3DeviceGraph.project_logits()` streams the selected output head
  (`lm_head.weight`, or tied `model.embed_tokens.weight`) through the
  existing bounded SQLite `linear_device()` projector. BF16 source tiles
  remain BF16 on the Vulkan path where alignment permits.
- `OLMo3DeviceGraph.sample_next_token()` performs resident sampling and reads
  back only the scalar token ID. It supports a true-vocabulary bound.
- `SQLiteNativeOLMo3Model.generate_device()` wires prompt embedding upload,
  resident prefill, repeated one-token decode, KV reuse, output-head projection,
  sampling, and token-ID-only output into one generation API.
- `create_device_graph()` now uploads and passes the final RMSNorm vector
  required by the P4 graph constructor.
- P5 telemetry phases identify prefill, decode, vocabulary projection, and
  sampling transfers and operator work.

### P5 verification

Verified on commit `2b941c03c9f5af501dfe7379397a2bad713725df` by GitHub
Actions run `52739628379`:

- Python/lint job: **650 passed, 2 skipped**; all lint checks passed.
- Mesa software Vulkan smoke: **1 passed**, including the synthetic
  multi-token P5 generation and CPU-reference token parity test.
- OLMo 3 Transformers reference-parity job: **passed**.
- All three required CI jobs: **success**.

The Vulkan job explicitly used Mesa software Vulkan. This proves shader,
operator, and synthetic P5 correctness on the software Vulkan target; it is
not a claim of physical-GPU acceleration or qualification.

P5 status: **PASS** for the synthetic/CI acceptance scope defined above.
P6 remains separate and still requires the pinned full SQLite checkpoint and
a compatible physical Vulkan GPU. P4 architecture and reference-parity
boundaries remain unchanged.

## P6-SOFTWARE evidence and remaining gates — 2026-12-30

**Status: PARTIAL PASS.** The full-checkpoint Mesa software-Vulkan workflow
passed on source commit `30bdf47345800910047d2109c079863f789fe62e`,
GitHub Actions run
[52743239738](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52743239738).
This run is evidence for the software-Vulkan scope only; it is not evidence
that every P6-SOFTWARE exit criterion below has passed.

Verified by the uploaded run artifact:

- Pinned checkpoint revision
  `927c7e727f830e647007195de7c3cdb6508b5d87`; 179 weight tensors, 13
  assets, 192 verified SQLite storage entries, 12 upstream SHA-256 checksums,
  and tokenizer vocabulary size 100278.
- SQLite integrity check passed with no foreign-key violations.
- Mesa Vulkan backend selected a CPU/software adapter
  (`llvmpipe (LLVM 22.1.2, 256 bits)`); backend type was Vulkan.
- Full-checkpoint prompt prefill produced hidden-state parity
  (shape 4 x 2048; max absolute error 0.0008011) and logits parity
  (vocabulary size 100278; max absolute error 0.0006838) against the CPU
  reference at rtol/atol 0.01.
- Two generated token IDs matched the CPU reference:
  `[10552, 279]`; generated text was ` explain the`.
- Runtime counters reported zero host KV bytes, zero peak host KV bytes,
  and zero model-cache runtime fallbacks. The generation boundary read back
  only two scalar token IDs (8 bytes total). Separate hidden-state/logits
  readbacks in this acceptance script are deliberate CPU-parity instrumentation,
  not the normal generation boundary.
- Peak process RSS was 747995136 bytes; peak host staging was 8388608 bytes;
  peak accounted device buffers were 10863200 bytes; elapsed time was about
  145.91 seconds. These are software-run observations, not hardware benchmarks.

**Already passed — leave intact:** checkpoint import/integrity, full-checkpoint
software-Vulkan execution, final hidden/logits parity, two-token deterministic
generation parity, host-KV-zero check, no-runtime-fallback check, and the
workflow run above. Do not rerun this successful acceptance job merely to
restate its result.

**Follow-up implementation on the current branch:**

- `OLMo3CPUReferenceGraph.prefill_tokens()` and `OLMo3DeviceGraph.forward()` now expose synchronous per-layer parity hooks. The full-checkpoint acceptance runner captures and compares all 16 pre-final-normalization layer outputs.
- Normal backend selection now requests physical Vulkan first and Mesa Lavapipe/llvmpipe second; non-Mesa software adapters are rejected. CLI CPU model-arithmetic fallback is disabled when Vulkan selection fails.
- Unit tests now cover physical-first/Mesa-second selection, rejection of SwiftShader, CPU fallback rejection, injected Vulkan fault propagation, cancellation state reset, and callback exception cleanup.
- The full-checkpoint runner now records cold/warm prefill, decode-forward and sampling latency samples, throughput, transfer bytes, dispatches, queue waits, and memory high-water observations.

**Current full-checkpoint acceptance runner:**

- Injects missing-kernel, allocation, dispatch and device-loss failures against the real SQLite-backed model path while guarding CPU projection entry points; each failure must preserve resident-tensor accounting.
- Runs a repeated successful generation session, a telemetry-callback exception after prefill, and pre-cancelled generation; resident tensor bytes must return to the same baseline.
- Captures cold/warm prefill, decode-forward and sampling latency samples, wall/measured-operation throughput, and per-token transfer-byte, dispatch-count and queue-wait attribution, plus memory high-water values.
- Compares all 16 pre-final-normalization transformer-layer outputs, plus final hidden states, logits and deterministic generated tokens.

The earlier run `52743239738` remains historical evidence for the partial pass only. The follow-up implementation is not accepted until the exact current commit's P6 workflow passes and its uploaded artifact contains all 16 layer matches, four fault-injection passes, stable lifecycle accounting, and a sufficiently sampled benchmark. No physical-GPU test is requested or implied by this software-only phase.
