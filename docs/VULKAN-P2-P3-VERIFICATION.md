> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

# Vulkan Max — P2 & P3 Verification Record

**Branch:** `sifo-ai-native-004`  
**Verification date:** 2026-12-30  
**Status:** P2 PASS; P3 PASS (isolated component/CI exit gates)

This record captures the exact passing commits, GitHub Actions evidence, tested scope, and repeatable commands. It deliberately separates component-level phase completion from end-to-end OLMo 3 GPU inference.

## 1. Result at a glance

| Phase | Deliverable | Verified commit | CI run | Result |
|---|---|---|---|---|
| P2 | DeviceTensor operator API and resident tiled projection | `974dd5b5a3258efa0218b30e1f72ad1f1f4db615` | [52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033) | **PASS — 3/3 jobs** |
| P3 | Device KV-cache and resident GQA attention | `b7824cd1a4c0bb8513f3d34e5eaea631b49349b6` | [52665085530](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52665085530) | **PASS — 3/3 jobs** |

Both runs completed successfully with these jobs:
1. `python` — project checks and full Python test suite.
2. `olmo3-reference-parity` — native CPU graph compared with Transformers OLMo 3 reference.
3. `Real wgpu Vulkan shader and dispatch smoke` — real wgpu/WGSL dispatch on Mesa software Vulkan.

The Vulkan smoke job reports `1 passed` because the opt-in hardware smoke coverage is currently collected as one aggregate test function in `tests/test_vulkan_native_smoke.py`. Its P2 and P3 assertions are executed inside that function; they are not separate pytest test-case counts.

## 2. P2 — what passed

P2 establishes the resident DeviceTensor operator surface and tiled projection. The important property is that operators consume and return device tensor handles so one result can feed the next GPU dispatch without an implicit NumPy readback.

Verified P2 coverage in `tests/test_vulkan_native_smoke.py` includes:

- Resident RMSNorm → SiLU → residual add → last-dimension bias → multiply chain.
- CPU/NumPy numerical parity for the completed operator chain.
- Assertion that the readback counter does not increase during the resident chain; readback occurs only at the explicit output boundary.
- Invalid bias-width rejection.
- Resident RoPE Q/K output and CPU reference parity.
- Resident tiled FP32 projection using ordered weight-column shards.
- Tiled FP32 projection output chained into resident SiLU without intermediate readback.
- Resident tiled BF16 projection: BF16 uint16 words are decoded by the Vulkan shader, accumulated to FP32, and compared with a CPU reference made from BF16-rounded weights.
- Existing CPU compatibility checks remain separate from the DeviceTensor path.

### P2 CI evidence

