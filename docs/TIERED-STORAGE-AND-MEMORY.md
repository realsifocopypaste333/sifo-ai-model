# SIFO Tiered Storage, Compression and Memory Manager

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## Purpose

SIFO must keep the complete model and durable runtime state outside scarce working memory wherever technically possible. SQLite-Git is the control plane for storage layout, integrity, cache policy, lifecycle and recovery. Disk-backed storage does not remove the memory required for active computation; the runtime must budget that memory explicitly.

## Storage tiers

1. **Cold archive (.7z):** optional archival, backup and transport representation. It is not the live random-access tensor format. Restoring an archive is streamed member-by-member; never extract the entire model into RAM.
2. **Compressed tensor chunk store:** live model representation split into independently addressable chunks. Prefer Zstandard after benchmarking; each chunk has its own codec, codec version, compressed/uncompressed lengths, checksum, tensor identity, offset and provenance. A read/decompress operation is bounded to the requested chunk(s).
3. **SQLite catalog and controller:** authoritative metadata for model manifests, tensor-to-chunk mapping, storage tier, chunk integrity, access frequency, cache residency, pin counts, prefetch hints, eviction events and migration jobs. Large payloads are chunked; avoid giant single BLOBs and whole-model materialization.
4. **Host hot cache:** strictly bounded RAM cache for decoded tensor chunks, staging buffers and in-flight operations.
5. **Device hot cache:** strictly bounded Vulkan VRAM allocations (mandatory for model inference whenever a compatible physical Vulkan GPU exists) for currently useful weights, activations and working buffers.

Git versions source code, schemas, manifests, policies, codec configuration and reproducible metadata. Git must not store model weights, runtime SQLite databases, private sessions or cache contents.

## 7-Zip policy

7-Zip is useful for compact offline archives, distribution bundles and backups. It must not be assumed to provide efficient arbitrary tensor reads. Solid archives can require decompressing preceding data to reach a member, which is unsuitable for latency-sensitive random access.

The importer/restore pipeline must stream archive entries, validate path safety, expected member inventory, sizes and hashes, then write independently addressable chunks. Archive extraction must enforce disk quotas and reject path traversal, duplicate/conflicting members and unexpected files. The .7z archive is an optional source/backup artifact, not a runtime dependency.

## Live chunk codec policy

- Benchmark Zstandard levels and alternatives using representative OLMo tensor blocks.
- Optimize for bounded random reads and decompression throughput, not maximum archive compression ratio alone.
- Record codec and version per chunk so codecs can evolve without rewriting the whole model at once.
- Preserve original tensor dtype, shape, byte order and exact source hash; quantized tensors are separately identified derived artifacts with their own calibration/provenance.
- Verify compressed and uncompressed hashes during import and optionally on read according to integrity policy.
- Support resumable, transactional chunk import and garbage collection of unreferenced temporary chunks.

## SQLite-managed cache policy

SQLite owns policy and telemetry; it does not mean every cache byte is stored inside SQLite.

- Separate budgets for SQLite page cache, OS page cache, decoded tensor cache, pinned host buffers, Vulkan device allocations, activations and KV cache.
- Enforce hard caps, high/low watermarks, admission control and backpressure.
- Use a cost-aware policy considering recency, frequency, decompression cost, disk latency, tensor size and expected reuse; baseline LRU is acceptable only as a fallback.
- Pin chunks only while an operation requires them; always release pins on success, cancellation and error.
- Evict only unpinned entries. Avoid duplicate decoded copies across workers.
- Prefetch only when access patterns and available memory justify it; cancel speculative reads under pressure.
- Adapt concurrency, prefetch and cache targets to measured memory pressure and device limits.
- Expose current/peak RSS, cache hit/miss, eviction, decompression time, disk throughput, Vulkan allocation and KV usage in diagnostics.

## KV cache and context

KV cache is mutable inference state, not immutable model weights. It requires a separate budget and policy. Keep the active working set in the fastest feasible memory; investigate host-memory or disk spill only with correctness and latency benchmarks. Never claim arbitrary context lengths fit merely because model weights are disk-backed. Admission control must estimate KV, activations, workspace and concurrent request requirements before accepting work.

## Required storage lifecycle

discover → verify source → stream archive/import → chunk → compress → hash → commit catalog transaction → validate inventory → mark model available

Reads follow:

resolve tensor → query chunk map → check bounded cache → read requested chunk(s) → verify → decompress → pin/use → release → update telemetry

Tier migration and compaction must be resumable and transactional. A model must never become runnable while required chunks are missing or unverified.

## Acceptance criteria

- No full-model extraction or whole-model RAM staging during import or inference.
- A single tensor slice read touches only its required chunk(s), not an entire archive.
- All cache classes have independently configurable hard limits and observable peak usage.
- Cancellation and errors release pins and buffers.
- Corrupt, missing or mismatched chunks fail closed with actionable diagnostics.
- Archive restore is streaming, quota-limited and path-safe.
- Compression benchmarks report ratio, random-read latency, decompression CPU, peak RAM and disk I/O.
- Workload benchmarks report total peak RSS and VRAM including KV cache, activations, runtime and buffers.
- 2 GB RAM + 2 GB VRAM remains a measured acceptance target, not an assumed guarantee.

## Status

This document defines the required design. It does not claim that 7-Zip integration, adaptive cache management, tier migration or the complete constrained-memory inference path is already implemented.


## Required compute placement

Tiered storage may page model tensors from SQLite through bounded RAM staging, but it must not move model arithmetic to CPU when a compatible physical Vulkan GPU is present. VRAM pressure changes tile size/cache residency or causes a clear admission failure; it never authorizes silent CPU inference. CPU model inference is reserved for machines without a compatible physical Vulkan GPU.
