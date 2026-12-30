# Adaptive runtime controller

> **Mandatory inference backend policy:** Prefer a compatible physical Vulkan GPU; only when none exists, use Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan remains the compute API. Never switch model arithmetic to ordinary CPU, OpenGL or SwiftShader. If Mesa Vulkan is unavailable or Vulkan admission/dispatch fails, stop with a clear diagnostic. CPU remains for SQLite/file I/O, bounded staging, tokenization/control flow and independent reference tests.

Implemented: src/sifo/runtime/adaptive.py provides deterministic Vulkan admission planning from injected hardware measurements, KV-cache estimation, separate host/device budgets, shared UMA admission, safety margins, and explicit rejection. It never selects CPU model arithmetic; when physical Vulkan is absent, the caller must initialize Mesa Lavapipe/llvmpipe and pass its working budget.

Implemented: src/sifo/runtime/tiling.py estimates A/B/C scratch buffers for matrix tiles, element sizes, workspace and optional double buffering.

Linux host RAM is read from /proc/meminfo. Vulkan device budget/usage and UMA classification must come from real Vulkan queries supplied by a future adapter. This code does not install/configure Vulkan or modify Ollama.

This document originally preceded the native OLMo CPU reference graph and Vulkan operator work. The CPU graph is now a correctness oracle only. Production inference uses a compatible physical Vulkan GPU first, then Mesa Lavapipe/llvmpipe only when no compatible physical GPU exists. Backend adapters must supply verified model dimensions and conservative workspace estimates.


## Mandatory backend selection

A compatible physical Vulkan GPU makes Vulkan the required model-inference backend. Adaptive admission may size Vulkan buffers, choose bounded tensor tiles, or reject an unsafe workload; it must not switch model arithmetic to CPU because VRAM is low or a Vulkan allocation/operator fails. CPU model inference is permitted only when no compatible physical Vulkan GPU is detected. CPU remains valid for storage I/O, staging, tokenization, orchestration and reference tests.
