"""Memory-bounded matrix multiplication tile planning.

This estimates scratch buffers; it does not claim an optimal GPU tile.
"""
from __future__ import annotations
from dataclasses import dataclass


class TilingError(RuntimeError):
    pass


@dataclass(frozen=True)
class MatmulTile:
    m: int
    n: int
    k: int
    required_bytes: int


def estimate_matmul_tile_bytes(m, n, k, *, a_bytes=2, b_bytes=2, accumulator_bytes=4,
                               workspace_bytes=0, double_buffer=False):
    if min(m, n, k, a_bytes, b_bytes, accumulator_bytes) <= 0 or workspace_bytes < 0:
        raise ValueError("dimensions and element sizes must be positive; workspace cannot be negative")
    multiplier = 2 if double_buffer else 1
    return (multiplier * (m * k * a_bytes + k * n * b_bytes)
            + m * n * accumulator_bytes + workspace_bytes)


def choose_matmul_tile(m, n, k, budget_bytes, *, a_bytes=2, b_bytes=2,
                       accumulator_bytes=4, workspace_bytes=0, double_buffer=False,
                       candidates=(256, 128, 64, 32, 16, 8, 4, 1)):
    """Choose the largest candidate fitting A[M,K], B[K,N], C[M,N] scratch."""
    if min(m, n, k, budget_bytes) <= 0:
        raise ValueError("matrix dimensions and budget_bytes must be positive")
    valid = sorted({int(v) for v in candidates if int(v) > 0}, reverse=True)
    if not valid:
        raise ValueError("at least one positive tile candidate is required")
    for side in valid:
        tm, tn, tk = min(m, side), min(n, side), min(k, side)
        required = estimate_matmul_tile_bytes(tm, tn, tk, a_bytes=a_bytes,
            b_bytes=b_bytes, accumulator_bytes=accumulator_bytes,
            workspace_bytes=workspace_bytes, double_buffer=double_buffer)
        if required <= budget_bytes:
            return MatmulTile(tm, tn, tk, required)
    raise TilingError(f"no candidate tile fits {m}x{n}x{k} within {budget_bytes} bytes")
