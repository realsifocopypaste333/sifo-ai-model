# Adaptive memory budget

This is the design and implementation boundary for constrained inference.

- Host capacity comes from Linux MemAvailable, with a configurable safety margin.
- Discrete device-local capacity must come from actual Vulkan heap/budget queries; never guess VRAM.
- UMA is one shared physical pool. Do not add RAM and VRAM capacities.
- The backend supplies verified layer, activation, and workspace estimates.
- KV cache estimate for standard K/V storage: 2 * layers * context * batch * KV heads * head dimension * bytes per element. Confirm the exact OLMo cache layout and dtype first.
- Vulkan allocation still validates alignment, memoryTypeBits, allocation requirements and dispatch limits. Passing admission is not a guarantee that the driver allocates successfully.
- CPU fallback is allowed only when host RAM independently fits the active CPU layer, activations, KV cache, and runtime reserve.

Primary qualification target: 4 GB system RAM + 4 GB discrete VRAM. Also benchmark 2 GB RAM + 2 GB discrete VRAM as a constrained stretch profile and UMA separately. These are test profiles, not claims that the current runtime already passes them. Record RSS, page-cache effects, device heap budget/usage, SQLite I/O, context, prefill/decode latency and tokens/second. Record RSS, page-cache effects, device heap budget/usage, SQLite I/O, context, prefill/decode latency and tokens/second.
