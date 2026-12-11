# OLMo 3 1B Baseline — Stage 4 Instruct SFT (SIFO-native)

## Official source and architecture contract

- Hugging Face repository: [ArchSpace-Collection/OLMo3-1B-stage4-instruct](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct)
- Model-card name: **OLMo 3 1B Baseline — Stage 4 Instruct SFT**.
- Publisher: ArchSpace-Collection (community-hosted HF checkpoint; do not describe this upload as an AllenAI-owned repository).
- Architecture: `Olmo3ForCausalLM`, with the official Transformers implementation (requirement `>=4.57.6,<5`).
- Format: BF16 Safetensors, approximately 1B parameters.
- Training sequence length: 32,768; configured maximum context: 65,536.
- Attention schedule: `SWA, SWA, SWA, Full`, repeated across 16 layers.
- Sliding-window size: 4,096 tokens.
- Vocabulary: 100,278 real tokens; the padded output rows are not part of the published source tensor contract.
- SWA uses original RoPE; YaRN is applied only to Full-Attention layers.
- Q/K RMS normalization covers the full projected query and key vectors.

The model card's embedded example contains an inconsistent repository identifier. Use the repository ID above, and validate its own config and Safetensors inventory. Do not copy the alternate SiameseNorm/DepthAttention name from that snippet.

## Native SQLite setup

Install the native import/runtime dependencies in an isolated Python environment:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[import,inference]'
```

Resolve the current Hugging Face branch to an immutable SHA, download that exact snapshot, and import it into the dedicated native SQLite store:

```bash
sifo model-setup-native-olmo3
```

The command defaults to:

- SQLite database: `~/.local/share/sifo/models/olmo3-native.sqlite3`
- Model ID: `olmo3-1b-stage4-instruct`
- Snapshot directory: `~/.local/share/sifo/downloads/huggingface/models--ArchSpace-Collection--OLMo3-1B-stage4-instruct/snapshots/<commit-sha>`

The current verified model pin is `927c7e727f830e647007195de7c3cdb6508b5d87`. Setup uses that immutable commit by default. To choose a different verified commit, pass it explicitly:

```bash
sifo model-setup-native-olmo3 --revision <40-character-commit-sha>
```

The setup path resolves the Hub revision before download and then downloads that exact 40-character commit into a revision-scoped local directory. The local snapshot is retained for audit and resumption. It never overwrites an existing model ID. The manual importer offers `--replace`, but that option must be explicit and the new staging import must pass full verification before atomic promotion.

Inspect the checkpoint using the same native database default:

```bash
sifo model-info-olmo3
sifo model-verify-olmo3
```

The importer streams the Safetensors payload in bounded byte slices. BF16 tensor payloads remain opaque little-endian bytes in SQLite. It records source file and tensor hashes, tokenizer/config/chat-template assets, model provenance and original tensor metadata. Before promoting a checkpoint, it verifies database page integrity, foreign keys, every tensor/chunk checksum, every imported asset, tokenizer validity, all layers, expected parameter names, exact tensor shapes and BF16 source weight types. An incomplete or incompatible staging checkpoint cannot replace the canonical model.

## Native implementation status

Implemented foundations:

1. A streaming Safetensors-to-SQLite importer with unique staging IDs and explicit replacement policy.
2. SQLite page/foreign-key checks, whole-tensor checksums, asset inventory and tokenizer verification.
3. A native OLMo 3 parameter-name, shape and BF16 contract.
4. Out-of-core matrix projection reads from SQLite in row tiles, capped at approximately 8 MiB decoded FP32 per projection tile. Large dense matrices are not loaded as whole arrays by that projection path.
5. A CPU reference graph with Q/K RMSNorm, GQA, SWA/full causal attention, original RoPE/YaRN split, residuals, gated MLP, KV cache, vocabulary tiling and sampling.
6. A dedicated CI job comparing every hidden state and logits against the official Transformers OLMo3ForCausalLM implementation (4.57.6) using a small four-layer OLMo 3 configuration and synthetic weights. The parity test passes; this establishes operator correctness on that small fixture, not on the complete 1B checkpoint.
7. A preliminary Vulkan dense-matrix multiplication backend.

Not yet proven:

- The complete official 1B checkpoint has not been downloaded/imported and fully verified in the native SQLite database in this session.
- No real prompt has yet been shown generating text from that complete checkpoint through SIFO's native graph.
- Full-checkpoint CPU parity is not yet established.
- The complete Vulkan graph and every operator's CPU/Vulkan parity are not yet established.
- No target AMD Vulkan device has been measured for peak RSS, VRAM/heap usage, throughput or sustained generation.

The constrained-device acceptance target remains at least 2 GB system RAM and 2 GB VRAM. This is a measurement target, not a current guarantee. The default KV cache uses FP16 to reduce memory; FP32 is available for reference parity. Projection tiling and bounded small-tensor caching are implemented, but only target-machine measurements can establish actual total process and GPU memory use.

## Experimental native generation

The current native CPU command reads from the native SQLite database:

```bash
sifo model-generate-olmo3 \
  --prompt "Explain SQLite-Git orchestration" \
  --max-tokens 64 \
  --context-tokens 2048 \
  --backend cpu
```

This command is experimental. Do not advertise it as a working OLMo 3 assistant or run it against an incomplete checkpoint. It becomes a real model-generation proof only after the official 1B snapshot has been imported, verified, and produces actual prompt output through SIFO's own SQLite-backed graph.

The optional Ollama-compatible API is a SIFO-owned protocol adapter and must call the SIFO native executor directly. It is not a proxy to stock Ollama and does not install, start, stop, restart, configure or write to the user's existing Ollama service or model store. The adapter remains experimental until real-checkpoint generation has been verified.

## Pretrained-only policy

The selected artifact is the already-pretrained Stage 4 Instruct SFT checkpoint. The target workflow only resolves, downloads, validates, imports and executes these existing weights. Training, fine-tuning and LoRA specialization are not part of this model-setup or inference path.

## Retired legacy paths

The previous llama.cpp, llama-server, GGUF conversion, virtual-GGUF, FUSE mount and stock-Ollama model-creation routes are retired. Their CLI commands and setup/runner scripts are fail-closed. They are not alternate inference paths for this project.
