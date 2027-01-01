# P8 — Adaptive Hierarchical Memory & Long-Context Inference

**Status:** P8.1 foundation in progress. This document is a design and implementation contract, not a claim that million-token native attention or full GPU-resident OLMo 3 has been delivered.

**Base:** `sifo-ai-native-004` after P7 merge  
**Work branch:** `p8-adaptive-hierarchical-memory`

## Goals

1. Make host RAM, Vulkan device memory, and disposable disk caches explicitly bounded.
2. Reserve mandatory inference memory before admitting optional caches.
3. Admit optional caches deterministically by priority and available bytes.
4. Treat UMA as one shared physical pool; never add RAM and VRAM views.
5. Fail closed when mandatory Vulkan inference allocations do not fit. Never demote model arithmetic to ordinary CPU.
6. Build toward large knowledge collections using indexed retrieval, without falsely extending the checkpoint's native attention window.

## P8.1 delivered foundation

`src/sifo/runtime/memory_manager.py` provides a pure deterministic planner:

- Hardware snapshots carry host available bytes, Vulkan device budget/usage, disk free bytes, UMA classification, and device identity.
- Mandatory host demand includes staging, decompression, and runtime reserves.
- Mandatory device demand includes KV, activation, workspace, and runtime reserves.
- Optional cache candidates declare tier, byte size, priority, and purpose.
- Admission is stable: descending priority, then lexical cache name.
- Disk cache admission reserves free-space headroom and remains disposable.
- A mandatory memory shortfall raises `MemoryAdmissionError`; the planner never chooses a CPU inference fallback.

This is planning only. It does not allocate Vulkan buffers, create cache contents, or alter the existing inference path. Production integration must use fresh Vulkan memory queries and the existing resource-lifetime/fence rules.

## Memory tiers

| Tier | Location | Intended contents | Authority |
|---|---|---|---|
| L0 | Vulkan device memory | Active weight/projection tiles, activations, request KV | Rebuildable runtime state |
| L1 | Host RAM | Bounded staging, decompression, small metadata/vector cache | Rebuildable runtime state |
| L2 | Local disk / mmap | Verified projection tiles and other disposable cache data | Rebuildable from SQLite |
| L3 | SQLite knowledge store + indexes | Original documents, chunk metadata, provenance, summaries | Canonical persistent data |

Model tensors remain sourced from the immutable, checksum-verified SQLite checkpoint. Knowledge attachments and indexes are separate from model tensor records.

## P8 milestone sequence

### P8.1 — Admission foundation
- Add deterministic multi-tier budget planning.
- Test mandatory reservations, optional priority, disk reserve, UMA accounting, and fail-closed behavior.
- Keep planner disconnected from production until adapter inputs are verified.

### P8.2 — Cache observability and lifecycle
- Define cache identity by model revision, tensor, dtype/quantization, shape, tile range, and cache schema version.
- Track requested/admitted/bypassed/hit/miss/evicted/corrupt bytes separately.
- Tie every GPU eviction to completed Vulkan work; never recycle in-flight buffers.
- Add concurrent request isolation and cancellation tests.

### P8.3 — Projection/weight cache admission
- Trace the actual SQLite tile -> host staging -> Vulkan upload -> projection execution path.
- Fix the mismatch where native projection reads bypass the file sidecar / host cache or where cache admission remains false.
- Reuse already-resident compatible GPU tiles during decode.
- Keep BF16 as the correctness reference; qualify INT8 per-output-channel cache separately with numerical and task-quality gates.
- Verify actual reductions in SQLite reads and host-to-device upload bytes.

### P8.4 — Request-owned paged KV
- Preserve OLMo 3's exact 3:1 sliding-window/full-attention layer schedule.
- Use bounded ring storage for SWA layers and a block/page allocator for full-attention layers where semantics permit.
- Tag blocks with model revision, request/generation ID, layer, absolute position, dtype, and allocation generation.
- Test wraparound, concurrent sessions, cancellation, reuse-after-fence, and cached-vs-uncached logits.
- Do not assume every layer can use a 4,096-token ring: full-attention layers retain their required history.

### P8.5 — Adaptive prefill and tiled attention
- Select chunk sizes from measured host/device headroom and kernel limits.
- Apply bounded queues and backpressure to SQLite reads, decompression, upload, and dispatch.
- Overlap read/upload only when staging slots and Vulkan synchronization make it safe.
- Compare chunked prefill against the reference for hidden states, logits, and generated token IDs.

### P8.6 — Million-token knowledge memory
- Store documents as immutable, hashed source objects with chunk-level provenance.
- Build lexical and semantic indexes with versioned embeddings and explicit model identity.
- Retrieve relevant chunks, neighboring context, and source citations; apply reranking and deduplication.
- Keep summaries hierarchical and traceable to source chunks; never treat generated summaries as source truth.
- Enforce tenant/conversation boundaries, deletion semantics, quotas, and parser isolation.
- Report corpus tokens indexed separately from tokens passed into native model attention.

### P8.7 — Hardware and release qualification
- Run software Vulkan and physical Vulkan as separately labelled environments.
- Record exact GPU, driver, Vulkan features, memory heaps, model revision, context, batch, cache budgets, peak RSS/VRAM/UMA, transfer bytes, TTFC, prefill/decode latency, and tokens/s.
- Require parity, cache integrity, lifecycle, cancellation, memory safety, and regression gates.
- Do not claim full GPU-resident inference until all transformer operators and activation/KV residency gates pass.

## Million-token correctness boundary

The pinned OLMo 3 model's architectural maximum context is 65,536 tokens. P8 must not claim that an external memory index turns this checkpoint into a one-million-token native-attention model.

The million-token target means that SIFO can index and search a corpus containing millions of tokens, retrieve evidence for a question, and assemble a bounded prompt for the model. Native attention remains within the selected checkpoint's context limit unless a different model with a genuinely supported longer context is imported and qualified.

## Release invariants

- SQLite remains authoritative for model tensors.
- Cache corruption is detected and cache data is rebuildable.
- No unbounded queue or implicit allocation growth.
- UMA capacity is never double-counted.
- No CPU model-arithmetic fallback on Vulkan-capable paths.
- No reuse/free of a GPU allocation before submitted work is complete.
- No context truncation or retrieval omission is silent.
- Every answer derived from external knowledge can identify its source chunks.
- Performance claims are tied to named hardware and reproducible workloads.

## Current limitations

P8.1 is a planner and test foundation only. It does not yet connect to Vulkan allocator decisions, fix projection-cache admission, add paged KV, implement semantic retrieval, or provide million-token native attention. Those are separate milestones and must be measured independently.
