"""Low-overhead, streaming SHA-256 primitives for SIFO tensor storage."""
from __future__ import annotations
import hashlib
import ssl
from pathlib import Path
from typing import BinaryIO, Iterable

BytesLike = bytes | bytearray | memoryview


def _byte_view(data: BytesLike) -> memoryview:
    """Return a one-dimensional byte view, copying only non-contiguous input."""
    try:
        view = memoryview(data)
    except TypeError as exc:
        raise TypeError("SHA-256 input must support the buffer protocol") from exc
    if not view.c_contiguous:
        view = memoryview(view.tobytes())
    elif view.ndim != 1 or view.format != "B":
        view = view.cast("B")
    return view


def new_sha256():
    """Create the platform-native SHA-256 implementation used by hashlib."""
    return hashlib.sha256()


def sha256_hex(data: BytesLike) -> str:
    """Hash one bytes-like buffer without converting it to bytes first."""
    digest = new_sha256()
    digest.update(_byte_view(data))
    return digest.hexdigest()


class TensorSHA256:
    """Calculate per-chunk and whole-tensor SHA-256 in one streaming pass."""
    __slots__ = ("_tensor_digest", "byte_length", "chunk_count")

    def __init__(self) -> None:
        self._tensor_digest = new_sha256()
        self.byte_length = 0
        self.chunk_count = 0

    def add_chunk(self, data: BytesLike) -> str:
        """Add one raw chunk and return its SHA-256 hexadecimal digest."""
        view = _byte_view(data)
        # The constructor accepts the buffer directly in native code; this
        # avoids a separate Python-level update() call for every chunk.
        chunk_checksum = hashlib.sha256(view).hexdigest()
        self._tensor_digest.update(view)
        self.byte_length += view.nbytes
        self.chunk_count += 1
        return chunk_checksum

    def digest(self) -> bytes:
        return self._tensor_digest.digest()

    def hexdigest(self) -> str:
        return self._tensor_digest.hexdigest()


def sha256_file(file_obj: BinaryIO) -> str:
    """Hash a binary file object from its current position.

    Real file descriptors use hashlib.file_digest's native fast path. In-memory
    streams without a file descriptor use a bounded read loop so their current
    seek position is respected consistently across Python implementations.
    """
    if not callable(getattr(file_obj, "read", None)):
        raise TypeError("file_obj must be a readable binary file")
    try:
        file_obj.fileno()
    except (AttributeError, OSError, ValueError):
        digest = new_sha256()
        for block in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()
    return hashlib.file_digest(file_obj, "sha256").hexdigest()


def sha256_path(path: str | Path, *, buffering: int = 1024 * 1024) -> str:
    """Hash a file incrementally without loading the whole file into RAM."""
    if buffering < 1:
        raise ValueError("buffering must be positive")
    digest = new_sha256()
    with Path(path).open("rb", buffering=buffering) as stream:
        for block in iter(lambda: stream.read(buffering), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_backend_info() -> dict[str, str | bool | int]:
    """Describe the active hashlib implementation for reproducible benchmarks."""
    implementation = getattr(hashlib.sha256, "__module__", "hashlib")
    try:
        openssl_version = ssl.OPENSSL_VERSION
    except Exception:
        openssl_version = "unavailable"
    return {
        "algorithm": "sha256",
        "implementation": implementation,
        "openssl_version": openssl_version,
        "digest_bytes": hashlib.sha256().digest_size,
        "block_bytes": hashlib.sha256().block_size,
        "uses_native_hashlib_backend": implementation == "_hashlib",
    }


def sha256_chunks(chunks: Iterable[BytesLike]) -> tuple[str, int, int]:
    """Hash an iterable of buffers and return digest, byte count, chunk count."""
    digest = new_sha256()
    byte_length = 0
    chunk_count = 0
    for chunk in chunks:
        view = _byte_view(chunk)
        digest.update(view)
        byte_length += view.nbytes
        chunk_count += 1
    return digest.hexdigest(), byte_length, chunk_count
