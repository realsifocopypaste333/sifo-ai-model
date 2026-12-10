# Primary model: OLMo 3 1B Stage 4 Instruct SFT

## Exact Hugging Face source

- Repository: [ArchSpace-Collection/OLMo3-1B-stage4-instruct](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct)
- Model card name: **OLMo 3 1B Baseline — Stage 4 Instruct SFT**
- Publisher: ArchSpace-Collection (community-hosted HF checkpoint; do not describe this repo as an AllenAI-owned HF upload).
- Architecture: `Olmo3ForCausalLM`, using the official Transformers implementation without remote code for this baseline.
- Format: Safetensors, BF16, approximately 1B parameters.
- Transformers requirement in the model card: `>=4.57.6,<5`.

## Verified model-card properties

- Training sequence length: 32,768.
- Model context capacity: 65,536.
- Sliding-window size: 4,096.
- Attention schedule: `[SWA, SWA, SWA, Full]`.
- Vocabulary: 100,278 real tokens; 74 Megatron padding rows removed.
- Stage 3/4 apply YaRN only to Full-Attention layers.
- OLMo 3 SWA layers use original RoPE and retain the 4,096-token local window.
- The checkpoint is the pure OLMo 3 baseline; SiameseNorm and Depth-Attention are disabled.

**Model-card inconsistency to guard against:** the HF page identifies the repository as `ArchSpace-Collection/OLMo3-1B-stage4-instruct`, but its embedded loading example assigns a different `repo_id` containing `SiameseNorm-DepthAttention`. Do not copy that different ID. Resolve the actual repo's config and file hashes before download/import.

## Pin the exact revision

The importer must require a 40-character immutable Hugging Face commit SHA. Resolve it before downloading:

```bash
hf models info ArchSpace-Collection/OLMo3-1B-stage4-instruct --expand sha,config,siblings
```

Record the returned SHA in the Git model manifest. Then download only that revision:

```bash
hf download ArchSpace-Collection/OLMo3-1B-stage4-instruct \
  --revision <40-character-commit-sha> \
  --local-dir "$HOME/models/OLMo3-1B-stage4-Instruct"
```

Inspect `config.json`, tokenizer assets, Safetensors layout and SHA256SUMS before importing. Never use an empty shell variable for `--revision`. Keep the model cache outside Git.

## Required SQLite representation

SQLite remains the canonical local checkpoint store. Preserve:
- original tensor names, dtype, shape and checksums;
- full model config and generation config;
- tokenizer.json, tokenizer_config.json, special_tokens_map.json, vocab/merges if present;
- chat template and generation settings;
- source repo ID, immutable revision, license metadata, source hashes and import-tool version;
- OLMo 3-specific attention schedule, sliding-window and RoPE/YaRN configuration.

Safetensors must be streamed in bounded slices into checksummed SQLite chunks. Do not load the entire checkpoint into RAM merely to import it. Do not use the old `hf_olmo` importer: it validates `OLMoForCausalLM` and `model_type=hf_olmo`, which is a different architecture contract.

After resolving and recording the immutable revision, import and inspect the local snapshot:

```bash
python -m pip install -e '.[import]'
sifo model-import-olmo3 \
  --source-dir "$HOME/models/OLMo3-1B-stage4-Instruct" \
  --revision <40-character-commit-sha> \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"

sifo model-info-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-1b-stage4-instruct.sqlite3"
```

The inspection command validates stored model metadata and reports imported tensor/assets by layer. It is not an inference command.

## Runtime requirements

The old SIFO `OLMoEngine` is not an OLMo 3 engine. Before enabling generation, implement and validate:
1. OLMo 3 tensor-name/config adapter.
2. Correct embedding, projection, normalization and MLP operations.
3. The 3:1 SWA/full-attention layer pattern.
4. 4,096-token sliding-window masking.
5. Original RoPE on SWA layers and YaRN only on Full-Attention layers.
6. Correct KV-cache behavior and 65,536-token maximum context handling.
7. Exact tokenizer and chat template.
8. Numerical parity against the pinned official Transformers implementation.

## Vulkan, memory and hardware

The production inference path in this repository delegates the complete OLMo 3 graph to the pinned llama.cpp runtime. llama.cpp registers `Olmo3ForCausalLM` through its OLMo2 GGUF architecture, including the 3:1 sliding-window pattern and the OLMo 3 RoPE behavior. The separate native SIFO Vulkan adapter remains a tiled-matrix-multiplication component and is not used for this inference path. The setup script now refuses unsupported converters or missing Vulkan devices, and it runs a real generation smoke test that requires llama.cpp to report at least one GPU-offloaded layer. A successful CI run alone is not evidence of hardware inference; the target-machine smoke test is the acceptance check.

Memory targets:
- Minimum constrained-device test target: 2 GB system RAM + 2 GB discrete VRAM.
- 4 GB system RAM is preferred. More RAM/VRAM is acceptable.
- UMA shares physical RAM and must not be counted twice.

The BF16 source snapshot is about 3 GB on the Hub and remains the canonical SQLite checkpoint. The setup pipeline exports it temporarily, converts and quantizes it to Q4_K_M, then stores the quantized GGUF as per-tensor SQLite records and removes temporary GGUF files. The derivative is recorded separately in the model manifest; it does not replace the source weights. The default runtime uses a 2,048-token context, Q8 KV cache, two CPU threads, batch 128 and micro-batch 32. The 2 GB RAM + 2 GB VRAM target is a constrained-device goal, not a guarantee: conversion/build may need more disk and temporary memory, and actual peak RSS, Vulkan heap use and generation speed must be measured on the target machine.

## Ollama and Hermes

Stock Ollama does not directly execute SQLite BLOB checkpoints. The repository now includes a SQLite-backed virtual GGUF reader, a read-only FUSE mount, a llama.cpp server launcher and an Ollama public-API compatibility shim. The CLI can target that shim with `OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3`; this is not the stock Ollama daemon and does not place the model in its default model store. The real model still needs to be imported, quantized into per-tensor SQLite records, mounted and run on the target Vulkan device before inference can be called verified. Do not overwrite, reinstall, rebuild, restart or reconfigure the user's existing Ollama/Vulkan installation.

For Hermes Agent, the intended long-term route is a separately managed SIFO OpenAI-compatible endpoint backed by the SQLite/Vulkan runtime. The model's chat template and SFT status do not guarantee reliable function calling. Implement a constrained tool-call parser/bridge and validate tool selection, arguments, permissions, cancellation and audit behavior.

## Status

This document defines the target and acceptance criteria. It does **not** claim that the checkpoint has been downloaded, imported, quantized, generated from, loaded by Ollama, accelerated by Vulkan, or verified with Hermes.


## Interim Ollama compatibility route — not the final architecture

Do not feed the OLMo 3 Safetensors directory directly to Ollama's Safetensors importer. That importer is architecture-limited and is not a generic Transformers loader. The current `model-export-ollama-olmo3 --create` route can temporarily export a Safetensors folder, convert it to GGUF, quantize it, and create a standard Ollama model. This is useful only as an interim compatibility route.

**This route does not meet the final no-copy requirement.** Ollama stores the imported GGUF as a model blob, so the resulting model is not SQLite-native at inference time. Do not describe it as the completed SIFO architecture or as proof that Ollama reads SQLite directly. The final route is the SQLite-backed virtual GGUF view and an isolated Ollama model-provider/runner integration described in `ROADMAP.md`.

The interim route must remain opt-in, must never alter the user's installed Ollama/Vulkan service, and must not replace the SQLite database as the canonical lossless checkpoint. Conversion can require substantially more disk and RAM than inference.
