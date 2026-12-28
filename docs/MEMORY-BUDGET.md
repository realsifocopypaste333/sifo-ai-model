# Adaptive memory budget

This is the design and implementation boundary for constrained inference.

- Host capacity comes from Linux MemAvailable, with a configurable safety margin.
- Discrete device-local capacity must come from actual Vulkan heap/budget queries; never guess VRAM.
- UMA is one shared physical pool. Do not add RAM and VRAM capacities.
- The backend supplies verified layer, activation, and workspace estimates.
- KV cache estimate for standard K/V storage: 2 * layers * context * batch * KV heads * head dimension * bytes per element. Confirm the exact OLMo cache layout and dtype first.
- Vulkan allocation still validates alignment, memoryTypeBits, allocation requirements and dispatch limits. Passing admission is not a guarantee that the driver allocates successfully.
- CPU fallback is allowed only when host RAM independently fits the active CPU layer, activations, KV cache, and runtime reserve.

Benchmark separately: 4 GB RAM + 2 GB discrete VRAM (primary), 2 GB RAM + 2 GB discrete VRAM (stretch), and UMA. Record RSS, page-cache effects, device heap budget/usage, SQLite I/O, context, prefill/decode latency and tokens/second.


## Low-memory OLMo 3 execution optimizations

The native OLMo 3 model selects bounded decoded-tensor and projection-tile cache budgets from live Linux MemAvailable. The normalization-tensor cache is capped at 32 MiB. Projection tiles retain source BF16 words when the checkpoint supports that path, so cached weights use half the host memory of decoded FP32 tiles. The automatic projection-cache budget reserves at least 768 MiB and scales the reserve with available RAM (up to 1.25 GiB), then admits up to 2 GiB of BF16 projection tiles only when the complete working set fits after the tensor cache and reserve. Callers may override either cache limit or disable it with a zero-byte budget. Projection tile size is independently configurable and defaults to 8 MiB.

Projection tiles are keyed by tensor name and row range. The checkpoint primes a tensor-metadata cache from its existing inventory, avoiding repeated metadata queries for every tile and token. Bounded range reads build and cache each tensor's immutable chunk-offset index once. Subsequent projection tiles use binary search to identify intersecting chunks and one indexed SQL query to fetch only their payloads, rather than rerunning a whole-tensor window scan for every tile. The metadata cache is invalidated when tensors are replaced or models are deleted/promoted. The first read verifies stored chunk SHA-256 values. Native BF16 tiles can remain in their source 16-bit representation for CPU caching or packed Vulkan upload; the GPU shader expands them to FP32 exactly and accumulates in FP32. The runtime admits the projection-tile LRU only when the complete source-representation working set fits its configured RAM budget. When it does not fit, partial caching is bypassed: autoregressive decode traverses every projection in the same order for every token, so an undersized LRU would evict earlier layers before the next token can reuse them and consume RAM without useful hits. Cache admission, bypass, hit, miss, eviction and resident-byte counters are exposed through `cache_stats()`.

The layer inventory for small normalization vectors and optional attention biases is indexed once at checkpoint initialization instead of issuing a layer-tensor metadata query on every token. During prompt prefill, vocabulary logits are computed only for the final prompt token, because earlier prompt logits are discarded. The sliding-window KV ring exposes one or two chronological zero-copy spans; attention consumes those spans directly and joins only the smaller score arrays, avoiding a full K/V concatenation on every ring wrap. Attention now uses tiled online softmax over 256-token K/V blocks. It accumulates the running maximum, normalization sum and weighted values in FP32, avoiding full-context score/probability arrays, K/V concatenation and full-size FP32 K/V copies. Grouped-query attention continues to keep K/V grouped by KV head and avoids `numpy.repeat`. Top-P sorting is limited to nonzero candidates after Top-K filtering rather than sorting the full vocabulary.

These are code-level memory/I/O optimizations, not a claim of measured tokens/second on every 4 GB RAM + 2 GB VRAM device. Vulkan device-buffer residency remains separately bounded by the backend and must be validated against real device-memory budget data. Record cold-cache and warm-cache latency, peak RSS, VRAM usage, context length, and tokens/second on the target machine before calling the profile production-qualified.
