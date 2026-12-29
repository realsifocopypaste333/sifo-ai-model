# Inference runtime status

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## Primary target: OLMo 3 1B Stage 4 Instruct SFT

The primary checkpoint is `ArchSpace-Collection/OLMo3-1B-stage4-instruct`. Its architecture is `Olmo3ForCausalLM`, not the legacy `hf_olmo` / `OLMoForCausalLM` architecture used by the original SIFO inference engine.

OLMo 3 model semantics that the new runtime must preserve:
- attention schedule `[SWA, SWA, SWA, Full]`;
- 4,096-token sliding window for SWA layers;
- original RoPE on SWA layers;
- YaRN only on Full-Attention layers;
- model context capacity 65,536;
- exact OLMo 3 tokenizer and chat template.

The dedicated OLMo 3 importer can store the pinned checkpoint in SQLite. This does **not** mean the checkpoint can generate text yet.

## Legacy OLMo-1 engine — not for OLMo 3

`src/sifo/runtime/olmo_engine.py` implements the older OLMo sequential block: fused Q/K/V projection, the old OLMo tensor naming scheme, its normalization and MLP assumptions, causal KV cache and output projection. It validates `model_type=hf_olmo` and is only for the legacy OLMo-1 checkpoint.

Do not pass OLMo 3 checkpoints to `OLMoEngine`. The CLI blocks the selected OLMo 3 model ID from entering this legacy generation path.

## Existing Vulkan adapter

The `VulkanComputeBackend` is the required production inference backend whenever a compatible physical Vulkan GPU is available. Every implemented model operator must execute on Vulkan; an operator not yet implemented is a blocking error, not a CPU fallback. The CPU graph is retained as a correctness reference and as a hardware fallback only when no compatible Vulkan GPU exists. Attention masks, sliding-window attention, RoPE/YaRN, KV cache, normalization, MLP orchestration, sampling and tokenization are not thereby GPU-accelerated.

Vulkan is mandatory whenever a compatible physical Vulkan GPU exists. A missing adapter, device, memory allocation or required operator must fail explicitly; CPU model inference is permitted only when no compatible physical Vulkan GPU exists.

## Required OLMo 3 acceptance sequence

1. Pin and verify the exact HF revision, config, tokenizer, chat template, weights and license metadata.
2. Import Safetensors to SQLite and verify every tensor/chunk checksum.
3. Implement the OLMo 3-specific checkpoint reader and tensor-name mapping.
4. Implement all OLMo 3 operators and the repeating SWA/full attention pattern.
5. Match logits against the pinned official Transformers implementation on deterministic prompts.
6. Implement and validate each required Vulkan operator against the reference.
7. Produce real prompt-to-text output from SQLite on the target Vulkan device.
8. Measure peak RSS, Vulkan heap usage, KV cache, latency and tokens/second.
9. Validate multi-turn chat and tool-call behavior through the SIFO API/Hermes bridge.

## Resource limits

The primary benchmark is 4 GB system RAM + 2 GB discrete VRAM; 2 GB RAM + 2 GB VRAM is stretch-only. UMA is shared physical memory. BF16 weights, activations, KV cache, attention scratch, SQLite page cache and driver overhead must all be accounted for. No hardware fit or performance guarantee is made before measurement.

## Legacy OLMo-1 generation

The existing legacy CLI generation path remains available for its own imported `hf_olmo` checkpoint only. It is not the selected model path and is not a fallback for OLMo 3.

## Native context budget and serving defaults

The pinned Stage 4 model manifest records a 32,768-token training sequence and a 65,536-token maximum context. SIFO's native CLI and native Ollama-compatible server now default to **32,768 context tokens** instead of 2,048. This is a real graph/KV-cache capacity increase, not only prompt truncation or client-side metadata.

Use `--context-tokens 65536` to request the checkpoint's full architectural limit, or set `SIFO_CONTEXT_TOKENS=65536` when launching `sifo-start`. The serving process must be restarted after changing the setting. The actual graph rejects any value above the checkpoint's configured maximum. Higher context increases KV-cache memory use; 32K remains the recommended default, while 64K should be selected only when the host has enough RAM/VRAM. A client's `num_ctx` option may lower the active context for a request, but cannot increase the server graph's startup capacity.

## Native low-memory decode optimization

The native Vulkan path supports a runtime-only per-output-channel INT8 projection cache. The authoritative SQLite checkpoint remains BF16; BF16 tiles are quantized when first admitted to the device cache, dequantized in the shader, and accumulated in FP32. The cache admission estimate includes both transformer projections and the vocabulary head. On a discrete GPU, the default cache budget is 1,280 MiB; use `SIFO_VULKAN_WEIGHT_CACHE_MIB` to lower it for display/driver headroom.

During prompt prefill, the runtime keeps batched fused projections. During one-token decode, it reuses the fused INT8 device tiles directly and avoids rereading projection tiles from SQLite or the file-backed cache. The vocabulary projection default tile is 8,192 rows rather than 2,048 to reduce per-token dispatch/readback overhead. Auto backend mode may retry a request on CPU only when a Vulkan backend error occurs before any text has been emitted. Explicit `--backend vulkan` remains fail-closed.

INT8 cache mode is an approximate-weight execution path, not bit-identical BF16 inference. It uses symmetric per-output-channel scales and FP32 accumulation. Compare answer quality against the BF16 CPU correctness reference on representative prompts before treating it as production-accurate. Set `SIFO_VULKAN_WEIGHT_FORMAT=bfloat16` to select the BF16 GPU path where memory allows. Quantization does not change the source checkpoint or the saved model weights.


For low-RAM hosts, the decoded host projection LRU is capped at 128 MiB by default rather than using nearly all currently available memory. Set `SIFO_HOST_PROJECTION_CACHE_MIB` to raise that cap for systems without a compatible Vulkan GPU and with more RAM, or set it to `0` to keep decoded BF16 tiles file-backed. The disposable, checksum-verified projection mmap remains rebuildable from SQLite.


### Bounded-memory prompt prefill

Prompt prefill is processed in 128-token chunks. K/V for the current layer is prepared in bounded chunks, then query, attention output, and gate/up MLP activations are computed chunk-by-chunk. The final layer K/V is committed to the normal bounded/full-attention or SWA ring cache only after that layer has completed. Absolute query/key positions preserve causal masking across chunk boundaries, and sliding-window attention skips key tiles older than the active window. This reduces peak activation memory; it does not reduce the configured prompt-token budget or discard prompt text. Chunked prefill is covered by parity tests against sequential token forward and full-sequence sliding attention.
