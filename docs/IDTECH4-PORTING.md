# id Tech 4 → SIFO Native Runtime Port

## Acquired upstream engine

SIFO's `idtech4-sifo-adaptation` branch now pins the official id Software Doom 3 GPL source as a Git submodule:

- Submodule path: `third_party/idtech4`
- Upstream: https://github.com/id-Software/DOOM-3
- Pinned upstream commit: `a9c49da5afb18201d31e3f0a429a037e56ce2b9a`
- This is the official Doom 3 codebase in the id Tech 4 family; it is not claimed to be the exact Quake 4 source tree.

The submodule acquisition is complete. The upstream engine build is tracked by the dedicated GitHub Actions workflow. A successful source checkout or workflow queue is not a build result; check the run and its artifact manifest before treating the upstream binaries as available. The engine is **not linked into SIFO and is not used for AI inference**.

## What to reuse and adapt

| Upstream subsystem | Why it is worth studying | SIFO adaptation |
|---|---|---|
| `neo/idlib/Heap.h`, `Heap.cpp` | Mature page-based allocator, small/medium/large allocation paths, block allocators, memory accounting | Extract and adapt bounded typed arenas for tensor staging, activations, scratch, and KV cache. Replace legacy fixed assumptions with checked `size_t` arithmetic, runtime budgets, and high-water telemetry. |
| `neo/sys/posix/posix_threads.cpp` | Battle-tested POSIX mutex, condition-variable, thread lifecycle patterns | Adapt bounded I/O/compute workers with back-pressure, cancellation, failure propagation, and deterministic shutdown. Do not copy the old global lock model unchanged. |
| `neo/framework/FileSystem.h`, `FileSystem.cpp` | File-access abstraction, handle-oriented reads, background I/O and path boundaries | Preserve the provider abstraction, but make SQLite tensor chunks the backing provider. Do not import PK4/ZIP/game path semantics as model storage. |
| Engine resource-lifetime patterns | Explicit allocation and release points | Use leases and GPU completion fences so Vulkan resources are never recycled while in flight. |

## What not to import

Do not bring over the game renderer, OpenGL pipeline, audio, physics, gameplay,
asset formats, game startup, or unrelated tools. They do not implement neural
tensor operations and would increase the build and memory footprint.

## SIFO integration constraints

1. SQLite remains the canonical model tensor store. No GGUF, llama.cpp,
   llama-server, FUSE, or alternate authoritative tensor sidecar.
2. Keep the pinned BF16 checkpoint immutable. INT8/INT4 are separately
   versioned derivatives with checksums and quality/parity reports.
3. Keep OLMo3 graph semantics, tokenizer, RoPE/YaRN, SWA/Full attention
   schedule, and KV layout tied to the pinned checkpoint.
4. Query Vulkan capabilities and heap budgets at runtime; no hard-coded GPU
   memory slab.
5. UMA is one shared physical memory pool, not RAM plus VRAM.
6. Do not install, modify, restart, or reconfigure the user's existing Ollama.
7. Never delete or overwrite existing model databases, weights, caches, or data.

## 10-stage implementation sequence

1. Pin upstream commit and audit dependency closure, license notices, and
   excluded third-party code.
2. Build a minimal native C++ target that compiles only selected idTech4-derived
   primitives; do not build the game executable.
3. Adapt the allocator into bounded typed arenas with overflow-safe accounting,
   fragmentation tests, and clean shutdown.
4. Adapt POSIX worker patterns into a bounded task queue for SQLite reads and
   compute; add cancellation and back-pressure.
5. Implement a SQLite chunk provider with checksum validation and bounded
   staging; all reads must be non-destructive.
6. Add host-memory pressure control and a single shared budget for UMA.
7. Add persistent Vulkan resource pools with alignment, memory-type validation,
   and fence-safe reuse.
8. Connect the native runtime to the existing OLMo3 graph through a narrow
   binding while preserving the CPU reference.
9. Add per-layer numerical parity, tokenizer/generation regression, allocator,
   concurrency, storage-integrity, and Vulkan failure tests.
10. Qualify the requested 4 GiB RAM + 4 GiB discrete VRAM profile first, then
    test a 2 GiB RAM + 2 GiB VRAM constrained profile and UMA separately.
    Report RSS, page cache, device heap, I/O, latency, and tokens/s.

## Licensing and distribution gate

The Doom 3 source is GPL-3.0-or-later and carries additional id Software terms.
The upstream repository also identifies excluded third-party code. Before
copying individual files into SIFO or distributing a combined binary, review
the exact file notices, additional terms, and each dependency's license.
Preserve upstream copyright and modification notices. This document is not
legal advice.

## Current status

- [x] Create isolated SIFO integration branch.
- [x] Add official id Software Doom 3 source as a pinned submodule.
- [x] Record subsystem mapping and integration constraints.
- [ ] Audit exact upstream dependency closure and build requirements.
- [x] Add clean-room C++17 bounded memory-budget and task-scheduler primitives; their standalone CI compile and tests passed. These are SIFO-owned implementations, not copied id Tech 4 code.\n- [ ] Complete the legacy upstream Doom 3 runtime build and verify its binary artifacts.
- [ ] Integrate bounded reservations with SQLite tensor chunk streaming.\n- [ ] Add cancellation/back-pressure around SQLite reads and compute.\n- [ ] Add Vulkan resource leases tied to actual completion fences.
- [ ] Integrate and test native OLMo3 inference.
- [ ] Prove target hardware memory and performance with real benchmarks.

A submodule pointer is source acquisition, not proof of integration. Do not
mark any unchecked item complete without code, build output, and tests.
