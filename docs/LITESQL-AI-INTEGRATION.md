# LiteSQL-AI integration design

This document maps the proposed `compiler.py`, `runtime.py`, and `main.py`
idea onto SIFO's existing SQLite-first OLMo pipeline. It deliberately separates
completed storage/import work from inference that is not implemented yet.

## 1. Component mapping

| LiteSQL proposal | SIFO implementation |
|---|---|
| `compiler.py` reads Safetensors | `sifo.importers.olmo_safetensors` |
| `model_map` index | `models` and `tensors` tables |
| external `.data` blob file | `tensor_chunks.payload` SQLite BLOBs |
| Zstandard compressed tensor | Per-chunk `zstd` codec in `SQLiteModelStore` |
| `runtime.py` reads weights | Planned bounded chunk/layer loader; not implemented |
| `main.py` chat | Planned tokenizer + generation CLI; not implemented |

SIFO keeps SQLite as the canonical tensor store. A second sidecar `.data`
file would create two sources of truth, complicate atomic updates, backups,
integrity checks, and recovery. The proposed mmap technique is therefore not
copied literally. SQLite returns one bounded BLOB chunk at a time; the runtime
will stage only the chunks needed for the active layer.

## 2. Import and storage contract

- Import the original, pinned `allenai/OLMo-1B` Safetensors snapshot.
- Preserve original dtype, shape, tensor name, and exact tensor bytes.
- Read Safetensors in bounded first-axis slices.
- Split the stream into bounded SQLite chunks.
- Compress each chunk independently with Zstandard; record its codec, raw
  length, and SHA-256 checksum.
- Store config/tokenizer assets as reserved `__asset__/...` tensor entries.
- Never delete an existing database or checkpoint as part of import.
- A tensor replacement is transactional. Re-running the importer is safe at
  tensor granularity, but persisted job-level resume is still outstanding.

The current importer is an ingestion stage, not a model compiler that creates
an executable model. It does not quantize, tokenize prompts, or run inference.

## 3. Quantization contract

Do not use one global scale for an entire tensor as the production format.
It can produce poor error distribution when tensor rows/blocks have different
ranges. Quantization must be a separate, versioned transformation with explicit
metadata stored alongside each tensor:

- algorithm and version (initial candidate: symmetric signed INT8);
- quantization granularity (per-output-channel or fixed-size block);
- scale values and their shape/dtype;
- zero-point policy (symmetric means zero point is zero);
- original dtype and shape;
- rounding and clipping policy;
- calibration/error statistics and source tensor checksum.

For symmetric INT8, a block scale can be computed as
`scale = max(abs(block)) / 127`; values are rounded and clipped to
`[-127, 127]`. A zero-valued block needs a defined scale such as 1.0.
Keep the original lossless imported tensors until quantized output passes
reconstruction/error tests. Quantization must operate on bounded blocks, not
materialize a whole large tensor.

## 4. Runtime contract

The real runtime must do more than embedding lookup. The planned pipeline is:

1. Load and validate the pinned model config and tokenizer assets.
2. Tokenize the actual user prompt.
3. Resolve the exact OLMo tensor names from the checkpoint manifest.
4. Load one layer's chunks into a bounded host-memory staging area.
5. Decompress and dequantize only the active layer's weights.
6. Execute the actual OLMo operations in the correct order, including
   normalization, attention, residual paths, MLP, and final projection.
7. Maintain a separately bounded KV cache and activation budget.
8. Sample the next token, append it, and stop on EOS or generation limits.
9. Evict layer weights and temporary buffers when no longer needed.

A memory-mapped file is not equivalent to a zero-copy inference engine:
decompression, dtype conversion, matrix multiplication, activations, and KV
cache still allocate memory. SQLite BLOB chunking is the storage interface;
the compute backend is a separate adapter.

## 5. Resource and backend policy

- Minimum benchmark target: 2 GB system RAM and 2 GB VRAM/UMA; this is not a
  guarantee that every configuration or context length will fit.
- Do not double-count UMA as independent system RAM and VRAM.
- Start with a small correctness/reference backend and measured memory limits.
- Add Vulkan only after the required OLMo operators, layouts, and precision
  paths are verified on the user's hardware.
- The user's existing Ollama/Vulkan installation is external and must not be
  reinstalled, reconfigured, or used as a hidden dependency.
- No mandatory GGUF export.

## 6. Acceptance tests before calling it complete

- Import a real pinned OLMo snapshot and verify every tensor checksum.
- Confirm bounded peak RSS during import and layer loading.
- Test exact lossless round-trip for each supported source dtype.
- Test quantized reconstruction error by tensor and block.
- Compare each layer's outputs against a trusted reference implementation.
- Compare logits and greedy token generation for fixed prompts.
- Demonstrate bounded RSS, VRAM/UMA, KV cache, and temporary buffers.
- Run a complete prompt-to-generated-text test from SQLite-resident weights.

Until these pass, describe the project as a SQLite checkpoint importer/storage
foundation, not a complete local AI inference engine.
