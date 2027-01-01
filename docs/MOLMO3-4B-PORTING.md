# Molmo3-4B Native Port — SIFO

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## Objective

Port `allenai/Molmo3-4B` into SIFO's SQLite-first model lifecycle and SIFO-owned Vulkan-required runtime (CPU hardware fallback only without a compatible Vulkan GPU). This is a new multimodal architecture adapter, not a rename of the current OLMo 3 decoder.

## Pinned upstream checkpoint

The inspected Hugging Face model revision is `5df8da1a719944671ebdae201991efdde512662c`. The repository API reports 4,876,182,016 F32 parameters in four Safetensors shards totaling 19,504,884,838 bytes. The weights themselves have not been downloaded or verified by SIFO; these are upstream repository metadata, not local import evidence.

The pinned `config.json` records:

- **Language model:** Qwen3-4B-Instruct-2507-derived; 36 layers, hidden size 2,560, intermediate size 9,728, 32 attention heads, 8 KV heads, head dimension 128, vocabulary 152,064, maximum positions 16,384, RoPE theta 5,000,000, Qwen3 QK normalization and `tie_word_embeddings=false`.
- **Vision encoder:** SigLIP 2 so400m; config says 25 layers, hidden size 1,152, intermediate size 4,304, 16 attention/KV heads, head dimension 72, 378×378 crop and 14×14 patch.
- **Vision feature selection:** adapter config uses absolute hidden-state indices `[24, 18]`.
- **Connector:** attention pooling with 9 pooling positions and an MLP projection. The technical report describes 2×2 image-patch pooling and 3×3 video pooling.
- **Grounding:** dedicated pointing and segmentation heads; spatial outputs include depth, surface normals, motion directions and 3D boxes.

**Upstream discrepancy that must remain visible:** the pinned `config.json` says `vision_config.num_hidden_layers=25`, while the technical report hyperparameter table says 27 vision layers and describes selected features as third- and ninth-from-last. The config's absolute indices `[24, 18]` do not straightforwardly reconcile with the 25-layer field. Do not silently change the layer count or translate these indices into negative offsets. Inspect the official implementation and tensor inventory, then lock the exact hidden-state indexing in tests before implementing the vision adapter.

## Software and license requirements

The current upstream model documentation requires Python 3.10+, PyTorch 2.10+, torchvision, Transformers 5.26+, NumPy and Pillow; video input additionally requires torchcodec 0.11+. The SIFO package itself currently requires Python 3.11+. The existing `reference` extra is pinned to Transformers below 5 for OLMo 3 and is not suitable for validating Molmo3. Use the separate `molmo3-reference` extra for the upstream reference environment; do not replace or loosen the OLMo 3 dependency set.

The model weights are under Apache-2.0, but the model card says some third-party training datasets are restricted to academic/non-commercial research use. Review Ai2 Responsible Use Guidelines and dataset terms before redistribution or commercial use.

## Architecture isolation

The current OLMo3 importer, setup function and CPU graph are architecture-specific. The generic adapter registry intentionally fails closed when no matching native adapter exists. Do not route Molmo3 through `olmo3_safetensors.py`, `setup_native_olmo3`, or `OLMo3CPUReferenceGraph`; do not infer tensor names or shapes from OLMo3. A Molmo3 adapter must separately validate its top-level `molmo3`, `molmo3_text`, `molmo3_vision` and `molmo3_adapter` config sections.

## Resource reality and target

The upstream model card recommends a GPU with at least 16 GiB for Molmo3-4B. Its F32 checkpoint is about 19.5 GB. Therefore 4 GiB host RAM plus 2 GiB VRAM is not a supported upstream configuration.

SIFO treats 4 GiB host RAM / 2 GiB VRAM as an experimental stretch target, not a guarantee. Required engineering includes:

1. Preserve the source checkpoint and import in bounded chunks into SQLite; never load the complete checkpoint into RAM.
2. Create a separate, reproducible weight-only groupwise INT4 derivative. Keep source tensors immutable and record quantization parameters, source tensor hashes, calibration metadata and conversion version.
3. Execute through Vulkan whenever a compatible physical Vulkan GPU exists. Stream tensors from SQLite through bounded RAM staging and tiled Vulkan buffers; never switch model arithmetic to CPU because the full model does not fit in VRAM. Use CPU model inference only when no compatible Vulkan GPU exists.
4. Bound SQLite page cache, tensor LRU, activation buffers, image crop count, context length and KV cache.
5. Begin with text-only generation, then single-image low-resolution QA, then multi-crop images and video.
6. Measure peak RSS, peak VRAM, throughput, first-token latency and numerical/output parity on the actual 4 GiB / 2 GiB machine.

