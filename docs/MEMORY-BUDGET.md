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

Projection tiles are keyed by tensor name and row range. The first read still verifies the stored chunk SHA-256 values and decodes BF16 to FP32. A warm cache hit reuses the already verified decoded tile for subsequent decode steps, avoiding repeated SQLite reads, decompression and hashing while the checkpoint remains immutable. Cache hit, miss, eviction and resident-byte counters are exposed through `cache_stats()`. `close()` releases both caches.

Grouped-query attention keeps K/V tensors grouped by KV head and broadcasts query groups during the attention einsums; it no longer expands K/V with `numpy.repeat`. The KV ring cache returns zero-copy chronological slices until wraparound, and allocates joined spans only when wrapped. These changes reduce temporary allocations, especially where several query heads share each KV head.

These are code-level memory/I/O optimizations, not a claim of measured tokens/second on every 4 GB RAM + 2 GB VRAM device. Vulkan device-buffer residency remains separately bounded by the backend and must be validated against real device-memory budget data. Record cold-cache and warm-cache latency, peak RSS, VRAM usage, context length, and tokens/second on the target machine before calling the profile production-qualified.
