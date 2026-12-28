"""Disposable, checksum-verified file-backed cache for SQLite BF16 projections.

SQLite remains the authoritative model store. This cache contains only rebuildable
BF16 byte ranges copied from checksum-verified SQLite tensor chunks. Memory maps
let the OS page cache manage residency instead of requiring the full model in RAM.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping


_MIB = 1024 * 1024
_CACHE_VERSION = 1


class SQLiteProjectionFileCache:
    """A bounded-by-disk, lazy, memory-mapped cache of BF16 matrix row tiles."""

    def __init__(
        self,
        root: str | Path,
        *,
        model_id: str,
        tensors: Mapping[str, Mapping[str, Any]],
        reserve_bytes: int = 512 * _MIB,
    ) -> None:
        if reserve_bytes < 0:
            raise ValueError("reserve_bytes cannot be negative")
        self.root = Path(root).expanduser()
        self.model_id = str(model_id)
        self.tensors: dict[str, dict[str, Any]] = {}
        self._maps: dict[str, Any] = {}
        self._verified: set[tuple[str, int, int]] = set()
        self._disabled = False
        self.reason = ""
        self.hits = 0
        self.misses = 0
        self.writes = 0
        self.corruptions = 0
        self.errors = 0
        self.bytes_written = 0

        total_bytes = 0
        existing_bytes = 0
        for name, raw_info in tensors.items():
            shape = tuple(int(value) for value in raw_info.get("shape", ()))
            dtype = str(raw_info.get("dtype", "")).upper()
            byte_length = int(raw_info.get("byte_length", 0))
            if len(shape) != 2 or dtype != "BF16" or byte_length != shape[0] * shape[1] * 2:
                raise ValueError(f"invalid BF16 projection cache metadata for {name}")
            source_sha256 = str(raw_info.get("sha256", ""))
            if len(source_sha256) != 64:
                raise ValueError(f"missing source tensor SHA-256 for {name}")
            info = {
                "shape": shape,
                "byte_length": byte_length,
                "sha256": source_sha256,
            }
            self.tensors[name] = info
            total_bytes += byte_length
            data_path = self._data_path(name)
            try:
                if data_path.is_file() and not data_path.is_symlink() and data_path.stat().st_size == byte_length:
                    existing_bytes += byte_length
            except OSError:
                pass

        self.required_bytes = total_bytes
        self.existing_bytes = existing_bytes
        self._missing_bytes = max(0, total_bytes - existing_bytes)
        try:
            probe = self.root
            while not probe.exists():
                parent = probe.parent
                if parent == probe:
                    raise OSError("no existing parent directory for projection cache")
                probe = parent
            free_bytes = shutil.disk_usage(probe).free
        except OSError as exc:
            free_bytes = 0
            self.reason = f"cannot inspect projection-cache filesystem: {exc}"

        self.available_bytes = int(free_bytes)
        if not self.reason and free_bytes < self._missing_bytes + reserve_bytes:
            self.reason = (
                "insufficient free disk space for the missing BF16 projection cache "
                f"(need {self._missing_bytes + reserve_bytes} bytes including reserve; "
                f"have {free_bytes} bytes)"
            )
        if self.reason:
            self._disabled = True
        else:
            try:
                self.root.mkdir(parents=True, exist_ok=True)
                if not self.root.is_dir():
                    raise OSError("projection-cache path is not a directory")
            except OSError as exc:
                self._disabled = True
                self.reason = f"cannot create projection-cache directory: {exc}"

    def _tensor_key(self, tensor_name: str) -> str:
        return hashlib.sha256(tensor_name.encode("utf-8")).hexdigest()

    def _data_path(self, tensor_name: str) -> Path:
        return self.root / (self._tensor_key(tensor_name) + ".bf16")

    def _marker_path(self, tensor_name: str, start: int, stop: int) -> Path:
        key = self._tensor_key(tensor_name)
        return self.root / "tiles" / key / f"{start}-{stop}.json"

    def _mapping(self, tensor_name: str):
        import numpy as np

        info = self.tensors[tensor_name]
        mapped = self._maps.get(tensor_name)
        if mapped is not None:
            return mapped
        path = self._data_path(tensor_name)
        expected = info["byte_length"]
        if path.is_symlink():
            path.unlink()
        if path.exists() and (not path.is_file() or path.stat().st_size != expected):
            path.unlink()
        if not path.exists():
            with path.open("w+b") as stream:
                # Reserve real blocks before creating a writable mapping. A
                # sparse truncate can SIGBUS later if the filesystem fills
                # while NumPy writes through the mmap.
                if hasattr(os, "posix_fallocate"):
                    os.posix_fallocate(stream.fileno(), 0, expected)
                else:
                    stream.seek(expected - 1)
                    stream.write(b"\\x00")
                    stream.flush()
        mapped = np.memmap(
            path, dtype="<u2", mode="r+", shape=info["shape"], order="C"
        )
        self._maps[tensor_name] = mapped
        return mapped

    @staticmethod
    def _tile_digest(tile: Any) -> str:
        import numpy as np

        contiguous = np.ascontiguousarray(tile, dtype="<u2")
        return hashlib.sha256(memoryview(contiguous).cast("B")).hexdigest()

    def read(self, tensor_name: str, start: int, stop: int):
        """Return a cached BF16 view, or None when the tile is absent/corrupt."""
        if self._disabled or tensor_name not in self.tensors:
            return None
        info = self.tensors[tensor_name]
        if not 0 <= start < stop <= info["shape"][0]:
            return None
        key = (tensor_name, start, stop)
        marker = self._marker_path(tensor_name, start, stop)
        if not marker.is_file() or marker.is_symlink():
            self.misses += 1
            return None
        try:
            payload = json.loads(marker.read_text(encoding="utf-8"))
            if (
                payload.get("version") != _CACHE_VERSION
                or payload.get("model_id") != self.model_id
                or payload.get("tensor_name") != tensor_name
                or payload.get("source_sha256") != info["sha256"]
                or payload.get("start") != start
                or payload.get("stop") != stop
            ):
                marker.unlink(missing_ok=True)
                self.misses += 1
                return None
            mapped = self._mapping(tensor_name)
            tile = mapped[start:stop]
            if key not in self._verified:
                actual = self._tile_digest(tile)
                if actual != payload.get("tile_sha256"):
                    marker.unlink(missing_ok=True)
                    self.corruptions += 1
                    self.misses += 1
                    return None
                self._verified.add(key)
            self.hits += 1
            return tile
        except (OSError, ValueError, TypeError, KeyError, AttributeError, json.JSONDecodeError):
            self.errors += 1
            self.misses += 1
            try:
                marker.unlink(missing_ok=True)
            except OSError:
                pass
            return None

    def write(self, tensor_name: str, start: int, stop: int, tile: Any) -> bool:
        """Persist one verified source tile and atomically publish its checksum."""
        if self._disabled or tensor_name not in self.tensors:
            return False
        import numpy as np

        info = self.tensors[tensor_name]
        values = np.ascontiguousarray(tile, dtype="<u2")
        if (
            values.ndim != 2
            or values.shape != (stop - start, info["shape"][1])
            or not 0 <= start < stop <= info["shape"][0]
        ):
            self.errors += 1
            return False
        marker = self._marker_path(tensor_name, start, stop)
        temporary_name = None
        try:
            mapped = self._mapping(tensor_name)
            mapped[start:stop] = values
            mapped.flush()
            marker.parent.mkdir(parents=True, exist_ok=True)
            digest = self._tile_digest(values)
            document = {
                "version": _CACHE_VERSION,
                "model_id": self.model_id,
                "tensor_name": tensor_name,
                "source_sha256": info["sha256"],
                "start": start,
                "stop": stop,
                "tile_sha256": digest,
            }
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=marker.parent,
                prefix=".tile-",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temporary_name = stream.name
                json.dump(document, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, marker)
            temporary_name = None
            self._verified.add((tensor_name, start, stop))
            self.writes += 1
            self.bytes_written += int(values.nbytes)
            return True
        except (OSError, ValueError, MemoryError) as exc:
            self.errors += 1
            self._disabled = True
            self.reason = f"projection file cache disabled after filesystem error: {exc}"
            return False
        finally:
            if temporary_name:
                try:
                    os.unlink(temporary_name)
                except OSError:
                    pass

    def cache_stats(self) -> dict[str, Any]:
        cached_bytes = 0
        try:
            for name in self.tensors:
                path = self._data_path(name)
                if path.is_file() and not path.is_symlink():
                    cached_bytes += path.stat().st_size
        except OSError:
            pass
        return {
            "enabled": not self._disabled,
            "reason": self.reason,
            "required_bytes": self.required_bytes,
            "existing_bytes": self.existing_bytes,
            "available_bytes_at_start": self.available_bytes,
            "cached_file_bytes": cached_bytes,
            "hits": self.hits,
            "misses": self.misses,
            "writes": self.writes,
            "bytes_written": self.bytes_written,
            "corruptions": self.corruptions,
            "errors": self.errors,
        }

    def close(self) -> None:
        for mapped in self._maps.values():
            try:
                mapped.flush()
                mapped._mmap.close()
            except (OSError, ValueError, AttributeError):
                pass
        self._maps.clear()
        self._verified.clear()
