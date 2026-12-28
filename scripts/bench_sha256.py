#!/usr/bin/env python3
"""Benchmark SIFO SHA-256 paths on the current machine."""
from __future__ import annotations
import argparse
import hashlib
import statistics
import time
from sifo.storage.sha256 import TensorSHA256, sha256_backend_info


def _median_seconds(action, iterations):
    timings = []
    result = ""
    for _ in range(iterations):
        start = time.perf_counter()
        result = action()
        timings.append(time.perf_counter() - start)
    return statistics.median(timings), result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mib", type=int, default=64)
    parser.add_argument("--chunk-mib", type=int, default=4)
    parser.add_argument("--iterations", type=int, default=5)
    args = parser.parse_args()
    if min(args.mib, args.chunk_mib, args.iterations) < 1:
        parser.error("all numeric arguments must be positive")

    size = args.mib * 1024 * 1024
    chunk_bytes = args.chunk_mib * 1024 * 1024
    pattern = bytes(range(256))
    payload = (pattern * ((size + 255) // 256))[:size]
    view = memoryview(payload)

    def one_shot():
        return hashlib.sha256(view).hexdigest()

    def streamed_whole():
        digest = hashlib.sha256()
        for offset in range(0, size, chunk_bytes):
            digest.update(view[offset:offset + chunk_bytes])
        return digest.hexdigest()

    def previous_storage_path():
        whole = hashlib.sha256()
        chunk_checksums = []
        for offset in range(0, size, chunk_bytes):
            chunk = view[offset:offset + chunk_bytes]
            whole.update(chunk)
            chunk_checksums.append(hashlib.sha256(chunk).hexdigest())
        return whole.hexdigest(), chunk_checksums

    def optimized_storage_path():
        digest = TensorSHA256()
        chunk_checksums = []
        for offset in range(0, size, chunk_bytes):
            chunk_checksums.append(digest.add_chunk(view[offset:offset + chunk_bytes]))
        return digest.hexdigest(), chunk_checksums

    print("SHA-256 backend:", sha256_backend_info())
    print(f"Input: {args.mib} MiB | storage chunk: {args.chunk_mib} MiB")
    baseline = hashlib.sha256(payload).hexdigest()
    for label, action in (
        ("one-shot whole tensor", one_shot),
        ("streamed whole tensor", streamed_whole),
    ):
        elapsed, result = _median_seconds(action, args.iterations)
        if result != baseline:
            raise RuntimeError(f"digest mismatch in benchmark case: {label}")
        throughput = args.mib / elapsed if elapsed else float("inf")
        print(f"{label}: {elapsed:.6f}s median, {throughput:.1f} MiB/s")

    previous = previous_storage_path()
    optimized = optimized_storage_path()
    if previous != optimized or previous[0] != baseline:
        raise RuntimeError("old and optimized storage paths produced different SHA-256 values")
    for label, action in (
        ("previous storage path (tensor + chunk SHA-256)", previous_storage_path),
        ("optimized storage path (tensor + chunk SHA-256)", optimized_storage_path),
    ):
        elapsed, result = _median_seconds(action, args.iterations)
        if result != previous:
            raise RuntimeError(f"digest mismatch in benchmark case: {label}")
        throughput = args.mib / elapsed if elapsed else float("inf")
        print(f"{label}: {elapsed:.6f}s median, {throughput:.1f} MiB/s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
