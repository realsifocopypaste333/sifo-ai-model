> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6 (NORMATIVE)**  
> 1. Prefer a compatible physical Vulkan GPU whenever one is available.  
> 2. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan). Software Vulkan is the mandatory fallback, not an optional test-only path.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is forbidden. CPU remains permitted for tokenization, SQLite/model-weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Do not silently switch to CPU arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This policy applies to every phase P0, P1, P2, P3, P4, P5, and P6, to development, tests, CI, packaging, installation, and production runtime. Phase status or a software-only CI environment does not weaken this rule.  
>
> This block is authoritative and supersedes any older, contradictory, historical, or phase-specific wording elsewhere in this document. Mesa software Vulkan is the required operational fallback when compatible physical Vulkan hardware is absent; it must not be mislabeled as physical-GPU acceleration.

# Adaptive runtime controller

> **Mandatory inference backend policy:** Prefer a compatible physical Vulkan GPU; only when none exists, use Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan remains the compute API. Never switch model arithmetic to ordinary CPU, OpenGL or SwiftShader. If Mesa Vulkan is unavailable or Vulkan admission/dispatch fails, stop with a clear diagnostic. CPU remains for SQLite/file I/O, bounded staging, tokenization/control flow and independent reference tests.

Implemented: src/sifo/runtime/adaptive.py provides deterministic Vulkan admission planning from injected hardware measurements, KV-cache estimation, separate host/device budgets, shared UMA admission, safety margins, and explicit rejection. It never selects CPU model arithmetic; when physical Vulkan is absent, the caller must initialize Mesa Lavapipe/llvmpipe and pass its working budget.

Implemented: src/sifo/runtime/tiling.py estimates A/B/C scratch buffers for matrix tiles, element sizes, workspace and optional double buffering.

Linux host RAM is read from /proc/meminfo. Vulkan device budget/usage and UMA classification must come from real Vulkan queries supplied by a future adapter. This code does not install/configure Vulkan or modify Ollama.

This document originally preceded the native OLMo CPU reference graph and Vulkan operator work. The CPU graph is now a correctness oracle only. Production inference uses a compatible physical Vulkan GPU first, then Mesa Lavapipe/llvmpipe only when no compatible physical GPU exists. Backend adapters must supply verified model dimensions and conservative workspace estimates.


## Mandatory backend selection

A compatible physical Vulkan GPU is preferred. Only when no compatible physical GPU exists may Mesa Lavapipe/llvmpipe provide Vulkan compute. Adaptive admission may size Vulkan buffers, choose bounded tensor tiles, or reject an unsafe workload; it must never switch model arithmetic to ordinary CPU because VRAM is low or a Vulkan allocation/operator fails. CPU remains valid for storage I/O, staging, tokenization, orchestration and independent reference tests.
