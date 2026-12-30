> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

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
P6-SOFTWARE is separately **PASS** for the pinned full SQLite checkpoint on
Mesa Vulkan, as recorded below. Physical-GPU qualification remains a separate
hardware validation and is NOT_RUN; it is not a prerequisite for the
P6-SOFTWARE result. P4 architecture and reference-parity boundaries remain
unchanged.

## P6-SOFTWARE final evidence — 2026-12-30

**Status: PASS — P6-SOFTWARE (Mesa software Vulkan scope).**

Verified on source commit
`d0d33b5a231d31917df27c1c819a10f3a262ddef`, GitHub Actions run
[52750533197](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52750533197).
The complete workflow, fail-closed/lifecycle regression suite, and evidence
artifact upload all succeeded.

- Full pinned OLMo 3 1B Stage 4 Instruct SQLite checkpoint verified.
- Backend: Vulkan; adapter: Mesa 26.2.4 / llvmpipe (LLVM 22.1.2, 256 bits).
- Intermediate parity: all 16 transformer layers passed. Final hidden-state
  max absolute error 0.00206852; logits max absolute error 0.00086212;
  rtol/atol 0.01.
- CPU-reference token parity: `[10552, 279, 1920, 315, 6968]`.
- Four injected faults passed: missing kernel, allocation failure, dispatch
  failure, and device loss. No CPU model-arithmetic fallback was invoked;
  resident tensor accounting returned to zero after each fault.
- Repeated successful generation, exception cleanup after prefill, and
  pre-cancelled generation passed; resident tensor accounting remained stable.
- Per-token upload/readback, dispatch and queue-wait attribution passed.

Measured Mesa software-driver results (not hardware performance):

- Cold/warm prefill: 36.17 s / 35.76 s.
- Decode-forward p50/p95: 13.15 s / 13.26 s (4 samples).
- Sampling p50/p95: 2.44 s / 2.47 s (5 samples).
- Five-token generation: 100.73 s; approximately 0.04964 tokens/s.
- 5,278 dispatches; 5 queue waits / 1,175 microseconds.
- Upload/readback bytes: 12,791,750,968 / 20.
- Peak host RSS/staging: 745,623,552 / 8,388,608 bytes.
- Peak accounted device buffers: 11,256,416 bytes.

The subsequent branch-head SIFO checks also passed: 670 tests passed, 2
skipped; real Vulkan shader/dispatch smoke and OLMo 3 reference parity passed.
This PASS is strictly P6-SOFTWARE Mesa coverage. Physical-GPU qualification
remains `NOT_RUN` and is not implied.
