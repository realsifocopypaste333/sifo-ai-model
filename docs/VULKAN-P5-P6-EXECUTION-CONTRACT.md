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

Mesa software Vulkan is a correctness/portability test target only. It must be
reported as software-driver coverage, never as physical-GPU acceleration or
hardware qualification. The existing production policy rejecting software
adapters remains unchanged; software is enabled only through the explicit
test/debug opt-in.

## P6 — Full-checkpoint and physical-GPU qualification

**Phase goal:** qualify the P5-complete execution path on the pinned real
OLMo 3 1B Stage 4 Instruct SQLite checkpoint and at least one compatible
physical Vulkan GPU. P6 does not introduce new model features or alter P5.

### Ordered qualification

1. Verify checkpoint identity, config, tensor inventory, tokenizer assets,
   SQLite chunk metadata, checksums, and output-head/tied-embedding metadata.
2. Run full-checkpoint prefill and multi-token decode from SQLite-backed
   bounded tile reads; do not substitute synthetic in-memory weights.
3. Compare intermediate layer outputs, final hidden states, logits, and
   deterministic generated-token sequences against the pinned CPU reference.
4. Run on a named physical Vulkan GPU with software-adapter opt-in disabled.
   Record adapter, vendor/device IDs, Vulkan API/driver, wgpu/runtime versions,
   device limits, memory budget, checkpoint identity, precision, prompt and
   generation settings.
5. Prove forced Vulkan fails closed on injected missing-kernel, allocation,
   dispatch, and device-loss failures; no CPU model-arithmetic fallback.
6. Record warm/cold prefill latency, decode p50/p95 latency, tokens/second,
   peak host RSS, host staging high-water, device allocation/peak, KV/logits
   memory, upload/readback bytes per generated token, dispatches and queue waits.
7. Publish reproducible commands, raw test outcomes, parity tolerances, and a
   benchmark report that separates Mesa software results from physical-GPU
   results.

**P6 PASS requires:** full SQLite checkpoint prompt-to-text generation,
CPU-reference parity, physical-GPU Vulkan execution, fail-closed behavior,
bounded memory/streaming, lifecycle/cancellation correctness, and a complete
reproducible qualification report.

## Phase boundaries

- P5 is implementation plus synthetic/CI correctness. It does not claim
  full-checkpoint or physical-GPU acceptance.
- P6 is qualification of the unchanged P5 architecture on real checkpoint and
  physical hardware. It must not silently expand into a redesign.
- P4 remains unchanged and must continue passing its existing regression tests.


## P5 implementation progress — 2026-12-30

The first implementation slice is committed: `sample_logits_device()` accepts
resident FP32 logits, uploads only bounded repeat-token metadata, dispatches the
existing Vulkan sample kernel without reading logits back, and returns a
one-element DeviceTensor token ID. The Mesa smoke test now asserts zero
readbacks during the sampling dispatch and reads back only the explicit scalar
result. Commits: `4d950849e252ff9653914a8f609be0600a74d065` and
`cb4dc2651c08c3224d7dadd377cb1695527fb379`.

This slice has now passed CI on the current branch head, but does not
complete P5. GPU vocabulary projection, last-prompt-position extraction,
end-to-end prefill/decode integration, and deterministic CPU-reference parity
remain required. Continue Mesa software Vulkan testing first; do not use this
result as physical-GPU qualification.


## P5 CI verification — 2026-12-30

Verified on branch head `b406fde7cd343ccf584ffc661f265dbeeb7a2133` by GitHub
Actions run `52733823400`: all three jobs passed. The Mesa software Vulkan
job executed `tests/test_vulkan_native_smoke.py` and reported `1 passed`; the
OLMo 3 CPU-reference parity job and the complete Python test/lint job also
passed. This validates the initial resident sampler entry point and its smoke
cases only. It is not P5 acceptance.

Remaining P5 work: connect the P4 final hidden state to on-device final-position
selection and bounded SQLite output-head projection; wire resident logits into
resident sampling; integrate prefill plus repeated one-token decode; add
comprehensive CPU-reference parity for Top-P, temperature, Top-K, repetition
penalty and edge cases; and prove the token-ID-only output boundary end to end.
P5 remains **IN PROGRESS**. The CI Vulkan run used Mesa software Vulkan; no
physical GPU performance or qualification claim is made.
