"""SQLite-backed, read-only virtual GGUF assembled from independently stored tensors.

GGUF metadata is preserved byte-for-byte. Tensor payloads are imported as
separate checksummed SQLite tensors; the FUSE view synthesizes the GGUF header
and maps file byte ranges to those tensor chunks. No monolithic GGUF is kept.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Iterator

from sifo.storage.model_store import SQLiteModelStore, ModelStoreError

GGUF_MAGIC = b"GGUF"
SUPPORTED_GGUF_VERSIONS = {2, 3}
METADATA_ASSET = "gguf/metadata.bin"
TENSOR_PREFIX = "__gguf_tensor__/"
STAGING_PREFIX = "__gguf_staging__/"
# GGML block size and byte size. Unsupported quantization types fail closed.
GGML_TYPE_LAYOUT = {
    0: (1, 4), 1: (1, 2), 2: (32, 18), 3: (32, 20),
    6: (32, 22), 7: (32, 24), 8: (32, 34), 9: (32, 40),
    10: (256, 84), 11: (256, 110), 12: (256, 144),
    13: (256, 176), 14: (256, 210), 15: (256, 292),
    16: (256, 66), 17: (256, 74), 18: (256, 98),
    19: (256, 50), 20: (32, 18), 21: (256, 110),
    22: (256, 82), 23: (256, 136), 24: (1, 1),
    25: (1, 2), 26: (1, 4), 27: (1, 8), 28: (1, 8),
    29: (256, 56), 30: (1, 2), 31: (256, 54), 32: (256, 66),
}
_META_SCALARS = {
    0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4,
    6: 4, 7: 1, 10: 8, 11: 8, 12: 8,
}


class VirtualGGUFError(RuntimeError):
    """Raised when a GGUF source or SQLite virtual view is invalid."""


class _Reader:
    def __init__(self, handle):
        self.handle = handle

    def read(self, size: int) -> bytes:
        if size < 0:
            raise VirtualGGUFError("negative GGUF read size")
        data = self.handle.read(size)
        if len(data) != size:
            raise VirtualGGUFError("truncated GGUF structure")
        return data

    def u32(self) -> int:
        return struct.unpack("<I", self.read(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.read(8))[0]

    def string(self, *, limit: int = 16 * 1024 * 1024) -> str:
        length = self.u64()
        if length > limit:
            raise VirtualGGUFError("GGUF string exceeds safety limit")
        try:
            return self.read(length).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise VirtualGGUFError("GGUF string is not valid UTF-8") from exc

    def skip_string(self) -> None:
        length = self.u64()
        if length > 256 * 1024 * 1024:
            raise VirtualGGUFError("GGUF metadata string exceeds safety limit")
        self.read(length)


def _skip_meta_value(reader: _Reader, value_type: int) -> int | None:
    if value_type in _META_SCALARS:
        raw = reader.read(_META_SCALARS[value_type])
        if value_type == 4:
            return struct.unpack("<I", raw)[0]
        if value_type == 10:
            return struct.unpack("<Q", raw)[0]
        return None
    if value_type == 8:
        reader.skip_string()
        return None
    if value_type == 9:
        element_type = reader.u32()
        count = reader.u64()
        if count > 10_000_000:
            raise VirtualGGUFError("GGUF metadata array exceeds safety limit")
        for _ in range(count):
            _skip_meta_value(reader, element_type)
        return None
    raise VirtualGGUFError(f"unsupported GGUF metadata value type: {value_type}")


def _align(value: int, alignment: int) -> int:
    return ((value + alignment - 1) // alignment) * alignment


def _tensor_nbytes(dimensions: list[int], ggml_type: int) -> int:
    layout = GGML_TYPE_LAYOUT.get(ggml_type)
    if layout is None:
        raise VirtualGGUFError(f"unsupported GGML tensor type id: {ggml_type}")
    block_elements, block_bytes = layout
    elements = 1
    for dimension in dimensions:
        if dimension < 0:
            raise VirtualGGUFError("negative GGUF tensor dimension")
        elements *= dimension
    if elements % block_elements:
        raise VirtualGGUFError(
            f"tensor element count {elements} is invalid for GGML type {ggml_type}"
        )
    return (elements // block_elements) * block_bytes


def _range_is_zero(path: Path, offset: int, length: int) -> bool:
    with path.open("rb") as handle:
        handle.seek(offset)
        remaining = length
        while remaining:
            part = handle.read(min(1024 * 1024, remaining))
            if not part or any(part):
                return False
            remaining -= len(part)
    return True


def _parse_gguf(path: Path) -> dict:
    file_size = path.stat().st_size
    with path.open("rb") as handle:
        reader = _Reader(handle)
        if reader.read(4) != GGUF_MAGIC:
            raise VirtualGGUFError("source file does not have GGUF magic")
        version = reader.u32()
        if version not in SUPPORTED_GGUF_VERSIONS:
            raise VirtualGGUFError(f"unsupported GGUF version: {version}")
        tensor_count = reader.u64()
        metadata_count = reader.u64()
        if tensor_count < 1 or tensor_count > 1_000_000 or metadata_count > 1_000_000:
            raise VirtualGGUFError("GGUF tensor or metadata count is outside safety limits")
        metadata_start = handle.tell()
        alignment = 32
        for _ in range(metadata_count):
            key = reader.string()
            value_type = reader.u32()
            value = _skip_meta_value(reader, value_type)
            if key == "general.alignment":
                if value_type not in {4, 10} or not isinstance(value, int):
                    raise VirtualGGUFError("general.alignment must be an unsigned integer")
                alignment = value
        if alignment < 1 or alignment > 4096 or alignment & (alignment - 1):
            raise VirtualGGUFError("GGUF alignment must be a power of two up to 4096")
        metadata_end = handle.tell()
        handle.seek(metadata_start)
        metadata_bytes = handle.read(metadata_end - metadata_start)
        handle.seek(metadata_end)

        descriptors = []
        seen = set()
        for index in range(tensor_count):
            name = reader.string()
            if not name or name in seen:
                raise VirtualGGUFError(f"empty or duplicate GGUF tensor name: {name!r}")
            seen.add(name)
            dimension_count = reader.u32()
            if dimension_count > 8:
                raise VirtualGGUFError(f"GGUF tensor has too many dimensions: {name}")
            dimensions = [reader.u64() for _ in range(dimension_count)]
            ggml_type = reader.u32()
            offset = reader.u64()
            byte_length = _tensor_nbytes(dimensions, ggml_type)
            descriptors.append({
                "index": index, "name": name, "dimensions": dimensions,
                "ggml_type": ggml_type, "source_offset": offset,
                "byte_length": byte_length,
            })
        tensor_info_end = handle.tell()
        data_start = _align(tensor_info_end, alignment)
        if not _range_is_zero(path, tensor_info_end, data_start - tensor_info_end):
            raise VirtualGGUFError("GGUF header alignment padding contains non-zero bytes")
        if data_start > file_size:
            raise VirtualGGUFError("GGUF tensor data section is truncated")
        ordered = sorted(descriptors, key=lambda item: item["source_offset"])
        previous_end = 0
        for item in ordered:
            offset = item["source_offset"]
            end = offset + item["byte_length"]
            if offset % alignment or offset < previous_end or end > file_size - data_start:
                raise VirtualGGUFError(f"invalid or overlapping GGUF tensor range: {item['name']}")
            if not _range_is_zero(path, data_start + previous_end, offset - previous_end):
                raise VirtualGGUFError("GGUF alignment padding contains non-zero bytes")
            previous_end = end
        if not _range_is_zero(path, data_start + previous_end, file_size - data_start - previous_end):
            raise VirtualGGUFError("GGUF trailing padding contains non-zero bytes")
    return {
        "version": version, "tensor_count": tensor_count,
        "metadata_count": metadata_count, "alignment": alignment,
        "metadata_bytes": metadata_bytes, "data_start": data_start,
        "file_size": file_size, "tensors": descriptors,
    }


def _hash_file(path: Path, read_bytes: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            part = handle.read(read_bytes)
            if not part:
                break
            digest.update(part)
    return digest.hexdigest()


def _stream_range(path: Path, offset: int, length: int, read_bytes: int) -> Iterator[bytes]:
    with path.open("rb") as handle:
        handle.seek(offset)
        remaining = length
        while remaining:
            part = handle.read(min(read_bytes, remaining))
            if not part:
                raise VirtualGGUFError("unexpected EOF while importing GGUF tensor")
            remaining -= len(part)
            yield part


def _write_string(value: str) -> bytes:
    encoded = value.encode("utf-8")
    return struct.pack("<Q", len(encoded)) + encoded


def _build_header(manifest: dict, metadata_bytes: bytes) -> tuple[bytes, list[dict], int]:
    tensors = manifest["tensors"]
    alignment = int(manifest["alignment"])
    cursor = 0
    descriptors = []
    for item in tensors:
        cursor = _align(cursor, alignment)
        descriptor = dict(item)
        descriptor["offset"] = cursor
        cursor += int(descriptor["byte_length"])
        descriptors.append(descriptor)

    header = bytearray(
        GGUF_MAGIC + struct.pack(
            "<IQQ", int(manifest["version"]), len(descriptors),
            int(manifest["metadata_count"]),
        )
    )
    header.extend(metadata_bytes)
    for item in descriptors:
        header.extend(_write_string(item["name"]))
        dimensions = item["dimensions"]
        header.extend(struct.pack("<I", len(dimensions)))
        for dimension in dimensions:
            header.extend(struct.pack("<Q", int(dimension)))
        header.extend(struct.pack("<IQ", int(item["ggml_type"]), int(item["offset"])))
    data_start = _align(len(header), alignment)
    header.extend(bytes(data_start - len(header)))
    return bytes(header), descriptors, cursor


def import_gguf(
    store: SQLiteModelStore,
    source_path: str | Path,
    *,
    model_id: str,
    read_bytes: int = 4 * 1024 * 1024,
) -> dict:
    """Parse GGUF and store each tensor separately; never store the monolithic file."""
    if read_bytes < 1:
        raise ValueError("read_bytes must be positive")
    source = Path(source_path).expanduser().resolve(strict=True)
    if not source.is_file():
        raise VirtualGGUFError("GGUF source must be a regular file")
    parsed = _parse_gguf(source)
    source_sha256 = _hash_file(source, read_bytes)
    import_id = uuid.uuid4().hex
    staging_prefix = f"{STAGING_PREFIX}{import_id}/"
    staged_names = []
    tensor_manifest = []
    try:
        metadata_name = f"__asset__/gguf-staging-{import_id}/metadata.bin"
        metadata_result = store.put_tensor_stream(
            model_id, metadata_name,
            (parsed["metadata_bytes"][i:i + read_bytes]
             for i in range(0, len(parsed["metadata_bytes"]), read_bytes)),
            dtype="BYTES", shape=(len(parsed["metadata_bytes"]),),
            compression=False,
        )
        staged_names.append(metadata_name)

        for item in parsed["tensors"]:
            tensor_name = f"{staging_prefix}{item['index']:08d}"
            staged_names.append(tensor_name)
            stream = _stream_range(
                source, parsed["data_start"] + item["source_offset"],
                item["byte_length"], read_bytes,
            )
            result = store.put_tensor_stream(
                model_id, tensor_name, stream,
                dtype=f"GGML:{item['ggml_type']}",
                shape=tuple(item["dimensions"]),
                layer_index=None,
                compression=False,
            )
            tensor_manifest.append({
                "name": item["name"],
                "dimensions": item["dimensions"],
                "ggml_type": item["ggml_type"],
                "byte_length": item["byte_length"],
                "tensor_name": f"{TENSOR_PREFIX}{item['index']:08d}",
                "sha256": result["sha256"],
            })

        info = store.model_info(model_id)
        manifest = dict(info["manifest"])
        manifest["virtual_gguf"] = {
            "format": "GGUF",
            "version": parsed["version"],
            "alignment": parsed["alignment"],
            "metadata_count": parsed["metadata_count"],
            "metadata_asset": "gguf/metadata.bin",
            "tensor_count": len(tensor_manifest),
            "tensors": tensor_manifest,
            "source_file_bytes": parsed["file_size"],
            "source_sha256": source_sha256,
            "storage": "sqlite-per-tensor-chunks",
            "persistent_gguf_file": False,
            "monolithic_gguf_blob": False,
        }
        with store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM tensors WHERE model_id=? AND tensor_name LIKE ?",
                (model_id, f"{TENSOR_PREFIX}%"),
            )
            conn.execute(
                "DELETE FROM tensors WHERE model_id=? AND tensor_name=?",
                (model_id, "__asset__/gguf/metadata.bin"),
            )
            for index, item in enumerate(tensor_manifest):
                staged = f"{staging_prefix}{index:08d}"
                final = item["tensor_name"]
                conn.execute(
                    "UPDATE tensors SET tensor_name=? WHERE model_id=? AND tensor_name=?",
                    (final, model_id, staged),
                )
            conn.execute(
                "UPDATE tensors SET tensor_name=? WHERE model_id=? AND tensor_name=?",
                (f"__asset__/gguf/metadata.bin", model_id, metadata_name),
            )
            conn.execute(
                "UPDATE models SET manifest_json=? WHERE model_id=?",
                (json.dumps(manifest, sort_keys=True), model_id),
            )
        return {
            "model_id": model_id,
            "format": "GGUF",
            "version": parsed["version"],
            "tensor_count": len(tensor_manifest),
            "source_file_bytes": parsed["file_size"],
            "source_sha256": source_sha256,
            "storage": "sqlite-per-tensor-chunks",
            "persistent_gguf_file": False,
        }
    except Exception:
        with store._connect() as conn:
            for name in staged_names:
                conn.execute(
                    "DELETE FROM tensors WHERE model_id=? AND tensor_name=?",
                    (model_id, name),
                )
        raise


class SQLiteVirtualGGUF:
    """Seekable read-only GGUF byte view assembled from SQLite metadata and tensors."""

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
        self.manifest = store.model_info(model_id)["manifest"].get("virtual_gguf")
        if not isinstance(self.manifest, dict):
            raise VirtualGGUFError("model manifest has no virtual GGUF metadata")
        self.metadata = store.get_asset_bytes(model_id, self.manifest["metadata_asset"])
        self.header, self.tensors, self.data_size = _build_header(self.manifest, self.metadata)
        self._ranges = sorted(self.tensors, key=lambda item: item["offset"])
        self._size = len(self.header) + self.data_size

    @property
    def size(self) -> int:
        return self._size

    def read(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0:
            raise ValueError("invalid virtual GGUF read range")
        if offset >= self.size or size == 0:
            return b""
        if size > self.max_read_bytes:
            raise ModelStoreError(
                f"requested range exceeds max_read_bytes ({size} > {self.max_read_bytes})"
            )
        if size == 0:
            return b""
        end = min(offset + size, self.size)
        output = bytearray()
        position = offset
        if position < len(self.header):
            take_end = min(end, len(self.header))
            output.extend(self.header[position:take_end])
            position = take_end
        while position < end:
            data_offset = position - len(self.header)
            selected = None
            for item in self._ranges:
                start = int(item["offset"])
                finish = start + int(item["byte_length"])
                if start <= data_offset < finish:
                    selected = item
                    break
                if start > data_offset:
                    break
            if selected is None:
                next_start = min(
                    (int(item["offset"]) for item in self._ranges
                     if int(item["offset"]) > data_offset),
                    default=self.data_size,
                )
                gap = min(end - position, len(self.header) + next_start - position)
                output.extend(bytes(gap))
                position += gap
                continue
            tensor_start = len(self.header) + int(selected["offset"])
            within = position - tensor_start
            take = min(end - position, int(selected["byte_length"]) - within)
            tensor_data = self.store.read_tensor_range(
                self.model_id, selected["tensor_name"], within, take,
                max_read_bytes=self.max_read_bytes,
                max_chunk_bytes=self.max_chunk_bytes,
            )
            output.extend(tensor_data)
            position += len(tensor_data)
        return bytes(output)

    def verify(self) -> dict:
        self.store.verify_tensor(self.model_id, "__asset__/gguf/metadata.bin")
        tensor_bytes = 0
        for item in self.manifest["tensors"]:
            self.store.verify_tensor(self.model_id, item["tensor_name"])
            tensor_bytes += int(item["byte_length"])
        header = self.read(0, min(8, self.size))
        if header[:4] != GGUF_MAGIC or int.from_bytes(header[4:8], "little") not in SUPPORTED_GGUF_VERSIONS:
            raise VirtualGGUFError("reconstructed GGUF header failed verification")
        return {
            "model_id": self.model_id,
            "virtual_file_bytes": self.size,
            "tensor_count": len(self.tensors),
            "tensor_bytes": tensor_bytes,
            "metadata_bytes": len(self.metadata),
            "source_sha256": self.manifest["source_sha256"],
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
        except (ValueError, KeyError, ModelStoreError) as exc:
            raise OSError(errno.EIO, "SQLite virtual GGUF read failed") from exc

    def release(self, path: str, fh: int) -> int:
        return 0

    def access(self, path: str, mode: int) -> int:
        if path == "/":
            if mode & os.W_OK:
                raise OSError(errno.EROFS, "SQLite virtual GGUF is read-only")
            return 0
        if path == "/model.gguf":
            if mode & (os.W_OK | os.X_OK):
                raise OSError(errno.EROFS, "SQLite virtual GGUF is read-only")
            return 0
        raise OSError(errno.ENOENT, "No such virtual GGUF path")


def mount_virtual_gguf(
    store: SQLiteModelStore,
    model_id: str,
    mountpoint: str | Path,
    *,
    foreground: bool = True,
    max_read_bytes: int = 4 * 1024 * 1024,
) -> None:
    """Mount the synthesized GGUF view as a read-only file using optional fusepy."""
    try:
        from fuse import FUSE, Operations
    except (ImportError, OSError) as exc:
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

    virtual_file = SQLiteVirtualGGUF(store, model_id, max_read_bytes=max_read_bytes)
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
        info = store.model_info(model_id)
        manifest = dict(info["manifest"])
        manifest["virtual_gguf"]["quantization"] = quantize.upper()
        store.register_model(
            model_id, upstream_name=info["upstream_name"],
            upstream_revision=info["upstream_revision"],
            license=info["license"], manifest=manifest,
        )
        return {
            "model_id": model_id,
            "quantization": quantize,
            "conversion_format": conversion["format"],
            "virtual_gguf": virtual,
            "temporary_export_removed": True,
            "persistent_gguf_file": False,
        }


def _require_vulkan_device(binary: str, help_text: str) -> list[str]:
    """Fail closed when GPU offload was requested but no Vulkan device is exposed."""
    if "--list-devices" not in help_text:
        raise VirtualGGUFError(
            "cannot verify Vulkan support: this llama-server build lacks --list-devices; "
            "rebuild llama.cpp with -DGGML_VULKAN=ON"
        )
    try:
        result = subprocess.run(
            [binary, "--list-devices"], capture_output=True, text=True,
            check=False, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VirtualGGUFError(f"cannot inspect llama.cpp GPU devices: {exc}") from exc
    output = (result.stdout or "") + "\\n" + (result.stderr or "")
    if result.returncode != 0:
        raise VirtualGGUFError(
            f"llama-server --list-devices failed (exit {result.returncode}): {output.strip()}"
        )
    devices = [line.strip() for line in output.splitlines() if "vulkan" in line.lower()]
    if not devices:
        raise VirtualGGUFError(
            "no Vulkan device is visible to this llama-server build; refusing silent CPU fallback. "
            "Check the Vulkan driver and rebuild llama.cpp with -DGGML_VULKAN=ON."
        )
    return devices


def serve_virtual_gguf(
    store: SQLiteModelStore,
    model_id: str,
    *,
    llama_server: str | Path,
    mountpoint: str | Path,
    host: str = "127.0.0.1",
    port: int = 11435,
    context_size: int = 2048,
    gpu_layers: str = "auto",
    threads: int = 2,
    batch_size: int = 128,
    ubatch_size: int = 32,
    cache_type: str = "q8_0",
    ollama_compat: bool = False,
    model_name: str = "sifo-olmo3",
) -> int:
    """Run llama-server against the SQLite-backed FUSE GGUF view; Ollama is untouched."""
    if not (1 <= port <= 65535):
        raise ValueError("port must be between 1 and 65535")
    if min(context_size, threads, batch_size, ubatch_size) < 1:
        raise ValueError("context, threads and batch sizes must be positive")
    if cache_type not in {"f16", "q8_0", "q4_0", "q5_0", "q4_1", "iq4_nl"}:
        raise ValueError("unsupported KV cache type")
    binary_text = str(llama_server)
    binary_path = Path(binary_text).expanduser()
    binary = str(binary_path.resolve()) if binary_path.parent != Path(".") else shutil.which(binary_text)
    if not binary or not Path(binary).is_file():
        raise VirtualGGUFError(f"llama-server executable not found: {llama_server}")

    virtual = SQLiteVirtualGGUF(store, model_id)
    verification = virtual.verify()
    self_digest = virtual.manifest["source_sha256"]
    target = Path(mountpoint).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    if not target.is_dir() or any(target.iterdir()):
        raise VirtualGGUFError("mountpoint must be an existing empty directory")
    unmount = shutil.which("fusermount3") or shutil.which("fusermount")
    if not unmount:
        raise VirtualGGUFError("fusermount3/fusermount is required to cleanly unmount the virtual GGUF")
    mount_command = [
        sys.executable, "-m", "sifo.cli", "model-mount-gguf",
        "--db", str(store.path.resolve()), "--model-id", model_id,
        "--mountpoint", str(target),
    ]
    mount_process = subprocess.Popen(mount_command)
    server_process = None
    try:
        deadline = time.monotonic() + 30
        model_path = target / "model.gguf"
        while time.monotonic() < deadline:
            if mount_process.poll() is not None:
                raise VirtualGGUFError("FUSE mount process exited before mounting the GGUF")
            if os.path.ismount(target) and model_path.is_file():
                break
            time.sleep(0.1)
        else:
            raise VirtualGGUFError("timed out waiting for the SQLite virtual GGUF mount")

        help_result = subprocess.run(
            [binary, "--help"], capture_output=True, text=True, check=False, timeout=15
        )
        help_text = help_result.stdout + help_result.stderr
        required = [
            "--model", "--host", "--port", "--ctx-size",
            "--n-gpu-layers", "--threads", "--batch-size", "--ubatch-size",
        ]
        missing = [flag for flag in required if flag not in help_text]
        if missing:
            raise VirtualGGUFError(
                "llama-server build is missing required options: " + ", ".join(missing)
            )
        if str(gpu_layers).strip().lower() not in {"0", "none", "false"}:
            devices = _require_vulkan_device(binary, help_text)
            print("Vulkan device(s): " + "; ".join(devices), flush=True)
        upstream_port = port + 1 if ollama_compat else port
        if ollama_compat and upstream_port > 65535:
            raise ValueError("Ollama compatibility mode requires port <= 65534")
        server_host = "127.0.0.1" if ollama_compat else host
        command = [
            binary, "--model", str(model_path),
            "--host", server_host, "--port", str(upstream_port),
            "--ctx-size", str(context_size),
            "--n-gpu-layers", str(gpu_layers),
            "--threads", str(threads),
            "--batch-size", str(batch_size),
            "--ubatch-size", str(ubatch_size),
        ]
        if "--alias" in help_text:
            command.extend(["--alias", model_name])
        if "--parallel" in help_text:
            command.extend(["--parallel", "1"])
        if "--cache-type-k" in help_text and "--cache-type-v" in help_text:
            command.extend(["--cache-type-k", cache_type, "--cache-type-v", cache_type])
        if "--fit" in help_text:
            command.extend(["--fit", "on"])
        if "--fit-target" in help_text:
            command.extend(["--fit-target", "512"])
        print(
            f"SIFO SQLite GGUF verified: {verification['tensor_count']} tensors, "
            f"{verification['virtual_file_bytes']} virtual bytes",
            flush=True,
        )
        if ollama_compat:
            print(f"Ollama-compatible SIFO endpoint: http://{host}:{port}", flush=True)
        else:
            print(f"OpenAI-compatible endpoint: http://{host}:{port}/v1", flush=True)
        server_process = subprocess.Popen(command)
        if ollama_compat:
            from urllib.request import urlopen
            upstream_url = f"http://127.0.0.1:{upstream_port}"
            ready_deadline = time.monotonic() + 180
            while time.monotonic() < ready_deadline:
                if server_process.poll() is not None:
                    raise VirtualGGUFError("llama-server exited during model startup")
                try:
                    with urlopen(upstream_url + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.5)
            else:
                raise VirtualGGUFError("timed out waiting for llama-server readiness")
            from sifo.runtime.ollama_compat import create_ollama_compat_server
            compat = create_ollama_compat_server(
                host, port, upstream_url=upstream_url, model_name=model_name,
                model_size=virtual.size,
                model_digest=self_digest,
                quantization=str(virtual.manifest.get("quantization", "Q4_K_M")),
            )
            try:
                print(
                    f"Use Ollama CLI with: OLLAMA_HOST=http://{host}:{port} "
                    f"ollama run {model_name}", flush=True,
                )
                compat.serve_forever()
            except KeyboardInterrupt:
                return 130
            finally:
                compat.server_close()
            return 0
        return server_process.wait()
    except KeyboardInterrupt:
        if server_process and server_process.poll() is None:
            server_process.terminate()
            server_process.wait(timeout=10)
        return 130
    finally:
        if server_process and server_process.poll() is None:
            server_process.terminate()
            try:
                server_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server_process.kill()
                server_process.wait()
        if os.path.ismount(target):
            subprocess.run([unmount, "-u", str(target)], check=False)
        if mount_process.poll() is None:
            try:
                mount_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                mount_process.terminate()
                try:
                    mount_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    mount_process.kill()
                    mount_process.wait()
