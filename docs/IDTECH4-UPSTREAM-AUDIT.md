# id Tech 4 Upstream Audit — SIFO Adaptation

Date: 2026-12-15
SIFO branch: `idtech4-sifo-adaptation`
Upstream: `id-Software/DOOM-3`
Pinned upstream commit: `a9c49da5afb18201d31e3f0a429a037e56ce2b9a`

## Scope and identity

The pinned repository is the official Doom 3 GPL source in the id Tech 4 engine family. It is not the Quake 4 source tree itself. The integration branch references it as a Git submodule at `third_party/idtech4`; the game executable is not part of the SIFO runtime plan.

## Findings from source inspection

### Heap

Files inspected:
- `neo/idlib/Heap.h`
- `neo/idlib/Heap.cpp`
- `neo/idlib/Lib.h`
- `neo/idlib/precompiled.h`

Useful mechanisms:
- Small/medium/large allocation paths in `idHeap`.
- Page allocation and reuse.
- Block allocator template `idBlockAlloc<type, blockSize>`.
- Allocation and free accounting APIs.

Porting blockers / required hardening:
- `Heap.cpp` includes `precompiled.h`, which imports a very broad game-engine dependency surface (framework, renderer, sound, networking, UI, collision, game, tools).
- Heap code relies on engine global types/macros and runtime globals, including `dword`, `Mem_Alloc`, SIMD and engine diagnostics. It is not an isolated translation unit.
- Legacy sizes/counters include 32-bit `dword`/int assumptions; SIFO must use checked `size_t` arithmetic and explicit memory budgets.
- The allocator has engine-specific defrag and swap-page behavior that must not be copied blindly into tensor memory management.
- The block allocator uses legacy pointer-offset arithmetic and unbounded block growth; a SIFO port needs safe standard C++ pointer arithmetic, a hard capacity, alignment checks, and invalid/double-free detection.
- Do not globally replace C/C++ allocation in the SIFO process.

Decision: adapt the allocator architecture and selected block-allocation concepts into a bounded SIFO-owned native allocator. Do not directly compile `Heap.cpp` with its game-wide precompiled header.

### POSIX threads

Files inspected:
- `neo/sys/posix/posix_threads.cpp`
- `neo/sys/posix/posix_public.h`

Useful mechanisms:
- pthread mutex and condition-variable lifecycle.
- Event wait/trigger behavior.
- Thread creation, join, and naming patterns.

Porting blockers / required hardening:
- Source includes the game-wide `precompiled.h`, global `common` diagnostics, fixed global lock arrays, fixed event/thread tables, and engine-specific `xthreadInfo` structures.
- Thread cancellation relies on POSIX cancellation points and `pthread_cancel`; SIFO should prefer cooperative cancellation and bounded task queues.
- Shared global lock/event design is not appropriate to transplant unchanged into a neural I/O/compute scheduler.

Decision: selectively adapt POSIX lifecycle and condition-variable patterns into a bounded worker pool with cooperative stop, queue back-pressure, exception propagation, and deterministic join.

### File system

Files inspected:
- `neo/framework/FileSystem.h`
- `neo/framework/FileSystem.cpp`

Useful mechanisms:
- Handle-based file abstraction.
- Separation between callers and backing storage.
- Background I/O concepts.

Porting blockers:
- The implementation is deeply coupled to `idFile`, `idStr`, cvars, game paths, PK4/ZIP archives, downloads, and engine globals.
- It is not a suitable direct SQLite tensor reader and would import irrelevant game storage semantics.

Decision: preserve the provider/handle abstraction concept, but implement a native SIFO SQLite chunk provider using the existing `SQLiteModelStore` as canonical storage.

## Licensing gate

The pinned upstream `README.txt` identifies the GPL-3.0-or-later source, points to `COPYING.txt` for the license, describes the additional id Software terms, and enumerates excluded third-party components. A direct inspection of `COPYING.txt` at the exact pinned commit confirms that the additional-terms section is appended after the GPL text. The earlier statement that these terms were absent from the repository was incorrect and is superseded by this review.

