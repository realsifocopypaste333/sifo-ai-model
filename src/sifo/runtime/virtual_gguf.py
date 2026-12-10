"""Read-only GGUF file view backed by checksummed SQLite chunks.

The GGUF file is stored as a single logical U8 tensor whose physical payload is
split into SQLite BLOB chunks. FUSE serves byte ranges without exporting a
persistent GGUF file or materializing the model in process memory.
"""
from __future__ import annotations

import errno
import os
import stat
from pathlib import Path
from typing import Iterator

from sifo.storage.model_store import SQLiteModelStore, ModelStoreError

GGUF_TENSOR_NAME = "__gguf__/model.gguf"
GGUF_MAGIC = b"GGUF"
SUPPORTED_GGUF_VERSIONS = {2, 3}


class VirtualGGUFError(RuntimeError):
    """Raised when a SQLite-backed GGUF artifact is invalid or unavailable."""


def _file_stream(path: Path, read_bytes: int) -> Iterator[bytes]:
    with path.open("rb") as handle:
        while True:
            part = handle.read(read_bytes)
            if not part:
                break
            yield part


def import_gguf(
    store: SQLiteModelStore,
    source_path: str | Path,
    *,
    model_id: str,
    read_bytes: int = 4 * 1024 * 1024,
) -> dict:
    """Stream a GGUF artifact into SQLite, keeping no permanent filesystem copy."""
    if read_bytes < 1:
        raise ValueError("read_bytes must be positive")
    source = Path(source_path).expanduser().resolve(strict=True)
    if not source.is_file():
        raise VirtualGGUFError("GGUF source must be a regular file")
    size = source.stat().st_size
    if size < 24:
        raise VirtualGGUFError("GGUF file is truncated")
    with source.open("rb") as handle:
        prefix = handle.read(8)
    if prefix[:4] != GGUF_MAGIC:
        raise VirtualGGUFError("source file does not have GGUF magic")
    version = int.from_bytes(prefix[4:8], "little")
    if version not in SUPPORTED_GGUF_VERSIONS:
        raise VirtualGGUFError(f"unsupported GGUF version: {version}")

    result = store.put_tensor_stream(
        model_id, GGUF_TENSOR_NAME, _file_stream(source, read_bytes),
        dtype="U8", shape=(size,), layer_index=None,
        compression=False,
    )
    info = store.model_info(model_id)
    manifest = dict(info["manifest"])
    manifest["virtual_gguf"] = {
        "tensor_name": GGUF_TENSOR_NAME,
        "format": "GGUF",
        "version": version,
        "size_bytes": size,
        "sha256": result["sha256"],
        "chunk_count": result["chunk_count"],
        "storage": "sqlite-chunked-blob",
        "persistent_file_export": False,
    }
    store.register_model(
        model_id,
        upstream_name=info["upstream_name"],
        upstream_revision=info["upstream_revision"],
        license=info["license"],
        manifest=manifest,
    )
    return {"model_id": model_id, **manifest["virtual_gguf"]}


