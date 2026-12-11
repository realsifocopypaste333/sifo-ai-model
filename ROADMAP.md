# SIFO Native SQLite-Git Inference — authoritative roadmap

> **This document supersedes the previous llama.cpp-backed and Ollama-backed inference plans.**
> Do not publish, install, or describe the legacy bundle as the SIFO native inference engine.

## Product definition

SIFO SQLite-Git is the inference engine. SQLite is the canonical model/tensor store and Git versions the source, schemas, migrations, manifests, policies and runtime. A SIFO-owned native compute runtime executes the model directly from SQLite. It must not launch llama.cpp, call a stock Ollama server, mount a GGUF file, or export a persistent GGUF as an inference shortcut.

Ollama-compatible HTTP endpoints may be offered by a SIFO-owned server as a client compatibility layer only. They must route into SIFO's own inference implementation.

The user's existing Ollama/Vulkan installation is external and immutable from SIFO's point of view: never install, rebuild, restart, stop, reconfigure, or modify it.

## Target model and device

- Model: ArchSpace-Collection/OLMo3-1B-stage4-instruct, exact Stage 4 Instruct SFT checkpoint.
- Architecture: Olmo3ForCausalLM; never route through the legacy hf_olmo/OLMo-1 engine.
- Source: pinned immutable Hugging Face revision; BF16 Safetensors retained losslessly in SQLite.
- Constrained inference target: 2 GB system RAM and 2 GB VRAM, Vulkan; these are acceptance targets, not guarantees.
- Keep model data, temporary downloads and caches outside Git.
- No training or random replacement weights.

## Required architecture

1. **SQLite model store** — all source tensors, tensor metadata, tokenizer/config/chat template, provenance, quantized derivatives and checksums. Use read-only connections for inference and bounded chunk/page reads.
2. **Git orchestration** — version manifests, migrations, policies, tool schemas, runtime source and reproducible build definitions. Do not put large tensor databases in Git.
3. **Native OLMo 3 graph** — implement exact embeddings, RMSNorm, Q/K normalization, Q/K/V projections, attention output projection, gated MLP, residuals, final norm, tied/untied output head, sampling and stop conditions from the pinned checkpoint config and tensor inventory.
4. **Attention semantics** — preserve the 3:1 SWA/full-attention schedule, 4,096-token SWA window, original RoPE on SWA layers, YaRN only on full-attention layers, exact scaling and mask behavior.
5. **KV cache and memory manager** — bounded host cache, streaming tensor reads, per-layer staging, cache eviction, explicit KV layout, cancellation and memory admission. Never load the complete BF16 checkpoint into RAM or VRAM.
6. **Vulkan backend** — SIFO-owned Vulkan compute kernels for every performance-critical operator. Query actual adapter/device limits and memory budgets. Matrix multiplication alone is not full Vulkan inference. CPU reference backend is for correctness and parity, not a silent production fallback.
7. **Reference parity** — use pinned Transformers/PyTorch OLMo3 implementation only as a development oracle. Compare tensor mapping, intermediate activations, logits and generated tokens against the exact checkpoint.
8. **SIFO API** — SIFO-owned OpenAI-compatible and optional Ollama-compatible HTTP routes. API handlers invoke the native SIFO engine directly; no subprocess inference backend.
9. **Packaging** — install only SIFO native runtime, its declared dependencies and model database. The installer must refuse legacy llama.cpp bundle assets. Uninstaller removes only SIFO files/services and never touches system Ollama.

## Implementation sequence and gates

### Gate A — model contract and storage
- Pin source revision, license and exact config/tokenizer/template assets.
- Import all Safetensors shards losslessly into SQLite; verify tensor inventory, shapes, dtypes, byte counts and hashes.
- Publish a machine-readable tensor-name/shape manifest for every OLMo 3 layer.
- Add bounded tensor-slice reads and a byte-limited LRU cache with deterministic eviction tests.

### Gate B — CPU correctness reference
- Implement OLMo 3 tensor-name adapter and complete single-token forward pass using a simple CPU backend.
- Implement prefill, causal/SWA masks, layer-specific RoPE/YaRN, Q/K norm, KV cache, logits and sampling.
- Compare intermediate tensors/logits with Transformers/PyTorch at stated tolerances.
- Refuse generation on unknown config fields, missing tensors, unsupported dtype or incomplete checkpoint.

### Gate C — Vulkan-native execution
- Implement and test Vulkan kernels for conversion/dequantization, RMSNorm, RoPE, Q/K normalization, matmul, attention/softmax, KV cache operations, gated MLP and residual operations.
- Keep intermediate tensors on device where possible; minimize host/device transfers.
- Verify each kernel against CPU reference, then verify full layer and full-model logits.
- Expose actual Vulkan adapter, limits, memory budget and offload metrics.

### Gate D — memory-constrained inference
- Add quantized inference representation as a separately checksummed derivative; retain lossless source weights in SQLite.
- Add bounded layer/tensor staging and configurable RAM/VRAM budgets.
- Measure peak RSS, device heap, KV cache and cache hit/miss on a real 2 GB RAM + 2 GB VRAM target.
- Reject impossible context/batch requests rather than silently exceeding budgets.

### Gate E — API and packaging
- Add SIFO-owned chat/generate endpoints and streaming.
- Verify a real prompt reaches the native graph and returns generated text; logs must identify SIFO native CPU/Vulkan backend and must not show llama.cpp/Ollama subprocesses.
- Build a clean Debian Testing package and one-command online installer.
- Verify install, chat, stop, restart, upgrade and full uninstall without modifying system Ollama.

## Python and native dependencies

- Runtime/storage: Python >=3.11, NumPy, tokenizers, safetensors (import/reference), zstandard, SQLite (stdlib).
- Model source and reproducibility: huggingface_hub; immutable revision and offline asset manifest.
- Reference oracle only: PyTorch and Transformers >=4.57.6,<5, pinned in a dedicated development extra; never required on the constrained end-user inference install.
- Vulkan: wgpu-native Python binding for early prototyping and capability discovery; production kernels must be verified to execute through Vulkan. Do not confuse a WebGPU abstraction or a single matmul shader with a complete backend.
- API: FastAPI and Uvicorn may be used for the SIFO-owned HTTP service.
- Native optimized kernels: use a small Rust/C++ extension only where Python overhead or Vulkan integration requires it; all native dependencies must be pinned and reproducibly built.

## Explicitly retired from the final inference path

- llama.cpp / llama-server / llama-quantize
- GGUF virtual file / FUSE as an inference transport
- stock Ollama as an inference provider
- Ollama model-store imports or GGUF blob creation
- legacy OLMo-1 inference engine

Legacy code may remain temporarily for historical comparison, but no installer, workflow or documentation may present it as the final SIFO engine.

## Completion definition

The project is not complete because code compiles, CI passes, a model imports, or a Vulkan matmul works. Completion requires all gates above, a real Stage 4 checkpoint, verified CPU/Vulkan parity, real prompt-to-text generation through SIFO's own engine, measured target-device memory, and install/uninstall validation. Never claim unsupported hardware validation.
