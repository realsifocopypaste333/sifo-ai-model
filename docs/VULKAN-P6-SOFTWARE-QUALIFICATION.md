> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

# P6-SOFTWARE — Mesa Vulkan qualification

**Target branch:** `sifo-ai-native-004`  
**Baseline commit supplied for this task:** `888da5be86752d33f89db6fe112c6a63a1cd3c43`  
**Scope:** software Vulkan qualification with Mesa Lavapipe/llvmpipe.

## Mandatory device-selection policy

1. Enumerate and prefer a usable physical Vulkan compute GPU.
2. If no usable physical Vulkan GPU exists, use Mesa Vulkan software rendering (Lavapipe; device information may identify it as llvmpipe).
3. Keep the execution backend Vulkan in both cases. Do not silently switch to OpenGL, CPU model arithmetic, SwiftShader, or another non-Vulkan backend.
4. A physical-GPU absence is the only condition that authorizes selecting the Mesa software Vulkan adapter. Low memory, unsupported operators, shader compilation errors, allocation failures, dispatch failures, or device loss are errors and must fail closed.
5. Report adapter type, backend, vendor/device/driver identity, Vulkan runtime/API details where available, and whether execution is physical or software. Never describe Lavapipe performance as GPU acceleration.

CPU remains allowed for SQLite/file I/O, checksum verification, bounded host staging, tokenization and control flow, plus independent CPU-reference tests. These do not authorize CPU model arithmetic in the Vulkan execution path.

## Current implementation and acceptance entry points

