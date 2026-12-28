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

The native OLMo 3 model now selects bounded decoded-tensor and projection-tile cache budgets from live Linux MemAvailable, with conservative upper limits. The default projection-tile cache is capped at 320 MiB and is allocated lazily; the smaller normalization-tensor cache is capped at 32 MiB. Callers may override both limits or disable either cache with a zero-byte budget. Projection tile size is independently configurable and defaults to 8 MiB.

Projection tiles are keyed by tensor name and row range. The checkpoint primes a tensor-metadata cache from its existing inventory, avoiding repeated metadata queries for every tile and token. Bounded range reads use one SQL window query to locate and fetch all intersecting chunk payloads, rather than scanning chunk metadata in Python and issuing one payload query per chunk. The first read verifies stored chunk SHA-256 values and decodes BF16 to FP32. The runtime now admits the decoded projection-tile LRU only when the complete dense-projection working set fits its configured RAM budget. When it does not fit, partial caching is bypassed: autoregressive decode traverses every projection in the same order for every token, so an undersized LRU would evict earlier layers before the next token can reuse them and consume RAM without useful hits. Cache admission, bypass, hit, miss, eviction and resident-byte counters are exposed through `cache_stats()`.

The layer inventory for small normalization vectors and optional attention biases is indexed once at checkpoint initialization instead of issuing a layer-tensor metadata query on every token. During prompt prefill, vocabulary logits are computed only for the final prompt token, because earlier prompt logits are discarded. The sliding-window KV ring exposes one or two chronological zero-copy spans; attention consumes those spans directly and joins only the smaller score arrays, avoiding a full K/V concatenation on every ring wrap. K/V conversion to FP32 is bounded to 256-token tiles, so long contexts do not require full-size temporary FP32 K/V copies. Grouped-query attention continues to keep K/V grouped by KV head and avoids `numpy.repeat`. Top-P sorting is limited to nonzero candidates after Top-K filtering rather than sorting the full vocabulary.

These are code-level memory/I/O optimizations, not a claim of measured tokens/second on every 4 GB RAM + 2 GB VRAM device. Vulkan device-buffer residency remains separately bounded by the backend and must be validated against real device-memory budget data. Record cold-cache and warm-cache latency, peak RSS, VRAM usage, context length, and tokens/second on the target machine before calling the profile production-qualified.
