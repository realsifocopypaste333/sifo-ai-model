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

The desired execution backend is Vulkan. The current SIFO Vulkan adapter accelerates tiled matrix multiplication only; it does not yet implement the complete OLMo 3 graph, sliding-window attention, RoPE/YaRN, KV cache or sampling. Do not report full Vulkan inference until every required operator is implemented and validated.

Memory targets:
- Minimum constrained-device test target: 2 GB system RAM + 2 GB discrete VRAM.
- 4 GB system RAM is preferred. More RAM/VRAM is acceptable.
- UMA shares physical RAM and must not be counted twice.

The BF16 source is larger than a low-memory target can comfortably hold. Quantization may be required, but it must be a separately recorded derivative with measured quality loss, not a silent modification of the canonical source. Keep context length conservative and measure actual peak RSS, Vulkan heap use and KV-cache allocation.

## Ollama and Hermes

Ollama does not directly execute SQLite BLOB checkpoints. Do not overwrite, reinstall, rebuild, restart or reconfigure the user's existing Ollama/Vulkan installation. Verify model-format support against the installed Ollama version before offering any import/pull operation.

For Hermes Agent, the intended long-term route is a separately managed SIFO OpenAI-compatible endpoint backed by the SQLite/Vulkan runtime. The model's chat template and SFT status do not guarantee reliable function calling. Implement a constrained tool-call parser/bridge and validate tool selection, arguments, permissions, cancellation and audit behavior.

## Status

This document defines the target and acceptance criteria. It does **not** claim that the checkpoint has been downloaded, imported, quantized, generated from, loaded by Ollama, accelerated by Vulkan, or verified with Hermes.


## Ollama packaging path for OLMo 3

Do not feed the OLMo 3 Safetensors directory directly to Ollama's Safetensors importer. That importer is architecture-limited and is not a generic Transformers loader. Use the supported GGUF route:

1. Keep the imported SQLite checkpoint as the canonical copy.
2. Export its tensors/assets to a temporary Hugging Face-style Safetensors directory.
3. Convert that directory with a current `llama.cpp/convert_hf_to_gguf.py` build that includes OLMo 3 conversion support.
4. Quantize the F16 GGUF with `llama-quantize` (default `Q4_K_M`, optional `Q8_0`).
5. Create the Ollama model from the resulting GGUF Modelfile. The generated system prompt defines the SIFO SQLite-Git planner profile; it is prompt-specialization, not a LoRA fine-tune.

Build or obtain the standalone conversion tools separately from Ollama. This does not install, rebuild, restart, or reconfigure the user's Ollama service or Vulkan backend. The converter/quantizer may run on CPU; Ollama performs inference using whatever backend its existing installation supports.

On Debian Testing, the repository includes `scripts/setup-ollama-olmo3.sh`. It creates a dedicated SIFO virtualenv and an isolated llama.cpp conversion checkout under `~/.local/share/sifo`, builds the converter quantizer for CPU only, reuses an existing SQLite checkpoint if present, then creates the model through the already-running Ollama API:

```bash
sudo apt install git cmake build-essential python3-venv
bash scripts/setup-ollama-olmo3.sh
```

It does not install, restart or reconfigure Ollama or its Vulkan backend. The script defaults to Q4_K_M and refuses to overwrite an existing export unless `SIFO_OVERWRITE=1` is explicitly set.

Example after llama.cpp is available locally:

```bash
sifo model-setup-ollama-olmo3 \
  --llama-cpp-dir "$HOME/src/llama.cpp" \
  --quantize q4_K_M \
  --name sifo-sqlite-git-orchestrator
```

For an already-imported SQLite checkpoint, skip download/import and run:

```bash
sifo model-export-ollama-olmo3 \
  --create \
  --llama-cpp-dir "$HOME/src/llama.cpp" \
  --quantize q4_K_M \
  --name sifo-sqlite-git-orchestrator
```

The setup command bounds Hugging Face metadata/etag waits, checks the converter and quantizer, and verifies that the existing Ollama API is already reachable before downloading. The conversion interpreter is selected from llama.cpp/.venv-convert/bin/python when present. The default post-create smoke test requires a valid typed Git status plan and nonzero GPU offload in `ollama ps`. `--allow-cpu-smoke-test` is reserved for isolated CI and must not be used to claim Vulkan readiness. Conversion needs substantially more temporary disk/RAM than final inference. The 2 GB RAM + 2 GB VRAM target applies to inference, not downloading, SQLite import, GGUF conversion or fine-tuning.