- Workflow: [P6 software Vulkan acceptance](../.github/workflows/p6-software-vulkan-acceptance.yml)
- Full-checkpoint runner: [OLMo 3 software Vulkan acceptance script](../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- Adapter contract tests: [P6 software acceptance tests](../tests/test_p6_software_acceptance.py)
- Backend defaults/regressions: [Vulkan defaults tests](../tests/test_vulkan_defaults.py)
- Detailed phase contract: [P5/P6 execution contract](VULKAN-P5-P6-EXECUTION-CONTRACT.md)

The P6 runner explicitly requests a fallback adapter and validates that it is Mesa Lavapipe/llvmpipe with backend type Vulkan. The CI workflow installs `libvulkan1` and `mesa-vulkan-drivers`, imports the pinned full OLMo 3 checkpoint into an isolated SQLite store, verifies the checkpoint inventory, runs full-checkpoint parity/generation, then runs fail-closed and lifecycle regression tests.

## Reproducible local setup (Ubuntu/Debian)

```bash
sudo apt-get update
sudo apt-get install -y libvulkan1 mesa-vulkan-drivers vulkan-tools
python -m pip install -e '.[dev,import,inference,vulkan]'
```

Inspect Vulkan devices:

```bash
vulkaninfo --summary
```

For the P6 software acceptance path:

```bash
export WGPU_BACKEND_TYPE=Vulkan
export SIFO_VULKAN_ALLOW_SOFTWARE=1
python -m pytest -q tests/test_p6_software_acceptance.py tests/test_vulkan_defaults.py
```

Run the full-checkpoint qualification using the pinned SQLite database:

```bash
python scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py \
  --db /path/to/verified/olmo3.sqlite3 \
  --model-id olmo3-1b-stage4-instruct \
  --prompt "Hello. Briefly explain what SQLite is." \
  --max-prompt-tokens 4 --decode-tokens 2 --tensor-cache-mib 48 \
  --output p6-software-vulkan.json
```

Use the exact checkpoint revision and verification procedure in the workflow; do not replace the full SQLite checkpoint with synthetic or in-memory weights.

## Fail-closed rules

- Missing Vulkan adapter: report the device-selection failure; do not use CPU model arithmetic.
- Physical Vulkan device unavailable: attempt Mesa Lavapipe/llvmpipe. If Mesa Vulkan is unavailable, fail with actionable installation/runtime diagnostics.
- Physical adapter selected: keep it selected; do not choose software merely because its benchmark is faster or memory admission is easier.
- Missing kernel/operator, invalid tensor metadata, memory admission failure, allocation/dispatch failure or device loss: stop the affected inference and surface the original cause. Never retry that model operation on CPU.
- Tests may inject these faults, but must assert that the CPU reference/model arithmetic path is not called.

## Acceptance gates and status

**Status: PASS — P6-SOFTWARE**

The full-checkpoint Mesa software-Vulkan qualification passed on source commit
`d0d33b5a231d31917df27c1c819a10f3a262ddef`, GitHub Actions run
[52750533197](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52750533197).
The run completed all workflow steps, including the full-checkpoint runner,
fail-closed/lifecycle regression suite, and evidence artifact upload.

Verified evidence:

- Pinned OLMo 3 1B Stage 4 Instruct SQLite checkpoint integrity and tensor inventory.
- Vulkan backend selected Mesa software adapter
  `llvmpipe (LLVM 22.1.2, 256 bits)`, Mesa 26.2.4; physical-GPU qualification
  is explicitly `NOT_RUN`.
- All 16 transformer layers matched the CPU reference; final hidden-state and
  logits parity also passed at rtol/atol 0.01. Hidden-state max absolute error
  was 0.00206852 and logits max absolute error was 0.00086212.
- Five generated token IDs matched the CPU reference:
  `[10552, 279, 1920, 315, 6968]`.
- Missing-kernel, allocation, dispatch, and device-loss fault injections all
  passed. CPU projection guards recorded zero fallback calls; resident tensor
  accounting returned to zero after every injected failure.
- Repeated successful generation matched token `10552`. Exception-path and
  cancellation cleanup both returned resident tensor accounting to zero.
- Per-token transfer/dispatch/queue-wait attribution passed for all generated
  tokens.

Software-driver benchmark (correctness/portability data only, not physical-GPU
performance):

- Cold/warm prefill: 36.17 s / 35.76 s.
- Decode-forward latency: p50 13.15 s, p95 13.26 s (4 samples).
- Sampling latency: p50 2.44 s, p95 2.47 s (5 samples).
- Five-token generation: 100.73 s wall time, approximately 0.04964 tokens/s.
- 5,278 dispatches; 5 queue waits totalling 1,175 microseconds.
- Upload/readback: 12,791,750,968 bytes / 20 bytes.
- Peak host RSS: 745,623,552 bytes; peak host staging: 8,388,608 bytes;
  peak accounted device buffers: 11,256,416 bytes.

The independent SIFO checks also passed on the branch's subsequent
documentation-only head: 670 tests passed, 2 skipped; real Vulkan shader/
dispatch smoke and OLMo 3 reference parity succeeded. P6-SOFTWARE is accepted
for Mesa software Vulkan only. This does not qualify physical GPU execution,
hardware acceleration, or physical-GPU performance.

## Adapter-selection implementation

The runtime now implements the P6 selection policy in the normal Vulkan backend:

1. Request a high-performance physical Vulkan adapter first.
2. If no physical adapter is returned, request the fallback adapter and accept it only when it identifies as Mesa Lavapipe/llvmpipe.
3. Permit this automatically selected Mesa adapter for software-Vulkan execution while continuing to reject other software renderers such as SwiftShader.
4. Keep forced fallback as an explicit qualification path; it does not silently change the normal production selection policy.
5. The CLI no longer authorizes CPU model arithmetic when Vulkan selection fails. Missing Mesa Vulkan is an actionable, fail-closed error.

Unit tests cover physical-first selection, Mesa fallback, rejection of non-Mesa software adapters, and CPU-fallback rejection. The exact-commit P6 workflow must still pass before this implementation is treated as qualified on CI.

## Reporting template

Record at minimum:

- commit SHA and workflow run URL;
- checkpoint upstream revision and SQLite verification summary;
- backend type = Vulkan;
- adapter type and full adapter identity;
- physical GPU or Mesa software driver classification;
- Mesa/LLVM/Vulkan runtime versions;
- parity tolerances and measured errors;
- generated token IDs and exact readback bytes;
- peak host RSS, staging high-water and device allocation high-water;
- cold/warm prefill, decode p50/p95, tokens/s, dispatches, waits and transfer bytes;
- every passed, failed, skipped and not-yet-run acceptance gate.

A skipped or missing test is not a pass.
