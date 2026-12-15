# id Tech 4 → SIFO Native Runtime Port

## Status

This branch is an isolated integration branch based on SIFO commit
`f731e9efa6959b6c90abf7dcaac3ec3b57c753db`.

The selected upstream reference is the official id Software Doom 3 GPL source:
- Repository: https://github.com/id-Software/DOOM-3
- Upstream branch inspected: `master`
- Relevant source areas: `neo/idlib/Heap.{h,cpp}`,
  `neo/framework/FileSystem.{h,cpp}`, and
  `neo/sys/posix/posix_threads.cpp`.

Doom 3 is an id Tech 4 codebase. This is an id Tech 4-family source port,
not a claim that the Doom 3 source tree is byte-for-byte the Quake 4 source.

## Porting rule

Reuse and adapt proven id Tech 4 subsystems where their semantics fit. Do not
embed the complete game executable or bring across renderer, audio, physics,
gameplay, asset formats, or game-specific startup. SIFO remains a neural
inference runtime and SQLite remains the canonical model store.

No upstream source file is copied into this branch until its dependencies,
license notices, additional terms, and suitability have been reviewed. The
upstream source is GPL-3.0-or-later with additional id Software terms and
contains excluded third-party code; review the exact files and distribution
obligations before vendoring or shipping derived binaries.

## Selected subsystems and adaptation

| id Tech 4 source | Proven capability to study/reuse | SIFO adaptation |
|---|---|---|
| `neo/idlib/Heap.h`, `Heap.cpp` | Page-based small/medium/large allocation, block allocators, allocation accounting | Port the allocator concepts into bounded, typed arenas for tensor staging, activations, scratch, and KV cache. Replace fixed legacy assumptions with size_t, checked arithmetic, configurable page sizes, explicit budgets, and observable high-water marks. Never globally replace Python/C++ allocation. |
| `neo/sys/posix/posix_threads.cpp` | POSIX thread primitives used by the engine | Adapt only the worker/synchronization patterns into a bounded SIFO I/O + compute worker pool. Add cancellation, back-pressure, shutdown safety, and no unbounded task queue. |
| `neo/framework/FileSystem.h`, `FileSystem.cpp` | Abstract file access, path policy, file handles, and background file operations | Preserve the abstraction boundary but replace game pak/directory assumptions with a SQLite chunk-provider interface. SQLite transactions, checksums, and schema validation remain authoritative. |
| id Tech 4 allocation/resource lifecycle patterns | Explicit ownership and lifetime management | Introduce leases/fences for Vulkan buffers; a resource cannot be recycled until its last GPU use completes. |
| id Tech 4 profiling/debug practices | Allocation and runtime diagnostics | Add SIFO counters for live/peak bytes, allocations, evictions, I/O wait, prefetch hits, and GPU completion waits. |

## Non-negotiable SIFO architecture

1. Model tensors are read from the existing SQLite chunk store; no GGUF,
   llama.cpp, llama-server, FUSE, or alternate authoritative tensor sidecar.
2. Original pinned BF16 checkpoint remains immutable. INT8/INT4 are separately
   versioned derivatives with checksums and quality/parity reports.
3. OLMo3 graph semantics, tokenizer, RoPE/YaRN, SWA/Full attention schedule,
   and KV layout remain defined by the pinned checkpoint and SIFO model code.
4. Vulkan is queried at runtime. Never hard-code a GPU memory slab.
5. UMA is one shared physical memory budget, not RAM plus VRAM.
6. Ollama is not modified, installed, restarted, or used as the inference
   backend. Any existing Ollama compatibility remains optional API-client
   compatibility only.
7. Existing model databases, weights, caches, and user data are never deleted
   or overwritten by the port.

## Implementation sequence

### A. Upstream audit and legal/dependency review
- Pin the exact upstream commit before copying any code.
- Inspect the complete allocator, POSIX thread, and filesystem dependency
  closure.
- Record per-file copyright/license notices and exclude third-party code that
  is not covered by the Doom 3 GPL grant.
- Compare upstream assumptions with SIFO's C++ standard, Python packaging,
  Vulkan backend, and supported Linux targets.

### B. Native idTech4-derived foundation
- Create a separate native C++ library under `native/idtech4_sifo/`.
- Port the smallest useful allocator primitives first; do not import the
  renderer/game framework.
- Add bounded arena interfaces and a telemetry API.
- Add a bounded worker pool based on the POSIX threading model.
- Add a storage-provider interface whose first implementation reads SIFO
  SQLite tensor chunks.

### C. Neural resource integration
- Stream one tensor tile at a time from SQLite into bounded staging.
- Reuse host and Vulkan buffers with explicit ownership and completion fences.
- Schedule prefetch only when the memory controller grants budget.
- Integrate the native layer with the existing OLMo3 graph through a narrow,
  tested binding; preserve the CPU reference as oracle.

### D. Validation gates
- Native allocator unit tests: alignment, fragmentation, limits, reuse,
  accounting, overflow rejection, and leak-free shutdown.
- Worker tests: bounded queue, cancellation, failure propagation, and clean
  shutdown.
- SQLite provider tests: ordered chunks, checksums, corruption handling,
  and no database mutation during reads.
- Vulkan tests: device limits, allocation failures, synchronization, and
  safe resource reuse.
- OLMo3 per-layer parity tests before enabling the native path by default.
- Stress tests at 2 GiB host RAM, 2 GiB discrete VRAM, and 2 GiB UMA as
  separate profiles. Report actual RSS, page cache, GPU heap, latency, and
  tokens/s. Passing simulated budget tests is not proof of hardware success.

## Current implementation status

This document records the selected source and port contract only. It does not
claim that id Tech 4 code has already been vendored, compiled, linked, or used
for inference. Those claims require actual source integration and passing
native build, unit, parity, and hardware tests.
