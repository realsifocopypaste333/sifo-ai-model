# Vulkan–SQLite runtime design (Vulkan-required on supported GPUs)

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

This document integrates the proposed Vulkan paging approach into SIFO's
SQLite-first OLMo runtime. It is an implementation contract, not a claim that
the Vulkan backend or full inference already exists.

## 1. End-to-end data path

`pinned OLMo-1B Safetensors`
-> bounded importer
-> SQLite tensor catalog + checksummed compressed chunks
-> RAM chunk reader / bounded LRU
-> optional blockwise dequantization
-> Vulkan host-visible staging ring
-> device-local active-weight buffers
-> compute pipelines
-> activation/KV buffers
-> logits -> sampler -> tokenizer -> generated text.

SQLite remains the canonical model store. Do not create a second authoritative
`.data` sidecar. A future optional export/cache may exist only as a disposable,
rebuildable artifact with explicit provenance.

## 2. Memory ownership and budgets

### Storage (SSD/HDD)
- Holds the complete compressed model tensors, metadata, tokenizer, and config.
- Reads are chunked and checksummed.
- SQLite pages and OS page cache are included in measured host-memory use.

### System RAM
- Bounded SQLite read/decompression buffers.
- Bounded LRU of recently used tensor chunks.
- Quantization/dequantization scratch and Vulkan upload staging ring.
- Activations that are deliberately kept on the host.
- Avoid whole-tensor reconstruction except in small correctness tests.

### Vulkan device memory
- Reusable device-local buffers for the active layer's weights and compute
  intermediates.
- Reusable activation buffers and a separately budgeted KV cache.
- Descriptor sets, pipeline resources, and small metadata buffers.
- No allocation per token or per layer when reusable capacity is sufficient.
- Evict or reuse active-weight regions only after the relevant GPU work has
  completed (fence/timeline semaphore), never immediately after queue submit.

A memory budget is a hard admission-control policy, not just a target. Account
for driver allocations, alignment, descriptor/pipeline overhead, staging,
temporary matrix tiles, activations, and KV cache. On UMA, host and device
memory are shared physical memory: do not count them as independent 2 GB pools.

## 3. Vulkan device initialization

The production backend must:
1. Create a Vulkan instance and enumerate all physical devices.
2. Query device properties, limits, extensions, features, and memory heaps.
3. Select a queue family that supports compute; do not assume queue family 0.
4. Select a device based on explicit capability and memory-budget policy, not
   simply the first enumerated device.
5. Query memory requirements for every buffer and choose a compatible
   memoryTypeBits entry with required/preferred flags.
6. Create buffers with correct usage flags, allocate memory using the queried
   requirements and aligned offsets, then bind.
7. Check every Vulkan result and report the selected device and capabilities.

Do not hard-code memoryTypeIndex=0 or allocate `size_bytes` without checking
`VkMemoryRequirements.size`, alignment, and memoryTypeBits. Device-local memory
is preferred for compute weights, but upload usually needs a host-visible
staging allocation. Host-visible device-local memory may be available, but is
not guaranteed. Flush/invalidate non-coherent mapped ranges as required.

## 4. Upload, dispatch, synchronization, and reuse

Use a bounded host-visible staging ring. For each active layer:
1. Read bounded compressed chunks from SQLite.
2. Verify checksums and decompress into bounded host staging.
3. Dequantize/convert only the current tile or layer region needed.
4. Copy staging buffers into reusable device-local weight buffers.
5. Record transfer-to-compute dependencies with correct pipeline stages and
   access masks (or synchronization2 equivalents).
6. Bind descriptor sets and dispatch the compute pipeline with bounds checks.
7. Synchronize compute-to-next-compute or compute-to-host consumers.
8. Reuse or overwrite memory only after a fence/timeline semaphore confirms
   prior use is complete.

