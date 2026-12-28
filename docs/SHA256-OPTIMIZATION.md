# SIFO SHA-256 Performance and Integrity Pipeline

## Goal

SIFO keeps SHA-256 as the canonical digest for imported tensor chunks and complete tensors. The goal is to make that integrity path faster without weakening validation, changing digest semantics, or adding a mandatory third-party cryptography dependency.

## Implementation

- `src/sifo/storage/sha256.py` is the single hashing utility module. It uses CPython `hashlib.sha256`, which delegates to the platform's native hashing provider when available, commonly OpenSSL. The active implementation and OpenSSL version are reported for reproducible benchmarks.
- `TensorSHA256` updates the whole-tensor digest and the current chunk digest directly from the same buffer view. It avoids whole-tensor joins and avoids creating a second Python bytes object just to hash a chunk.
- The model-store chunk splitter yields read-only memoryview slices for complete chunks already present in a source buffer. It allocates only for chunks that must be assembled across source boundaries.
- Range reads and sequential chunk reads call the same `sha256_hex` helper, keeping verification behavior consistent.
- File hashing helpers use incremental reads or `hashlib.file_digest`; they do not load a complete checkpoint into RAM.

## Integrity rules

The whole-tensor digest and per-chunk digests are independent SHA-256 values. One cannot be reconstructed from the other. Import therefore updates both digest contexts while each raw chunk is already in memory. Reads still verify each touched raw chunk before returning bytes. Full `verify_tensor` continues to check all chunks and the whole-tensor digest.

Never replace SHA-256 with a non-cryptographic hash, skip verification, or cache a verification result for mutable storage solely to improve throughput. Optional acceleration must preserve the canonical SHA-256 output and fail closed on errors.

## Benchmark

Run on the target machine, not only in CI:

```bash
python scripts/bench_sha256.py --mib 256 --chunk-mib 4 --iterations 7
```

The report includes the active provider and median throughput for one-shot whole-tensor hashing, streamed whole-tensor hashing, and simultaneous whole-tensor plus per-chunk checksums. Compare runs on the same CPU, Python build, power mode, and input size. Also benchmark end-to-end model import and range reads, because SQLite I/O and compression may dominate raw SHA-256 time.

## Hardware acceptance

For the constrained profile, record:
- CPU model, instruction-set support, Python version, and OpenSSL version.
- SHA-256 MiB/s for several chunk sizes.
- Import throughput, cold and warm range-read latency, and CPU utilization.
- Peak RSS and SQLite WAL/database growth.
- Correct rejection of deliberately corrupted chunks and whole-tensor metadata.

The 4 GB RAM + 2 GB VRAM target is a benchmark profile, not a universal performance guarantee. A native extension or alternate provider should be added only when repeatable measurements beat the existing native hashlib path on supported hardware and produce identical standard SHA-256 vectors.