class SQLiteVirtualGGUF:
    """Random-access, read-only view of a GGUF file stored in SQLite."""

    def __init__(
        self,
        store: SQLiteModelStore,
        model_id: str,
        *,
        max_read_bytes: int = 4 * 1024 * 1024,
        max_chunk_bytes: int = 64 * 1024 * 1024,
    ):
        self.store = store
        self.model_id = model_id
        self.max_read_bytes = max_read_bytes
        self.max_chunk_bytes = max_chunk_bytes
        self.info = store.tensor_info(model_id, GGUF_TENSOR_NAME)
        self.manifest = store.model_info(model_id)["manifest"].get("virtual_gguf")
        if not isinstance(self.manifest, dict):
            raise VirtualGGUFError("model manifest has no imported virtual GGUF metadata")
        if self.info["dtype"] != "U8" or self.info["shape"] != [self.info["byte_length"]]:
            raise VirtualGGUFError("virtual GGUF tensor metadata is inconsistent")
        if self.manifest.get("size_bytes") != self.info["byte_length"]:
            raise VirtualGGUFError("virtual GGUF size does not match its manifest")
        if self.manifest.get("sha256") != self.info["sha256"]:
            raise VirtualGGUFError("virtual GGUF checksum does not match its manifest")
        if self.read(0, 8)[:4] != GGUF_MAGIC:
            raise VirtualGGUFError("stored virtual GGUF has invalid magic")

    @property
    def size(self) -> int:
        return int(self.info["byte_length"])

    def read(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0 or offset > self.size:
            raise ValueError("invalid virtual GGUF read range")
        if size == 0:
            return b""
        return self.store.read_tensor_range(
            self.model_id, GGUF_TENSOR_NAME, offset, size,
            max_read_bytes=self.max_read_bytes,
            max_chunk_bytes=self.max_chunk_bytes,
        )

    def verify(self) -> dict:
        self.store.verify_tensor(self.model_id, GGUF_TENSOR_NAME)
        header = self.read(0, 8)
        version = int.from_bytes(header[4:8], "little")
        if header[:4] != GGUF_MAGIC or version not in SUPPORTED_GGUF_VERSIONS:
            raise VirtualGGUFError("stored GGUF header failed verification")
        return {
            "model_id": self.model_id,
            "size_bytes": self.size,
            "sha256": self.info["sha256"],
            "chunk_count": self.info["chunk_count"],
            "gguf_version": version,
            "verified": True,
        }


class _FuseOperations:
    """Minimal read-only FUSE operations for a single virtual model.gguf file."""

    def __init__(self, virtual_file: SQLiteVirtualGGUF):
        self.virtual_file = virtual_file

    def getattr(self, path: str, fh: int | None = None) -> dict:
        now = int(os.path.getmtime(self.virtual_file.store.path))
        if path == "/":
            return {
                "st_mode": stat.S_IFDIR | 0o555, "st_nlink": 2,
                "st_uid": os.getuid(), "st_gid": os.getgid(), "st_size": 0,
                "st_ctime": now, "st_mtime": now, "st_atime": now,
            }
        if path == "/model.gguf":
            return {
                "st_mode": stat.S_IFREG | 0o444, "st_nlink": 1,
                "st_uid": os.getuid(), "st_gid": os.getgid(),
                "st_size": self.virtual_file.size,
                "st_ctime": now, "st_mtime": now, "st_atime": now,
            }
        raise OSError(errno.ENOENT, "No such virtual GGUF path")

    def readdir(self, path: str, fh: int):
        if path != "/":
            raise OSError(errno.ENOENT, "No such directory")
        return [".", "..", "model.gguf"]

    def open(self, path: str, flags: int) -> int:
        if path != "/model.gguf":
            raise OSError(errno.ENOENT, "No such virtual GGUF path")
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_APPEND):
            raise OSError(errno.EROFS, "SQLite virtual GGUF is read-only")
        return 0

    def read(self, path: str, size: int, offset: int, fh: int) -> bytes:
        if path != "/model.gguf":
            raise OSError(errno.ENOENT, "No such virtual GGUF path")
        try:
            return self.virtual_file.read(offset, size)
        except (ValueError, ModelStoreError) as exc:
            raise OSError(errno.EIO, "SQLite virtual GGUF read failed") from exc

    def release(self, path: str, fh: int) -> int:
        return 0

    def access(self, path: str, mode: int) -> int:
        if mode & (os.W_OK | os.X_OK):
            raise OSError(errno.EROFS, "SQLite virtual GGUF is read-only")
        if path not in {"/", "/model.gguf"}:
            raise OSError(errno.ENOENT, "No such virtual GGUF path")
        return 0


def mount_virtual_gguf(
    store: SQLiteModelStore,
    model_id: str,
    mountpoint: str | Path,
    *,
    foreground: bool = True,
    max_read_bytes: int = 4 * 1024 * 1024,
) -> None:
    """Mount the SQLite GGUF tensor as a read-only file using optional fusepy."""
    try:
        from fuse import FUSE, Operations
    except ImportError as exc:
        raise VirtualGGUFError(
            "FUSE support is optional. Install the 'virtual-gguf' extra and system libfuse."
        ) from exc

    target = Path(mountpoint).expanduser().resolve()
    if not target.is_dir():
        raise VirtualGGUFError(f"mountpoint must be an existing directory: {target}")
    if any(target.iterdir()):
        raise VirtualGGUFError(f"mountpoint must be empty: {target}")

    class OperationsAdapter(_FuseOperations, Operations):
        def __init__(self, virtual_file: SQLiteVirtualGGUF):
            _FuseOperations.__init__(self, virtual_file)

    virtual_file = SQLiteVirtualGGUF(
        store, model_id, max_read_bytes=max_read_bytes
    )
    FUSE(
        OperationsAdapter(virtual_file), str(target),
        foreground=foreground, ro=True, nothreads=False,
        fsname="sifo-sqlite-gguf",
    )


def build_virtual_gguf(
    store: SQLiteModelStore,
    *,
    llama_cpp_dir: str | Path,
    model_id: str,
    quantize: str = "q4_K_M",
    read_bytes: int = 4 * 1024 * 1024,
    temp_parent: str | Path | None = None,
) -> dict:
    """Convert the canonical SQLite checkpoint, re-import GGUF, then delete temp files."""
    import tempfile

    from sifo.exporters.ollama_gguf import export_olmo3_sqlite_to_ollama_gguf

    parent = Path(temp_parent).expanduser().resolve() if temp_parent else None
    if parent is not None:
        parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sifo-virtual-gguf-", dir=parent) as temporary:
        output = Path(temporary) / "converted"
        conversion = export_olmo3_sqlite_to_ollama_gguf(
            store, output,
            llama_cpp_dir=llama_cpp_dir,
            model_id=model_id,
            quantize=quantize,
            create=False,
            overwrite=False,
        )
        virtual = import_gguf(
            store, conversion["model_file_path"],
            model_id=model_id,
            read_bytes=read_bytes,
        )
        return {
            "model_id": model_id,
            "quantization": quantize,
            "conversion_format": conversion["format"],
            "virtual_gguf": virtual,
            "temporary_export_removed": True,
            "persistent_gguf_file": False,
        }