A mapped Vulkan pointer is not automatically a NumPy-compatible Python buffer.
PyVulkan pointer wrappers and host memory mapping need explicit, tested
marshalling; never assume `np.frombuffer(vk.vkMapMemory(...))` works across
bindings/drivers. Prefer a small native extension or a well-tested binding
layer for robust mapped-memory handling.

## 5. Compute shader requirements

The supplied one-shot 2048x2048 matmul is only a sketch. Production kernels
must use runtime dimensions (M, N, K), validate bounds, and support the
checkpoint's actual layouts, transposes, strides, and dtypes. A naive scalar
dot-product kernel will be slow and may exceed register or memory limits.
Start with correctness-first kernels, then add tiled/shared-memory
optimizations after comparison against a trusted CPU/reference backend.

Required operator coverage for the OLMo graph includes:
- embedding lookup;
- RMSNorm/LayerNorm as specified by the exact checkpoint implementation;
- Q/K/V projections and attention score/value operations;
- causal masking and rotary/positional behavior exactly as the model defines;
- output projection and residual paths;
- MLP activation and projections;
- final normalization and vocabulary/logit projection;
- KV-cache append/read and causal sequence handling.

Do not assume architecture details from a generic OLMo description. Read the
pinned config and upstream implementation, then test tensor names, shapes,
normalization, attention, and activation semantics against that revision.

Compile GLSL to SPIR-V reproducibly (e.g. glslangValidator or shaderc), record
compiler version and shader source hashes, validate SPIR-V, and keep generated
binaries as build artifacts rather than hand-edited source. The Vulkan backend
must fail clearly when required shader/operator support is missing.

## 6. KV cache and context policy

For a conventional multi-head attention layout with 16 layers, hidden width
2048, batch 1, sequence length 2048, and FP16 K and V, a simple upper estimate
is:

`2 (K,V) × 16 layers × 2048 tokens × 2048 values × 2 bytes = 256 MiB`.

This is an estimate based on that layout, not a substitute for checking the
pinned model's actual attention implementation. Quantized KV cache or shorter
context can reduce memory, but needs its own accuracy and correctness tests.
Reserve memory for activations, logits, temporary buffers, and the runtime;
do not spend the entire VRAM budget on KV cache.

## 7. 2 GB RAM + 2 GB VRAM benchmark policy

This is a minimum target to measure, not a guaranteed OLMo-1B configuration.
Start with batch 1, short context, blockwise INT8 weights, a small bounded
staging ring, and conservative KV-cache limits. Measure peak RSS, SQLite/OS
page cache, Vulkan heap use, UMA use, upload bandwidth, layer latency, tokens
per second, and output correctness.

On UMA, report one shared physical-memory budget and its split by process/
driver where observable. Do not add "2 GB RAM + 2 GB VRAM" as if two separate
pools exist.

The backend is accepted only after complete prompt-to-text generation works
from SQLite-resident weights under the declared budgets. Disk paging reduces
resident weight memory but does not remove compute, activation, KV-cache, or
driver memory requirements.

## 8. Why this is not automatically lighter than Ollama

A layer-paged SQLite runtime can have a lower resident-weight footprint for
some workloads, but may incur repeated disk reads, decompression, CPU/GPU
transfers, and synchronization overhead. Ollama/llama.cpp also supports
offloading and quantized execution. Therefore no general speed or memory
superiority claim is valid without a same-device, same-model, same-quantization,
same-context benchmark.

SIFO's reason for this path is a transparent SQLite/Git-managed storage and
execution architecture, not an unverified claim that it is always faster or
lighter.

## 9. Acceptance gates

- Device selection and memory-type selection tested on supported Vulkan GPUs.
- Buffer allocations honor requirements, alignment, heap limits, and budgets.
- Staging uploads, barriers, fences/timeline semaphores, and safe reuse tested.
- Every shader checks bounds and matches reference operator outputs.
- Full OLMo layer output and logits match the reference within declared
  tolerances.
