# Adaptive runtime controller

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

Implemented: src/sifo/runtime/adaptive.py provides deterministic admission planning from injected hardware measurements, KV-cache estimation, separate host/device budgets, shared UMA admission, safety margins, CPU hardware-compatibility fallback only when host capacity fits, and explicit rejection.

Implemented: src/sifo/runtime/tiling.py estimates A/B/C scratch buffers for matrix tiles, element sizes, workspace and optional double buffering.

Linux host RAM is read from /proc/meminfo. Vulkan device budget/usage and UMA classification must come from real Vulkan queries supplied by a future adapter. This code does not install/configure Vulkan or modify Ollama.

This document originally preceded the native OLMo CPU reference graph and Vulkan operator work. The CPU graph is now a correctness reference/hardware fallback only; production inference must use Vulkan whenever a compatible physical GPU exists. Backend adapters must supply verified model dimensions and conservative workspace estimates.


## Mandatory backend selection

A compatible physical Vulkan GPU makes Vulkan the required model-inference backend. Adaptive admission may size Vulkan buffers, choose bounded tensor tiles, or reject an unsafe workload; it must not switch model arithmetic to CPU because VRAM is low or a Vulkan allocation/operator fails. CPU model inference is permitted only when no compatible physical Vulkan GPU is detected. CPU remains valid for storage I/O, staging, tokenization, orchestration and reference tests.
