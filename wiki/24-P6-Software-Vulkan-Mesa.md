# P6-SOFTWARE: Mesa Vulkan qualification

This page tracks the P6 software-Vulkan qualification path for SIFO. The full engineering contract, reproducible commands, acceptance gates and current implementation gap are maintained in [the P6-SOFTWARE engineering document](../docs/VULKAN-P6-SOFTWARE-QUALIFICATION.md).

## Mandatory policy

Prefer a usable physical Vulkan compute GPU. If none exists, use Mesa Vulkan software rendering (Lavapipe; device output may say llvmpipe). Keep Vulkan as the backend. Never silently substitute OpenGL, CPU model arithmetic, SwiftShader or another non-Vulkan backend.

Only the absence of a usable physical Vulkan GPU permits software-adapter selection. Unsupported kernels, low memory, allocation/dispatch errors and device loss must fail closed. CPU may perform SQLite I/O, checksums, bounded staging, tokenization/control flow and independent reference tests.

## Current status

**PARTIAL PASS — not complete.** The repository has a full-checkpoint Mesa Vulkan acceptance workflow and tests that validate Mesa Lavapipe/llvmpipe identity and Vulkan backend selection. Prior full-checkpoint evidence covers SQLite integrity, hidden-state/logits parity and deterministic generated-token parity.

Remaining P6 gates include per-layer intermediate parity, fail-closed fault injection, lifecycle/cancellation cleanup and a reproducible performance report. In addition, normal launcher automatic selection of Mesa software Vulkan when physical Vulkan hardware is absent is not yet proven by the acceptance workflow. See the engineering document before making completion claims.

## Entry points

- [P6 acceptance workflow](../.github/workflows/p6-software-vulkan-acceptance.yml)
- [Full-checkpoint runner](../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- [P6 acceptance tests](../tests/test_p6_software_acceptance.py)
- [Vulkan defaults tests](../tests/test_vulkan_defaults.py)
- [P5/P6 execution contract](../docs/VULKAN-P5-P6-EXECUTION-CONTRACT.md)