- KV-cache correctness verified across prefill and token-by-token decode.
- Full prompt-to-generated-text test reads weights from SQLite.
- Peak host/device/UMA memory and throughput measured at the 2 GB target.

## 10. Review of the proposed four-file Python prototype

The proposed `compiler.py`, `vulkan_engine.py`, `runtime.py`, and
`main.py` are useful as an architectural sketch, but they must not be copied
as a production implementation. The following changes are required.

### Compiler corrections

- Do not delete an existing database or sidecar before import. Use the
  existing transactional SQLite model store and a resumable import workflow.
- Do not create a parallel `.db` + `.data` format. Keep tensor chunks,
  codec, sizes, checksums, dtype, and shape in the canonical SQLite store.
- Do not call `get_tensor()` for every complete tensor. Keep the existing
  Safetensors slice/stream importer and bound every read.
- Do not quantize the whole tensor with one scale. Import losslessly first;
  add versioned blockwise/per-output-channel quantization as a separate,
  reversible-to-float transformation with scale metadata and error tests.
- Store shape as structured JSON metadata, never Python tuple text.

### Vulkan engine corrections

The prototype's `phys_devices[0]`, queue family `0`, and
`memoryTypeIndex=0` are not valid selection strategies. Production code must
query device capabilities, compute-capable queue families, memory heaps and
memory type flags. Buffer allocation must use the queried memory requirements,
alignment and `memoryTypeBits`; the buffer usage flags must match the actual
transfer/storage/uniform roles.

The engine must also provide:
- explicit instance/device/queue/command-pool ownership and deterministic
  destruction in reverse dependency order;
- host-visible staging buffers and device-local compute buffers where
  supported, with a fallback for UMA/unified heaps;
- mapped-memory flush/invalidate for non-coherent memory;
- descriptor set layouts, descriptor pools/sets, shader modules, pipeline
  layouts, compute pipelines, command recording, dispatch and fences;
- transfer-to-compute and compute-to-transfer/compute synchronization;
- bounded reusable allocations, with no reuse until GPU completion;
- device-loss, allocation-failure, unsupported-feature and shader-load errors.

PyVulkan's mapped pointer must not be assumed to implement Python's buffer
protocol. The upload path needs a tested binding-specific copy mechanism or a
small native helper. Never rely on `numpy.frombuffer(vkMapMemory(...))`
without a real integration test on the supported binding and driver.

### Runtime corrections

- Runtime reads chunks from `SQLiteModelStore.iter_tensor_chunks()`, not a
  second mmap sidecar. If a future disk cache is introduced, it is disposable
  and rebuilt from SQLite.
- Replace `eval(shape)` with JSON metadata already returned by
  `tensor_info()`; validate dtype, rank, dimensions and byte length.
- Query the tensor catalog by model and layer metadata. Avoid broad SQL
  `LIKE` scans for every layer and avoid guessing tensor prefixes.
- A layer is not "processed" merely because its weights were uploaded.
  Dispatch every operator in the pinned OLMo graph and consume its output.
- Implement prefill, token-by-token decode, KV-cache update, logits, sampling,
  EOS/stop conditions, and tokenizer decoding before returning generated text.
- Bound the layer staging queue, decompression buffers, activation buffers,
  KV cache, and output logits. Backpressure must stop prefetch when budgets
  are reached.

### Dependency and build policy

- Keep CPU correctness/reference tests runnable without Vulkan installed; production inference on a machine with a compatible physical Vulkan GPU must use Vulkan. CPU model inference is only the hardware fallback when no compatible Vulkan GPU exists.
- Use GLSL source plus a reproducible external compiler such as
  `glslangValidator` or `glslc` to produce SPIR-V. Record compiler version
  and shader hashes. Do not add `pyshader` as a required runtime dependency
  merely because it appears in a prototype.
- A headless compute engine does not need a swapchain. WSI debug environment
  variables and presentation extensions are not prerequisites for AI compute.
- Do not reinstall, rebuild, reconfigure, or depend on the user's existing
  Ollama/Vulkan installation.

