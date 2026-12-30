> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6**  
> 1. If a compatible physical Vulkan GPU exists, the runtime MUST use it.  
> 2. If no compatible physical Vulkan GPU exists, the runtime MUST automatically use Mesa Lavapipe/llvmpipe (software Vulkan). This is the mandatory operational fallback, not a CI-only option.  
> 3. If neither Vulkan path can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is FORBIDDEN. CPU is permitted only for tokenization, SQLite/weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Never silently switch to CPU model arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This rule applies without exception to P0, P1, P2, P3, P4, P5, P6, development, tests, CI, packaging, installers, and production runtime.  
>
> This is normative and overrides any contradictory historical or phase-specific wording. Software Vulkan is the required runtime fallback when compatible physical Vulkan hardware is absent; do not label it physical-GPU acceleration.

# P6-SOFTWARE: Mesa Vulkan qualification

This page tracks the P6 software-Vulkan qualification path for SIFO. The full engineering contract, reproducible commands, acceptance gates and current implementation gap are maintained in [the P6-SOFTWARE engineering document](../docs/VULKAN-P6-SOFTWARE-QUALIFICATION.md).

## Mandatory policy

Prefer a usable physical Vulkan compute GPU. If none exists, use Mesa Vulkan software rendering (Lavapipe; device output may say llvmpipe). Keep Vulkan as the backend. Never silently substitute OpenGL, CPU model arithmetic, SwiftShader or another non-Vulkan backend.

Only the absence of a usable physical Vulkan GPU permits software-adapter selection. Unsupported kernels, low memory, allocation/dispatch errors and device loss must fail closed. CPU may perform SQLite I/O, checksums, bounded staging, tokenization/control flow and independent reference tests.

## Current status

**Status: PASS — P6-SOFTWARE**

The full-checkpoint Mesa software-Vulkan qualification passed on source commit
`d0d33b5a231d31917df27c1c819a10f3a262ddef`, GitHub Actions run
[52750533197](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52750533197).

- All 16 transformer layers, final hidden states, logits, and five generated
  token IDs matched the pinned CPU reference.
- Mesa Vulkan / llvmpipe was selected; no physical-GPU qualification is claimed.
- Missing-kernel, allocation, dispatch, and device-loss fault injections passed
  without CPU model-arithmetic fallback.
- Repeated sessions, cancellation, exception cleanup, and resident-tensor
  accounting passed.
- Cold/warm prefill, decode/sampling p50/p95, throughput, and per-token
  transfer/dispatch/queue-wait attribution were recorded.

Benchmark results are software-driver observations only: cold/warm prefill
36.17/35.76 s, decode p50/p95 13.15/13.26 s (4 samples), sampling p50/p95
2.44/2.47 s (5 samples), and five-token generation at approximately
0.04964 tokens/s. This is not physical-GPU acceleration or performance
qualification. Subsequent SIFO checks passed with 670 tests and 2 skips.

## Entry points

- [P6 acceptance workflow](../.github/workflows/p6-software-vulkan-acceptance.yml)
- [Full-checkpoint runner](../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- [P6 acceptance tests](../tests/test_p6_software_acceptance.py)
- [Vulkan defaults tests](../tests/test_vulkan_defaults.py)
- [P5/P6 execution contract](../docs/VULKAN-P5-P6-EXECUTION-CONTRACT.md)
