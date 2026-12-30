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

P6-SOFTWARE is **not complete** merely because a Mesa adapter is detected or one short generation succeeds. PASS requires exact-commit evidence for:

- pinned full-checkpoint identity and SQLite integrity;
- full-checkpoint prefill and multi-token decode;
- per-layer intermediate parity and final hidden/logits/token parity against the pinned CPU reference;
- proof that Mesa Lavapipe/llvmpipe was selected as Vulkan software rendering;
- fail-closed fault injection for missing kernels, allocation, dispatch and device loss;
- cancellation, exception cleanup, repeated-session lifecycle and bounded resource accounting;
- reproducible software-driver performance report (cold/warm prefill, decode p50/p95, tokens/s, host RSS/staging, device allocations, transfer bytes, dispatches and queue waits).

The previously recorded full-checkpoint run established a **partial pass**. The current branch now adds per-layer parity instrumentation for all transformer layers, physical-first/Mesa-second adapter selection, fail-closed adapter policy tests, Vulkan fault-propagation tests, and prefill/decode/sampling timing capture. These additions are not yet accepted until the exact-commit P6 workflow runs successfully and its artifact contains all 16 layer results and the timing report.

The current full-checkpoint runner now executes all four injected Vulkan failures while guarding CPU projection entry points, checks resident-tensor accounting after each failure, repeats a successful generation session, and verifies cancellation/exception cleanup. It also emits cold/warm prefill, decode/sampling p50/p95, wall/measured-operation throughput, per-token transfer/dispatch/queue-wait attribution, and memory measurements. Final PASS is still contingent on the exact current commit's workflow succeeding and its artifact showing all 16 layer matches, four fault-injection passes, stable lifecycle accounting, and a sufficiently sampled benchmark.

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