### Required implementation modules

When implementation starts, keep clear boundaries rather than a monolithic
script:

- `sifo.backends.vulkan.device`: instance/device discovery, queue and memory
  selection, capability report.
- `sifo.backends.vulkan.resources`: buffers, memory mapping, staging ring,
  allocation budget and safe lifetime.
- `sifo.backends.vulkan.pipeline`: SPIR-V loading, descriptor/pipeline setup,
  command submission and synchronization.
- `sifo.backends.vulkan.kernels`: operator kernels and shape/layout contracts.
- `sifo.runtime.layer_loader`: SQLite chunk iteration, checksums, bounded
  LRU, optional prefetch and layer eviction.
- `sifo.runtime.olmo`: pinned OLMo graph, KV cache, prefill/decode and logits.
- `sifo.runtime.generation`: tokenizer, sampler, stop conditions and text.

These are target module boundaries, not modules claimed to exist today.


## 8. Review of the proposed mmap / Python runner prototype

The four-file proposal is useful as a conceptual decomposition, but its code is
not a safe implementation and must not replace the existing SQLite chunk store.

### Storage decisions

- Keep `SQLiteModelStore` and its `tensor_chunks` BLOBs as the canonical
  source. The current schema records `shape_json`, dtype, chunk codec,
  checksums, and tensor byte lengths; runtime code must query that metadata
  rather than assume a separate `.data` file with `offset` and `comp_size`.
- Do not introduce `mmap` over a parallel `.data` file as a required path.
  It creates a second authoritative representation and bypasses the current
  chunk checksums/codec abstraction. A disposable read cache may be considered
  later, but it must be rebuildable and never become the source of truth.
- `mmap` is not a promise of zero RAM use. Accessed pages are resident in the
  OS page cache, and slicing, decompression, NumPy conversion, and dtype
  conversion can each allocate additional buffers. Include page cache and
  transient copies in peak-RSS measurements.
- Never use `eval(shape)`. Parse `shape_json` with `json.loads`, validate
  that it is a list of bounded non-negative integers, and check the product
  against the recorded byte length and dtype before allocating.
- Avoid whole-tensor `get_tensor()` for normal inference. Iterate verified
  chunks and decode only the tile/row range required by the active operator.
  Do not convert every tensor to float32; preserve supported source dtypes or
  dequantize only the current compute tile.

### Quantization and memory policy

- The proposed INT8 tensor with one scalar scale is not an acceptable default
  quality/performance trade-off. First preserve a lossless import. Add
  quantization as an explicit derived representation with versioned metadata,
  blockwise or per-output-channel scales, zero-point/packing details as
  applicable, and reconstruction-error tests.
- Treat RAM, device-local VRAM, host-visible staging, activations, KV cache,
  SQLite page cache, and driver allocations as separate measured categories.
  On UMA they share physical memory and must be budgeted together.
- Make budgets configurable and enforced by admission control. A 4 GB system
  RAM + 2 GB discrete VRAM profile can be a benchmark target; it is not a
  guarantee that OLMo-1B will fit or run acceptably. Keep the lower 2 GB RAM
  profile as a separate stretch/compatibility test rather than conflating the
  two profiles.
- Use a bounded chunk cache and staging ring. Eviction and buffer reuse are
  allowed only after the GPU completion fence/timeline value confirms that
  prior commands no longer reference the allocation.

### Vulkan implementation corrections

- The placeholder `device = ...`, `_upload_to_vram`, and dispatch methods
  are not working code. Device creation must enumerate capabilities and
  compute queues; memory selection must use each resource's
  `memoryTypeBits`, required properties, allocation size, and alignment.
- Do not reserve an arbitrary 1.5 GB pool or assume `memoryTypeIndex=0`.
  Query available heaps/budget where supported, reserve headroom for the
  driver/runtime, and reject allocations that exceed the configured budget.
