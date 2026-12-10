# OLMo 1B — SQLite-first out-of-core model pipeline

## Goal

Use the **already-trained AllenAI OLMo 1B checkpoint** as the starting model, but do not adopt GGUF as SIFO's canonical model format or load-the-whole-model inference design. Preserve the trained weights and run them through SIFO's SQLite-backed, chunked, demand-loading architecture.

Official starting points:
- Model/checkpoint: https://huggingface.co/allenai/OLMo-1B
- Source: https://github.com/allenai/OLMo
- OLMo core implementation: https://github.com/allenai/OLMo-core

Before ingest, pin the exact model revision and verify the upstream license, config, tokenizer files, and checkpoint hashes. The source code and trained checkpoint are distinct artifacts; retain provenance for both.

## SIFO's model path (not the conventional GGUF path)

```text
OLMo 1B source + pretrained checkpoint + tokenizer/config
                         |
              verified checkpoint importer
                         |
            optional block quantization
                         |
            SQLite tensor-chunk database
                         |
       bounded RAM cache + bounded VRAM staging
                         |
       layer-at-a-time / tensor-on-demand runtime
                         |
            token generation + KV cache
```

SQLite is the canonical local model store. Do not require GGUF conversion. Do not require loading the full checkpoint into RAM or VRAM. The runtime must query and stage only the tensor chunks needed for the current layer/operation.

## SQLite schema contract

Use a versioned schema with at least:

- `models`: model_id, upstream_name, upstream_revision, source_url, license, architecture, config_json, tokenizer_manifest, quantization, imported_at, status.
- `tensors`: tensor_id, model_id, tensor_name, dtype_original, dtype_storage, shape_json, byte_length, chunk_count, quantization_json, checksum, layer_index.
- `tensor_chunks`: tensor_id, chunk_index, byte_offset, raw_size, codec, payload BLOB, checksum.
- `tokenizer_files`: model_id, relative_name, content, checksum (or a content-addressed file table).
- `import_jobs`: source, revision, progress, state, error, timestamps.
- `runtime_events`: model load, chunk read, cache hit/miss, eviction, timings, memory measurements.

Indexes: unique(model_id, tensor_name), unique(tensor_id, chunk_index), and indexes for model/layer access. Enable foreign keys, WAL where appropriate, bounded transactions, and integrity checks. Never store all tensors as one giant BLOB.

## Importer

1. Download only after explicit model selection; resume interrupted downloads.
2. Pin revision and verify checksums before import.
3. Read original checkpoint tensors (e.g. safetensors) one tensor/chunk at a time.
4. Preserve original dtype/shape metadata and record every transformation.
5. Optionally quantize each block to a supported compact representation during ingest; keep scales/zero-points and quantization scheme metadata. Never silently change tensor values.
6. Write bounded SQLite transactions; checksum every chunk and whole tensor.
7. Verify reconstructed tensor bytes and compare numerical error after quantization.
8. Do not create GGUF as a mandatory intermediate or canonical artifact.

## Out-of-core runtime

- Resolve model manifest and tokenizer without loading all weights.
- Execute the transformer in layer order.
- Before a layer runs, fetch only its parameter chunks into a bounded staging buffer.
- Transfer/dequantize only the active layer's weights for compute.
- Evict weights immediately after their last use, retaining only a configurable LRU window.
- Prefetch the next layer asynchronously only when memory headroom permits.
- Keep activations and KV cache separately budgeted; use KV-cache quantization, context limits, and cache eviction where supported.
- Support cancellation, backpressure, bounded I/O queues, cache metrics, and recovery after interrupted imports.
- Never claim that disk-backed weights eliminate compute cost or all memory use: activations, temporary tensors, tokenizer, runtime, and KV cache still consume memory.

## 2 GB RAM + 2 GB VRAM target

This is a strict minimum design/benchmark target, not a promise that stock OLMo 1B will run at full precision. Use block quantization (initially evaluate 4-bit and 8-bit), small context, batch size 1, bounded KV cache, one active layer, and CPU/GPU staging budgets. Report measured peak RSS, VRAM/UMA, disk I/O, tokens/s, and output quality.

Do not count shared UMA as independent RAM plus VRAM. If the selected backend cannot execute the OLMo operations within the memory budget, report the limitation rather than silently switching to GGUF or changing the user's Ollama/Vulkan installation.

## Runtime/backend boundary

SQLite is a storage format, not a tensor-compute engine. Implement a real adapter that reads chunks from SQLite and supplies active layer tensors to the chosen compute backend. The first correct reference backend may use PyTorch CPU operations with bounded layer loading. Vulkan execution requires a backend that explicitly supports the required operators and staging model; do not claim that Ollama can read SQLite BLOBs directly. Existing Ollama/Vulkan stays untouched and is not the default SIFO runtime.

## Git boundary

Git versions source, schema migrations, model manifests, pinned upstream revisions, importer/runtime code, policies, skills, and reproducible workflows. Do not commit checkpoint files, SQLite model databases, caches, downloaded tokenizer binaries, or generated artifacts. Store large artifacts in the user's configured model-data directory and track hashes/manifests in Git.

## Acceptance tests

- Import a pinned OLMo 1B checkpoint into SQLite without materializing the entire model in RAM.
- Resume an interrupted import and verify every chunk checksum.
- Reconstruct a tensor exactly in lossless mode; measure bounded error in quantized mode.
- Run one forward pass by loading one layer at a time.
- Demonstrate cache bounds and eviction with instrumentation.
- Run a short generation and record peak RSS, GPU/UMA use, I/O, latency, and KV-cache footprint.
- Verify no GGUF conversion, Ollama reconfiguration, or hidden model download occurs in the default pipeline.
