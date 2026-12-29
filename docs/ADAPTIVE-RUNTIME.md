# Adaptive runtime controller

Implemented: src/sifo/runtime/adaptive.py provides deterministic admission planning from injected hardware measurements, KV-cache estimation, separate host/device budgets, shared UMA admission, safety margins, CPU fallback only when host capacity fits, and explicit rejection.

Implemented: src/sifo/runtime/tiling.py estimates A/B/C scratch buffers for matrix tiles, element sizes, workspace and optional double buffering.

Linux host RAM is read from /proc/meminfo. Vulkan device budget/usage and UMA classification must come from real Vulkan queries supplied by a future adapter. This code does not install/configure Vulkan or modify Ollama.

Not implemented: OLMo CPU inference, Vulkan kernels/device manager, KV cache runtime, prefill/decode, HTTP serving. Backend adapters must supply verified model dimensions and conservative workspace estimates.
