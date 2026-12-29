# OLMo-1B — SIFO SQLite out-of-core implementation plan

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## 1. Selected pretrained model

Use the already-trained AllenAI **OLMo-1B** checkpoint, including its matching tokenizer and configuration. The selected model is a real pretrained model; SIFO must preserve its learned weights and provenance.

Official sources:
- Checkpoint/config/tokenizer: https://huggingface.co/allenai/OLMo-1B
- OLMo source: https://github.com/allenai/OLMo
- OLMo core: https://github.com/allenai/OLMo-core

The official `allenai/OLMo-1B` config currently describes:
- 16 transformer layers
- hidden/model dimension 2048
- 16 attention heads
- maximum sequence length 2048
- embedding size 50304 and vocab size 50280 in this config
- OLMoForCausalLM architecture, SwiGLU MLP, RoPE, and tied word embeddings

These are config values, not assumptions to hardcode. Another OLMo 1B release (for example 0724 or an HF-converted variant) can have different vocab, context, tying, and tensor naming. Pin one exact repository revision and read its actual config and tokenizer before import. Do not mix checkpoint variants. [Official config reference](https://huggingface.co/allenai/OLMo-1B/blob/main/config.json).

## 2. The user's execution design — SQLite is canonical

This is not the conventional GGUF-first flow and not a whole-model load into RAM/VRAM.

```text
Pinned OLMo-1B checkpoint + source + tokenizer + config
                       |
         resumable, checksum-verified importer
                       |
        optional block quantization (INT8 / INT4)
                       |
         SQLite tensor chunks on SSD/HDD
                       |
      bounded RAM cache + bounded VRAM staging
                       |
     adaptive SQLite/RAM staging + mandatory Vulkan compute backend (CPU only when no compatible Vulkan GPU exists)
                       |
             token generation + KV cache
```

- The SQLite model database is the canonical local tensor store.
- The importer reads checkpoint tensors incrementally; it must not materialize the entire checkpoint in RAM.
- Tensor bytes are split into bounded chunks, each independently checksummed and optionally compressed.
- At inference, load only tensors needed for the current layer or a small batch of layers. Execute them, then evict them when no longer needed.
- Batch size is adaptive: start with one layer. Increase to two or four only if measured RAM/VRAM headroom allows it. Four layers is not a fixed assumption.
- Prefetch the next layer only when the memory budget allows it.
- Activations and KV cache are separate allocations and must have their own budgets.

## 3. Correct size and memory accounting

For a nominal 1-billion-parameter model, raw weight payload is approximately:
- FP32: 4.0 GB decimal
- FP16/BF16: 2.0 GB decimal
- INT8: 1.0 GB decimal
- INT4: 0.5 GB decimal

These are idealized parameter-only estimates. Real storage adds quantization scales/zero-points, alignment, metadata, embeddings, and file/database overhead. Compression is data-dependent and must not be assumed to shrink already-quantized weights substantially.

The proposed estimate of 125 MB per INT4 layer / 50 MB active chunk is not a safe estimate. Parameter distribution is not uniform: embeddings/output matrices and MLP projections can be much larger than normalization tensors. Calculate actual tensor bytes from the selected checkpoint manifest and measure peak staging memory.

The 2 GB RAM + 2 GB VRAM/UMA combination is one historical low-resource benchmark configuration, not a minimum VRAM requirement or a guarantee that the full 1B model will run smoothly. Use blockwise quantization, batch size 1, a conservative context window, bounded KV cache, and explicit CPU/GPU staging caps. Shared UMA must not be counted as separate RAM and VRAM.

## 4. SQLite data layout

The initial implementation lives in `src/sifo/storage/model_store.py`:
- `models`: model ID, upstream name/revision, license, manifest.
- `tensors`: tensor name, dtype, shape, layer index, byte length, chunk count, whole-tensor SHA-256.
- `tensor_chunks`: ordered chunk index, raw size, codec, payload BLOB, per-chunk SHA-256.
- `model_store_meta`: schema version.

The store already supports streamed insertion, bounded chunk size, zlib compression, chunk-by-chunk reads, reconstruction, and integrity verification. Tests cover round-trip and chunk integrity.

Planned schema extensions:
- original dtype vs storage dtype and quantization metadata (scheme, group/block size, scales, zero-points)
- tokenizer files or content-addressed tokenizer assets
- resumable import jobs and per-file progress
- runtime events and cache/I/O/memory metrics
- import source revision, license, file hashes, and checkpoint provenance

Do not put one whole layer or the whole model in one BLOB. Keep the existing operational state DB separate from the model DB if workload contention warrants it.

## 5. Checkpoint importer: Safetensors → SQLite

Implementation sequence:
1. Require explicit model ID/revision selection; never silently download.
2. Pin the exact model repo commit and inspect config, tokenizer, license, and weight index.
3. Download files resumably to a user-configured staging directory and verify hashes.
4. Use `safetensors.safe_open` or equivalent bounded access. Enumerate tensor names and process one tensor at a time; if a tensor is too large, stream/slice it into blocks.
5. Determine layer index from the actual model's tensor naming map; do not assume generic names such as `attn_proj` or `ff_proj` without checking the selected checkpoint.
6. Preserve original shape/dtype and map names without loss. Record any rename in an explicit mapping manifest.
7. Optionally quantize blocks during ingest. Store quantization parameters alongside each block; do not store INT4 values as INT8 without recording the packing scheme.
8. Write bounded transactions and persist import progress so interrupted jobs can resume.
9. Verify per-chunk and full-tensor hashes; test lossless reconstruction and quantization error.
10. Keep downloaded checkpoints, SQLite model DBs, tokenizer caches, and generated artifacts out of Git.

## 6. Quantization design

Implement and test INT8 first, then INT4:
- Quantize per tensor or per output-channel/group, with an explicit block size.
- Store scales and zero-points (or symmetric scale) for every quantization block.
- INT4 stores two signed 4-bit values per byte; define nibble order and signed-value encoding explicitly.
- Handle odd element counts and padding explicitly.
- Add dequantization tests against known tensors and report max/mean error and cosine similarity.
- Keep an unquantized import path for correctness tests.
- Do not quantize blindly: evaluate embedding, norm, and output tensors separately.

## 7. Loader and cache

The runtime loader must:
- Query by model, layer, and tensor name using SQLite indexes.
- Stream chunks into a bounded staging buffer; verify checksums before use.
- Maintain an LRU cache measured in bytes, not just number of tensors.
- Evict least-recently-used tensors once their last-use boundary is reached or the budget is exceeded.
- Offer explicit `unload_layer` / `unload_tensor` operations and report cache hits, misses, evictions, and bytes resident.
- Prefetch asynchronously with a bounded queue and backpressure; cancel prefetch on memory pressure.
- Avoid holding references to evicted tensors in the compute graph longer than required.

## 8. Actual inference execution

SQLite is storage, not a compute engine. The inference implementation must use a real tensor backend and the exact OLMo computation:
- token embedding lookup
- input normalization and attention projection
- RoPE and causal attention
- residual path
- SwiGLU feed-forward
- final normalization and tied/untied output projection as specified by the pinned config
- sampling and KV-cache updates

Load parameters for one layer, execute it, and release its weight staging before moving on. Retain only activations required by the forward pass and KV cache. The CPU graph is a correctness reference only; a Vulkan path is separate work and must prove operator support and memory behavior.

Do not claim that the pseudocode tensor names in a generic example are the official checkpoint names. The pinned source/config and checkpoint index are authoritative.

## 9. Ollama boundary

The user's existing Ollama Vulkan installation must remain untouched. Ollama does not directly execute SQLite BLOB tensors. SIFO's SQLite-native path is independent. A future optional export/bridge can be considered only if explicitly requested; it must not become the default or silently replace this design.

## 10. Current implementation status

Implemented in the repository:
- SQLite model catalog and tensor/chunk tables
- streamed tensor insertion with bounded chunk size
- optional zlib compression
- per-chunk and whole-tensor checksums
- ordered chunk reads and tensor reconstruction
- basic round-trip/integrity tests
- branch documentation and roadmap for pretrained OLMo 1B SQLite pipeline

Not yet implemented:
- OLMo checkpoint downloader/importer and resume logic
- actual Safetensors tensor slicing/streaming adapter
- quantization metadata and INT8/INT4 codec
- tokenizer storage/loading
- byte-bounded LRU and adaptive prefetch
- OLMo forward/generation engine consuming SQLite-loaded weights
- measured low-resource RAM/VRAM benchmark configurations (including 2 GB-class devices; not a minimum requirement)

Do not claim these pending parts are complete until code and tests exist.

## 11. Acceptance tests

- Import a pinned OLMo-1B checkpoint incrementally without loading the full checkpoint into RAM.
- Resume a deliberately interrupted import.
- Reconstruct lossless tensor bytes exactly.
- Quantize/dequantize INT8 and INT4 with measured error bounds.
- Detect and reject a corrupted chunk.
- Demonstrate LRU cache never exceeds its configured byte budget.
- Run a real OLMo forward pass loading one layer at a time.
- Generate tokens and report peak RSS, VRAM/UMA, KV-cache bytes, disk I/O, latency, and tokens/s.
- Confirm no GGUF conversion, Ollama configuration change, or hidden download occurs in the default path.