INT4 weights for 4.876B parameters have a theoretical raw lower bound near 2.44 GB decimal before scales, metadata, vision activations, KV cache and runtime overhead. That arithmetic alone does not make the model runnable in 4 GB RAM.

## Vulkan strategy

The current SIFO Vulkan backend accelerates dense matrix multiplication; it does not execute a complete transformer or vision graph. Molmo3 requires additional operators:

- INT4 unpack/dequantize and groupwise scale application.
- Tiled GEMM with bounded staging buffers.
- RMSNorm, RoPE, attention and GQA/KV-cache operations for the Qwen3-derived decoder.
- SigLIP 2 patch embedding, attention, MLP and selected intermediate feature extraction.
- Multimodal pooling and connector operations.
- Pointing and segmentation heads plus their postprocessing.

Every operator needs CPU reference tests and Vulkan parity tests. Vulkan is mandatory for production inference whenever compatible physical Vulkan hardware exists. CPU is a correctness reference and a no-compatible-GPU fallback only.

## Phased implementation and acceptance gates

### Phase 0 — Safe registration and source lock
- Pin the inspected upstream commit and add the manifest and this specification.
- Keep OLMo3 as a separate reference adapter.
- Add regression tests for exact upstream config facts and known config/report discrepancies.
- Enable CI on `sifo-native-ai-003`.
- Do not advertise Molmo3 inference as available.

### Phase 1 — Import and inspect
- Fetch only small metadata assets first: config, tokenizer/processor configs, chat template and Safetensors index.
- Inspect every Safetensors header and build a complete tensor-name/shape/dtype/offset inventory without loading weight payloads wholesale.
- Implement a Molmo3-specific streaming importer with strict architecture and tensor inventory validation.
- Verify available upstream hashes and provenance. Do not place weights in Git.

### Phase 2 — Quantization and storage
- Implement reproducible groupwise INT4 weight-only conversion as a separate artifact.
- Preserve embeddings, normalization parameters and sensitive small tensors at suitable precision.
- Validate dequantized tensor error and model-level parity against the official reference.

### Phase 3 — Native text decoder
- Implement the Qwen3-derived decoder in SIFO CPU reference operators.
- Establish token-level logits parity before optimization.
- Add bounded KV cache and context limits.

### Phase 4 — Vulkan acceleration
- Add tiled INT4 GEMM/dequantization and required attention/norm kernels.
- Validate CPU/Vulkan logits and generation parity.
- Select Vulkan whenever a compatible physical Vulkan GPU exists; use CPU only when no such GPU exists. Memory pressure must reduce tile/cache budgets or fail explicitly, never trigger CPU fallback.

### Phase 5 — Vision and grounding
- Implement SigLIP 2 preprocessing and encoder, connector, multi-image/video frame handling, pointing, segmentation, depth and 3D outputs.
- Lock the vision hidden-state indexing discrepancy against the official reference before coding the adapter.
- Test each task against the official Transformers implementation.

### Phase 6 — Low-memory qualification
- Run end-to-end tests on a documented 4 GiB RAM / 2 GiB VRAM system.
- Record peak memory and quality/latency trade-offs.
- If the target cannot complete reliably, report the measured minimum hardware instead of weakening correctness or silently falling back to an external inference engine.

## Compatibility and safety rules

- No Ollama daemon, llama.cpp, llama-server or vLLM delegation for the SIFO-native inference path.
- An Ollama-compatible HTTP protocol may remain a client-facing API only.
- Never infer architecture from a model name; validate the pinned config and actual tensor inventory.
- Do not overwrite or delete the OLMo3 model database or implementation.
- Model weights and quantized derivatives stay outside Git.
- Do not claim memory qualification, parity or inference support without recorded tests on the stated environment.

## Upstream references

- Model and model card: https://huggingface.co/allenai/Molmo3-4B
- Pinned config: https://huggingface.co/allenai/Molmo3-4B/blob/5df8da1a719944671ebdae201991efdde512662c/config.json
- Ai2 responsible use: https://allenai.org/responsible-use