- Reuse buffers and descriptor resources instead of creating/destroying
  buffers on every layer/token. Destruction immediately after queue submission
  is unsafe without completion synchronization. Implement explicit ownership,
  barriers, fences/timeline semaphores, and cleanup paths.
- CPU import, storage inspection, and reference/correctness tests must work without Vulkan installed. Production model inference on a machine with a compatible physical Vulkan GPU must use Vulkan; CPU model inference is allowed only when no such GPU exists.

### Ollama boundary and runner protocol

- `ollama_runner.py` reading arbitrary JSON lines from stdin is only a
  standalone process protocol until a real host contract is defined and
  implemented. Stock Ollama does not discover it merely because the file
  exists.
- Modelfile `ADAPTER` is for supported model adapters, not a Python executable
  or custom backend registration hook. Do not publish a Modelfile that implies
  `ollama create` / `ollama run` can load this SQLite runtime.
- The first supported integration remains the separate SIFO HTTP service
  documented in [Ollama integration](OLLAMA-INTEGRATION.md). It can expose an
  OpenAI-compatible API and, optionally, selected Ollama HTTP API routes for
  clients. That does not make SIFO appear in stock `ollama list`.
- A native Ollama backend requires a separately maintained, version-pinned
  fork/integration and its actual model lifecycle, scheduling, cancellation,
  streaming, and resource-management contract. It must remain optional and
  must not modify the user's installed Ollama service.

### Required acceptance tests before claiming a lightweight runtime

1. Import a pinned pretrained OLMo-1B checkpoint into SQLite and verify every
   tensor chunk checksum and lossless reconstruction on sampled/full fixtures.
2. Compare quantized tensor reconstruction error against documented limits.
3. Run each implemented operator against a trusted CPU reference using
   deterministic inputs and tolerances.
4. Generate real autoregressive text from SQLite-resident weights; placeholder
   output and embedding-only execution do not pass.
5. Measure peak RSS including page cache effects where observable, Vulkan heap
   usage, staging, KV cache, disk I/O, latency, and tokens/second.
6. Test cancellation, out-of-memory rejection, device loss, interrupted reads,
   and safe buffer reuse.
7. Report separate results for 4 GB RAM + 2 GB discrete VRAM and UMA/shared
   memory configurations. Never infer success from allocation alone.


## 9. Review of the proposed persistent 1.8 GB layer buffer

The suggested `_create_persistent_buffer(1800 * 1024 * 1024)` is not a safe
default for a device advertised as having 2 GB VRAM. It leaves too little or
no headroom for the driver, compute intermediates, activations, KV cache,
descriptor/pipeline allocations, alignment, and other applications. A single
large allocation may also fail even when the sum of nominal heap bytes appears
sufficient.

Use a configurable budget derived from queried heap sizes and, where
available, current memory-budget extensions. Reserve explicit headroom and
admit each resource only after querying its Vulkan memory requirements.
Allocate reusable buffers sized for actual working tiles/layers, not an
arbitrary 1.8 GB slab. If the active layer cannot fit, tile its operations
along dimensions supported by the kernel; fail with a measured capacity
diagnostic if no valid tiling strategy exists.

The sample's `get_layer_weights()` also implies materializing a whole layer
in host RAM. The production loader must iterate verified SQLite chunks and
prepare bounded tiles. A chunk size is not automatically a compute tile:
tensor layout, dtype, strides, quantization block boundaries, and operator
requirements determine the correct tile mapping.

Do not hard-code `range(16)`. Read layer count and tensor naming/layout from
the immutable checkpoint manifest/config, validate them against the imported
tensor catalog, and reject inconsistent checkpoints before inference.

Finally, `_run_compute_shader(hidden, buffer)` cannot stand in for a
transformer layer. It must execute the complete checkpoint-specific layer
graph, including normalization, Q/K/V or fused projections as applicable,
causal attention, positional behavior, output projection, MLP, residuals,
and KV-cache updates. The final hidden state must pass through final norm and
vocabulary projection to logits; sampling selects token IDs and the tokenizer
decodes generated tokens. Returning `_detokenize(hidden)` is not a valid
generation implementation.