Run: [GitHub Actions 52663821033](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033)  
Commit: [`974dd5b`](https://github.com/realsifocopypaste333/sifo-ai-model/commit/974dd5b5a3258efa0218b30e1f72ad1f1f4db615)

| Job | Result / recorded output |
|---|---|
| Python | PASS — `609 passed, 2 skipped` |
| OLMo 3 reference parity | PASS — `1 passed` |
| Mesa software Vulkan smoke | PASS — `1 passed in 3.46s` |

The Vulkan job installed `.[dev,vulkan]`, set `WGPU_BACKEND_TYPE=Vulkan`, `SIFO_RUN_VULKAN_SMOKE=1`, and `SIFO_VULKAN_ALLOW_SOFTWARE=1`, then ran the aggregate native smoke test.

## 3. P3 — what passed

P3 is deliberately a distinct deliverable from P2. It adds a GPU-resident key/value cache and resident grouped-query attention (GQA) that reads the cache in its ring-buffer layout.

Implemented in:
- `src/sifo/runtime/device_kv_cache.py` — `DeviceKVCache`.
- `src/sifo/runtime/vulkan_backend.py` — GPU-to-GPU range copy and `attention_device()` ring-layout dispatch.
- `tests/test_vulkan_native_smoke.py` — P3 append, attention, wraparound, and lifecycle assertions.

Verified P3 behavior:

1. Allocate fixed-capacity, token-major FP16 K and V DeviceTensors.
2. Append resident K/V using Vulkan GPU-to-GPU buffer copies; do not stage cache payload through host memory.
3. Track logical positions and physical ring slots independently.
4. Append multiple prefill chunks and wrap the ring.
5. Run resident GQA with sliding-window masking and compare output with `grouped_causal_attention_sequence` CPU reference.
6. Append another token after wrap and verify decode output with full attention against CPU reference.
7. Append a chunk larger than cache capacity and verify that the newest capacity-sized suffix is retained in logical order.
8. Assert no readback counter increase during K/V append and attention dispatch. The attention output is read back explicitly only for test comparison.
9. Exercise logical `cancel()` and `reset()` state behavior.

### P3 CI evidence

Run: [GitHub Actions 52665085530](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52665085530)  
Commit: [`b7824cd`](https://github.com/realsifocopypaste333/sifo-ai-model/commit/b7824cd1a4c0bb8513f3d34e5eaea631b49349b6)

| Job | Result / recorded output |
|---|---|
| Python | PASS — `609 passed, 2 skipped` |
| OLMo 3 reference parity | PASS — `1 passed` |
| Mesa software Vulkan smoke | PASS — `1 passed in 2.15s` |

The Vulkan shader initially failed because `layout` is a reserved WGSL keyword. The field was renamed to `cache_mode` in commit `b7824cd`. The passing P3 run verifies the corrected shader and the aggregate P3 smoke assertions.

## 4. Repeatable validation procedure

Run from the repository root on branch `sifo-ai-native-004`.

### 4.1 Checkout and install

```bash
git switch sifo-ai-native-004
git pull --ff-only origin sifo-ai-native-004

# Full project test dependencies (same optional groups used by Python CI)
python -m pip install --upgrade pip
python -m pip install -e ".[dev,import,inference,websearch,attachments]"

# Vulkan smoke dependencies
python -m pip install -e ".[dev,vulkan]"

# OLMo 3 reference parity dependencies
python -m pip install -e ".[dev,reference,inference]"
```

Install a Vulkan-capable driver/runtime before running the Vulkan test. GitHub Actions uses Mesa software Vulkan for portable CI coverage. A local machine may use a supported hardware Vulkan adapter; record which adapter was actually selected.

### 4.2 Run the full Python suite

```bash
python -m pytest -q
```

Expected reference result for the recorded commits: `609 passed, 2 skipped`. A later commit may legitimately change the count; judge the current run by its exit code and report.

### 4.3 Run OLMo 3 CPU-reference parity

```bash
python -m pytest -q tests/test_olmo3_reference_parity.py
```

Expected reference result for the recorded commits: `1 passed`.

This validates the native CPU graph against the Transformers OLMo 3 reference. It is not evidence that the full OLMo graph executes on the GPU.

### 4.4 Run the real wgpu/Vulkan smoke test

For Linux with a working Vulkan driver:

```bash
export WGPU_BACKEND_TYPE=Vulkan
export SIFO_RUN_VULKAN_SMOKE=1
export SIFO_VULKAN_ALLOW_SOFTWARE=1
python -m pytest -q tests/test_vulkan_native_smoke.py
```

Expected reference result for the recorded commits: `1 passed`. The test includes the P2 resident operator/projection checks and, on the P3 commit onward, the P3 KV-cache/GQA checks. Do not treat a skipped test as a pass: verify that `SIFO_RUN_VULKAN_SMOKE=1` was set and that the selected adapter really ran the Vulkan test.

### 4.5 Check the CI run

Open the run links in section 1 and confirm:
- Run conclusion is `success`.
- All three named jobs have conclusion `success`.
- The run's head SHA matches the commit being evaluated.
- The Vulkan job includes the native smoke step and did not skip it.

For a new change, use the new commit's own Actions run. Historical green runs do not certify later code.

## 5. Scope boundaries and what these passes do not claim

P2 PASS means the resident operator API and tiled projection tests passed at the P2 verification commit.

P3 PASS means the isolated DeviceKVCache and resident GQA component tests passed at the P3 verification commit.

Neither phase pass means:
- The DeviceKVCache has been wired into the complete OLMo generation graph.
- Every OLMo transformer layer, hidden state, MLP intermediate, logits tensor, or sampling operation is GPU-resident end-to-end.
- Full-checkpoint generation has been qualified on a physical GPU.
- Mesa software Vulkan performance represents discrete-GPU performance.
- The project has completed P0 profiling, P4, P5, or P6.

P3's cache/attention is an implemented component and tested independently. Integrating it into the OLMo generation graph is P4 scope. Physical-GPU qualification and end-to-end benchmark evidence remain later qualification work.

## 6. Troubleshooting

- **Smoke test is skipped:** set `SIFO_RUN_VULKAN_SMOKE=1`; confirm the test environment exposes Vulkan.
- **No Vulkan adapter:** install/enable a Vulkan driver/runtime. Do not silently reinterpret a CPU fallback as a Vulkan pass.
- **WGSL validation error:** inspect the Vulkan smoke job log for the shader and line reported; fix the shader, commit the fix, and rerun CI.
- **P2/P3 parity mismatch:** compare the failing output with the CPU reference, inspect dtype/layout/position/ring-slot mapping, and keep the fix within the active phase.
- **Readback assertion fails:** find the operator or cache path introducing host readback; do not weaken the assertion merely to make CI green.

## 7. Source files and evidence links

- [Execution plan](VULKAN-MAX-EXECUTION-PLAN.md)
- [Vulkan backend](../src/sifo/runtime/vulkan_backend.py)
- [Device KV cache](../src/sifo/runtime/device_kv_cache.py)
- [Native Vulkan smoke tests](../tests/test_vulkan_native_smoke.py)
- [OLMo 3 CPU reference parity test](../tests/test_olmo3_reference_parity.py)
- [P2 Actions run](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52663821033)
- [P3 Actions run](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52665085530)
- [P2 verified commit](https://github.com/realsifocopypaste333/sifo-ai-model/commit/974dd5b5a3258efa0218b30e1f72ad1f1f4db615)
- [P3 verified commit](https://github.com/realsifocopypaste333/sifo-ai-model/commit/b7824cd1a4c0bb8513f3d34e5eaea631b49349b6)
