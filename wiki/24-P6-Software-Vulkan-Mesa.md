# P6-SOFTWARE: Mesa Vulkan qualification

This page tracks the P6 software-Vulkan qualification path for SIFO. The full engineering contract, reproducible commands, acceptance gates and current implementation gap are maintained in [the P6-SOFTWARE engineering document](../docs/VULKAN-P6-SOFTWARE-QUALIFICATION.md).

## Mandatory policy

Prefer a usable physical Vulkan compute GPU. If none exists, use Mesa Vulkan software rendering (Lavapipe; device output may say llvmpipe). Keep Vulkan as the backend. Never silently substitute OpenGL, CPU model arithmetic, SwiftShader or another non-Vulkan backend.

Only the absence of a usable physical Vulkan GPU permits software-adapter selection. Unsupported kernels, low memory, allocation/dispatch errors and device loss must fail closed. CPU may perform SQLite I/O, checksums, bounded staging, tokenization/control flow and independent reference tests.

## Current status

**PARTIAL PASS — not complete.** The previous full-checkpoint run covers SQLite integrity, final hidden-state/logits parity and deterministic generated-token parity. Follow-up code now adds all-layer intermediate parity capture, physical-first/Mesa-second adapter selection, fail-closed Vulkan adapter policy, fault-propagation unit tests, and cold/warm prefill plus decode/sampling timing capture.

These follow-up changes still require exact-commit CI evidence. Full-checkpoint fault injection, repeated-session/cancellation cleanup with allocation accounting, and review of a sufficiently sampled software-driver benchmark remain acceptance gates. Do not claim P6 complete until the current branch workflow and its artifact pass every gate.

## Entry points

- [P6 acceptance workflow](../.github/workflows/p6-software-vulkan-acceptance.yml)
- [Full-checkpoint runner](../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- [P6 acceptance tests](../tests/test_p6_software_acceptance.py)
- [Vulkan defaults tests](../tests/test_vulkan_defaults.py)
- [P5/P6 execution contract](../docs/VULKAN-P5-P6-EXECUTION-CONTRACT.md)