### Buffer reuse correctness

Persistent allocations are useful only when they have explicit suballocation
and ownership rules. Track capacity, offsets, alignment, descriptor references,
and the last GPU completion value for every region. Do not overwrite a layer's
weight region until all dispatches using it have completed. Use fences or
timeline semaphores and handle timeout/device-loss paths. A buffer being
persistent does not itself prevent leaks, races, or out-of-bounds access.


## Current Vulkan execution path and GPU efficiency

The optional backend uses wgpu-native with the Vulkan backend. Device selection requests the high-performance adapter preference and records adapter information plus WebGPU device limits. It does not override vendor drivers or claim access to a portable live VRAM-budget query.

The dense projection path now has:
- **Source-precision BF16 weights.** Native OLMo checkpoint tiles remain as raw 16-bit BF16 words in the host projection cache. On Vulkan upload, two BF16 values are packed into one 32-bit word and expanded to FP32 in the shader; matrix multiplication accumulates and returns FP32. This halves BF16 weight-cache and upload bytes without converting the checkpoint values to a lower-precision format. Generic FP32 matrix inputs remain supported.
- **Whole-working-set cache admission.** OLMo reports both FP32 and BF16 dense-projection working-set sizes. The host cache and GPU weight cache retain a projection set only when the complete corresponding working set fits the configured budget. A partial autoregressive LRU would evict early layers before the next token revisits them, so oversized sets bypass that cache rather than churn.
- **Reusable weight/input/output/parameter buffers.** Models that do not fit the GPU weight cache stream through one reusable weight scratch buffer. Device scratch buffers grow only when a larger tile requires it.
- **A bounded bind-group cache.** Up to 256 bind groups are reused when the underlying GPU buffer identities and binding ranges are unchanged. The cache is invalidated when a scratch buffer grows or a cached weight buffer is evicted, preventing stale bindings.
- **A dedicated batch-1 matrix-vector shader.** Autoregressive inference processes one token at a time, so each invocation computes an output neuron rather than wasting most output-row lanes in a 16×16 matrix kernel.
- **A tiled matrix/matrix shader** for larger M, with binding sizes and dispatch dimensions constrained by the actual wgpu device limits.
- **BF16 vocabulary projection.** When the checkpoint exposes BF16 output weights, vocabulary tiles can use the same packed-BF16 Vulkan path and a separate whole-vocabulary cache-admission key.
- **Dispatch telemetry.** Cache hit/miss/eviction, model cache admission/bypass, weight uploads, scratch-buffer creations, bind-group hits/misses, dispatches, readback bytes and resident bytes are available through backend statistics. Default weight-cache limits are 1,280 MiB for discrete adapters, 384 MiB for integrated/unclassified hardware adapters and zero for software/CPU adapters. Override with `SIFO_VULKAN_WEIGHT_CACHE_MIB`; `SIFO_VULKAN_MAX_BINDING_MIB` bounds individual storage bindings.

The OLMo CPU graph also reduces host overhead: prompt prefill computes vocabulary logits only for its final prompt token; sliding-window KV storage exposes chronological ring spans without concatenating full K/V arrays; attention uses 256-token tiled online softmax with FP32 accumulation; Top-K sampling compacts to the selected candidates; stop-string decoding is skipped when no stop strings are requested; and repetition-penalty history copies only the requested tail.

**Important implementation gap:** embeddings, RMSNorm, RoPE, attention, KV-cache operations, SiLU/gating, residual connections and sampling must not be executed as CPU model operators when a compatible Vulkan GPU is present. Any operator not yet implemented on Vulkan blocks inference on that machine and must return an explicit unsupported-operator error. CPU execution of the model graph is permitted only when no compatible physical Vulkan GPU exists. SQLite/file I/O, bounded host-RAM staging, tokenization and control flow remain valid CPU work. GPU-resident execution still requires eliminating routine per-operator readback and keeping activations/KV cache on-device.