The appended additional terms:
- Replace GPL sections 15 and 16 with id Software's warranty disclaimer and limitation-of-liability language.
- Require faithful preservation of trademark, copyright, proprietary and legal notices; provide no trademark license; prohibit endorsement/promotion using names without written permission; prohibit misrepresenting origin; and require altered source to be marked as modified.
- Add an indemnification clause when a distributor contractually assumes liability to a recipient.

The README's excluded-code list includes, among others, Curl, JPEG, OggVorbis, PropTree, OpenAL, Base64, MD4, OSS headers and other separately noticed files. The selected Heap and POSIX thread files are not themselves named in that exclusion list, but their complete transitive dependencies still require review before copying or linking. The source headers also point to the additional terms.

Therefore:
- Keep the official upstream revision pinned as a submodule and retain the complete upstream notices.
- The additional terms are present in the pinned `COPYING.txt`; there is no need to treat them as missing or request a duplicate copy before technical work can continue.
- Do not import any README-excluded third-party component without separately satisfying its license.
- Before distributing a combined SIFO binary or source adaptation, complete a file-by-file notice/dependency check and verify the combined AGPL-3.0-or-later/GPLv3-plus-additional-terms obligations. This report is not a legal opinion.
- Keep the actual source attribution and clearly mark modified id Tech 4-derived files; do not imply id Software endorsement.

This is an engineering compliance inventory, not legal advice.

## SIFO compatibility findings

Existing SIFO already has:
- A Python adaptive memory admission planner in `src/sifo/runtime/adaptive.py`.
- Matmul tile estimation in `src/sifo/runtime/tiling.py`.
- A CPU OLMo3 reference graph and KV cache in `src/sifo/runtime/olmo3_graph.py`.
- A Vulkan matmul adapter in `src/sifo/runtime/vulkan_backend.py`.
- A chunked/checksummed SQLite model store in `src/sifo/storage/model_store.py`.

These components must be extended and integrated, not replaced or duplicated. Current gaps include:
- No native C++ integration target is present in the repository tree.
- Existing Vulkan adapter accelerates matrix multiplication only and creates per-tile buffers; it is not a full neural Vulkan backend.
- Existing adaptive planner consumes a supplied hardware snapshot; it does not itself query Vulkan heap budgets.
- Existing SQLite store is the natural canonical provider; native bindings must preserve its schema and non-destructive behavior.
- Existing CI did not include `idtech4-sifo-adaptation`; the branch was added to push and pull-request triggers in `.github/workflows/ci.yml`.

## Current execution status

- [x] Pin official Doom 3 id Tech 4-family source as submodule.
- [x] Inspect Heap, POSIX thread, filesystem, and core dependency headers.
- [x] Identify major coupling and porting risks.
- [x] Locate and inspect the additional id Software terms appended to `COPYING.txt` at the pinned upstream commit; correct the earlier audit misstatement.
- [ ] Complete the file-by-file dependency and combined-license compliance review before public distribution.
- [x] Enable existing Python CI on the integration branch.
- [x] Confirm CI result for commit that enabled branch checks (both Python and OLMo3 reference-parity jobs passed).
- [ ] Finish selected-file dependency closure and combined-license review before incorporating id Tech 4-derived code.
- [ ] Add isolated native C++ build target.
- [ ] Implement and test bounded allocator adaptation.
- [ ] Implement and test bounded POSIX worker adaptation.
- [ ] Implement native SQLite tensor provider.
- [ ] Implement runtime memory and Vulkan resource manager.
- [ ] Connect native components to OLMo3 with per-layer parity.
- [ ] Run actual 2 GiB host, discrete-VRAM, and UMA hardware benchmarks.

No native engine component is yet claimed to be compiled, linked, or used for inference.
