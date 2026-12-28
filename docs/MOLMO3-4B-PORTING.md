# Molmo3-4B Native Port — SIFO

## Objective

Port `allenai/Molmo3-4B` into SIFO's SQLite-first model lifecycle and SIFO-owned CPU/Vulkan runtime. This is a new multimodal architecture adapter, not a rename of the current OLMo 3 decoder.

## Model facts

Molmo3-4B combines:
- A Qwen3-4B-Instruct-2507-derived language model: 36 layers, hidden size 2,560, intermediate size 9,728, 32 attention heads and 8 KV heads.
- A SigLIP 2 so400m vision encoder: approximately 380M parameters, 27 layers, width 1,152, 16 attention heads, 378px crop and 14px patch.
- A multimodal connector that pools vision features and projects them into the language model.
- Dedicated pointing and segmentation heads, with depth, surface-normal, motion and 3D-box outputs.

The architecture is materially different from the existing OLMo3-only importer and graph. Reusing OLMo3 tensor-name checks or its attention implementation would silently mis-handle this checkpoint; the port must fail closed until a Molmo3 adapter is registered.

## Resource reality and target

The upstream model card recommends at least 16 GiB GPU memory for Molmo3-4B. The fp32 checkpoint is approximately 20 GB on disk. Therefore 4 GiB host RAM plus 2 GiB VRAM is not a supported upstream configuration.

SIFO will treat 4 GiB host RAM / 2 GiB VRAM as an experimental stretch target, not a guarantee. The target requires all of the following:
1. Preserve the source checkpoint and import it in bounded chunks into SQLite; never load the complete checkpoint into RAM.
2. Create a separate, reproducible weight-only groupwise INT4 derivative. Keep source tensors immutable and record quantization parameters, source tensor hashes, calibration metadata and conversion version.
3. Execute CPU-first with a bounded Vulkan working set. Vulkan uploads must be tiled and respect adapter/device storage-buffer limits; never assume the whole model fits in VRAM.
4. Bound SQLite page cache, tensor LRU, activation buffers, image crop count, context length and KV cache.
5. Begin with text-only generation, then single-image low-resolution QA, then multi-crop images and video.
6. Measure peak resident set size, peak VRAM, throughput, first-token latency and numerical/output parity on the actual 4 GiB / 2 GiB machine.

INT4 weights for four billion parameters have a theoretical raw lower bound near 2 GB decimal before scales, metadata, vision weights, KV cache and runtime overhead. That arithmetic alone does not make the model runnable in 4 GB RAM.

## Vulkan strategy

The current SIFO Vulkan backend accelerates dense matrix multiplication; it does not execute a complete transformer or vision graph. Molmo3 requires additional kernels and graph operations:
- INT4 unpack/dequantize and groupwise scale application.
- Tiled GEMM with bounded staging buffers.
- RMSNorm, RoPE, attention and GQA/KV-cache operations for the Qwen3 decoder.
- SigLIP 2 patch embedding, attention, MLP and selected intermediate feature extraction.
- Multimodal pooling/connector operations.
- Molmo3 pointing and segmentation heads plus postprocessing.

Every operator needs CPU reference tests and Vulkan parity tests. Vulkan is an optional accelerator; CPU fallback must remain correct.

## Phased implementation and acceptance gates

### Phase 0 — Safe model registration (this change)
- Add a Molmo3 model manifest and this porting specification.
- Keep the existing OLMo3 implementation intact as a separate reference adapter.
- Do not advertise Molmo3 inference as available.

### Phase 1 — Import and inspect
- Resolve Hugging Face `main` to an immutable commit SHA.
- Inspect the real `config.json`, tokenizer/processor assets, safetensors index and tensor headers.
- Implement a Molmo3-specific, streaming safetensors importer with strict architecture and tensor inventory validation.
- Verify source checksums and license metadata; do not place weights in Git.

### Phase 2 — Quantization and storage
- Implement reproducible groupwise INT4 weight-only conversion as a separate artifact.
- Keep embeddings, normalization parameters and sensitive small tensors in suitable higher precision where required.
- Validate dequantized tensor error and model-level parity against the official reference.

### Phase 3 — Native text decoder
- Implement the Qwen3-derived 4B decoder in SIFO CPU reference operators.
- Establish token-level logits parity before optimizing.
- Add bounded KV cache and context limits.

### Phase 4 — Vulkan acceleration
- Add tiled INT4 GEMM/dequantization and the required attention/norm kernels.
- Validate CPU/Vulkan logits and generation parity.
- Dynamically select CPU or Vulkan based on measured device memory and limits.

### Phase 5 — Vision and grounding
- Implement SigLIP 2 preprocessing and encoder, connector, multi-image/video frame handling, pointing, segmentation, depth and 3D heads.
- Test each task against the official Transformers implementation.

### Phase 6 — Low-memory qualification
- Run end-to-end tests on a documented 4 GiB RAM / 2 GiB VRAM system.
- Record peak memory and quality/latency trade-offs.
- If the target cannot complete reliably, report the measured minimum hardware instead of weakening correctness or silently falling back to an external inference engine.

## Compatibility and safety rules

- No Ollama daemon, llama.cpp, llama-server or vLLM delegation for the SIFO-native inference path.
- An Ollama-compatible HTTP protocol may remain a client-facing API only.
- No architecture inference based solely on a model name. Validate actual config and tensor inventory.
- Do not overwrite or delete the OLMo3 model database during migration.
- Model weights and quantized derivatives stay outside Git.
- Review Ai2 Responsible Use Guidelines and third-party dataset terms before redistribution or commercial use.

## Upstream references

- Model: https://huggingface.co/allenai/Molmo3-4B
- Model card and technical specifications: https://huggingface.co/allenai/Molmo3-4B
- Ai2 responsible use: https://allenai.org/responsible-use