### Default GPU-first policy, installer and driver checks

The current `packaging/install.sh` and `packaging/start.sh` default to `SIFO_BACKEND=vulkan`. Explicit `--backend vulkan` is fail-closed: the server does not start or silently fall back to CPU if the hardware adapter is unavailable/unsafe, the complete transformer-projection plus vocabulary working set cannot remain resident, a required dispatch fails, or the startup smoke test reports no GPU dispatch or no resident model weights. `SIFO_BACKEND=auto` must still select Vulkan whenever a compatible physical Vulkan GPU is present; it may not select CPU because of memory pressure, benchmark results or Vulkan errors. CPU model inference is reserved for machines without a compatible physical Vulkan GPU. `SIFO_REQUIRE_VULKAN=1` makes the auto selection fail closed too.

The installer installs the Python wgpu package, then probes whether a hardware Vulkan adapter can actually be initialized. Software/CPU Vulkan adapters are rejected by default; set `SIFO_VULKAN_ALLOW_SOFTWARE=1` only for debugging. The probe reports adapter and device-limit information. It does not install packages with sudo, replace NVIDIA/AMD/Intel drivers, modify Vulkan ICD files, or change kernel modules. On Debian/Ubuntu, the installer prints the relevant Vulkan loader/Mesa package hint when the probe fails. Set `SIFO_REQUIRE_VULKAN=1` to make a missing hardware adapter a hard installation error.

**GPU scope remains hybrid until the complete graph is implemented:** this policy prioritizes Vulkan for the dense projection operators already implemented. Embedding, normalization, RoPE, attention, KV cache, activation/gating, residuals and sampling are implementation gaps until separately implemented and validated as Vulkan kernels; they must not silently run as CPU model operators on Vulkan-capable machines. Tokenization and control flow may remain on CPU. GPU-first selection does not mean full-transformer GPU execution or guaranteed maximum utilization.

### Acceptance

Run on the target device and compare CPU against Vulkan for identical matrices and complete model outputs. Record GPU model/driver, adapter type, wgpu limits, weight-cache hit rate, upload MiB, readback MiB, dispatch count, peak RSS, VRAM use, per-token latency, and tokens/second. A passing software test or adapter initialization is not proof that the real GPU path is faster. The backend must be benchmarked on the target GPU before claiming full utilization or speedup.

### Disposable memory-mapped projection cache

When the complete BF16 projection working set does not fit the RAM admission budget, SIFO may use a disposable file-backed cache instead of repeatedly decompressing the same SQLite tensor ranges. The cache is enabled only when the SQLite database has a filesystem path and the cache filesystem has enough free space for missing projection files plus a safety reserve. Set `SIFO_PROJECTION_CACHE_DIR` to place the derived cache on another filesystem.

The cache contains exact BF16 bytes for dense transformer projections and the output vocabulary matrix. Files are memory-mapped; only requested row tiles are brought into the process address space. Each tile has a small atomic marker containing its model/tensor identity, source SQLite tensor SHA-256, row range, and tile SHA-256. A missing or invalid marker causes that tile to be read again from SQLite, where compressed chunks are checked before the cache is rebuilt. The SQLite database remains the only authoritative model store. The file cache can be deleted at any time and reconstructed.

For the current OLMo 3 1B checkpoint, the layer-projection plus output-vocabulary cache is approximately 2.56 GiB. The cache is disabled when the required free disk space plus a 512 MiB reserve is unavailable; inference then retains the original SQLite path and reports the reason. The file cache avoids repeated SQLite queries and Zstandard decompression, but it does not eliminate the need to read the model working set from storage when that working set is larger than RAM. SSD speed, available RAM/page cache, and real per-token measurements still determine performance. It is not a guarantee of interactive speed on every device.
