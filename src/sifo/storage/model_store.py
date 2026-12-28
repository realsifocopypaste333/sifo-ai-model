"""SQLite-backed chunk store for trained model tensors.

This module stores opaque tensor bytes; compute/dequantization belongs to a
separate runtime adapter. Chunks are independently checksummed and optionally
compressed so callers can stream them without materializing whole tensors.
"""
from __future__ import annotations

import json
import sqlite3
import zlib
from bisect import bisect_right
from collections import OrderedDict
from threading import RLock
from pathlib import Path, PurePosixPath
from typing import Iterable, Iterator, Any

from sifo.storage.sha256 import TensorSHA256, new_sha256, sha256_hex


SCHEMA_VERSION = 1


class ModelStoreError(RuntimeError):
    """Raised for model-store integrity or metadata errors."""


class SQLiteModelStore:
    def __init__(self, path: str | Path, *, chunk_bytes: int = 4 * 1024 * 1024):
        if chunk_bytes < 1:
            raise ValueError("chunk_bytes must be positive")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.chunk_bytes = chunk_bytes
        self._read_cache_lock = RLock()
        self._tensor_storage_cache: OrderedDict[tuple[str, str], tuple[int, int, int]] = OrderedDict()
        self._chunk_layout_cache: OrderedDict[
            tuple[str, str],
            tuple[tuple[tuple[int, int, int, int], ...], tuple[int, ...]],
        ] = OrderedDict()
        self._read_cache_limit = 4096
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _cache_read_metadata(
        self,
        key: tuple[str, str],
        *,
        storage: tuple[int, int, int] | None = None,
        layout: tuple[
            tuple[tuple[int, int, int, int], ...], tuple[int, ...]
        ] | None = None,
    ) -> None:
        """Cache immutable tensor/chunk layout metadata, never payload bytes."""
        with self._read_cache_lock:
            if storage is not None:
                self._tensor_storage_cache.pop(key, None)
                self._tensor_storage_cache[key] = storage
                while len(self._tensor_storage_cache) > self._read_cache_limit:
                    self._tensor_storage_cache.popitem(last=False)
            if layout is not None:
                self._chunk_layout_cache.pop(key, None)
                self._chunk_layout_cache[key] = layout
                while len(self._chunk_layout_cache) > self._read_cache_limit:
                    self._chunk_layout_cache.popitem(last=False)

    def _invalidate_read_metadata(
        self, *, model_id: str | None = None, tensor_name: str | None = None
    ) -> None:
        """Invalidate cached offsets after a model/tensor write or deletion."""
        with self._read_cache_lock:
            if model_id is None:
                self._tensor_storage_cache.clear()
                self._chunk_layout_cache.clear()
                return
            keys = [
                key for key in self._tensor_storage_cache
                if key[0] == model_id and (tensor_name is None or key[1] == tensor_name)
            ]
            for key in keys:
                self._tensor_storage_cache.pop(key, None)
                self._chunk_layout_cache.pop(key, None)

    def _read_layout(
        self, model_id: str, tensor_name: str
    ) -> tuple[
        tuple[int, int, int],
        tuple[tuple[tuple[int, int, int, int], ...], tuple[int, ...]],
    ]:
        key = (model_id, tensor_name)
        with self._read_cache_lock:
            storage = self._tensor_storage_cache.get(key)
            layout = self._chunk_layout_cache.get(key)
            if storage is not None:
                self._tensor_storage_cache.move_to_end(key)
            if layout is not None:
                self._chunk_layout_cache.move_to_end(key)

        if storage is not None and layout is not None:
            return storage, layout

        with self._connect() as conn:
            if storage is None:
                row = conn.execute(
                    "SELECT tensor_id, byte_length, chunk_count FROM tensors "
                    "WHERE model_id=? AND tensor_name=?",
                    key,
                ).fetchone()
                if row is None:
                    raise KeyError(f"tensor not found: {model_id}/{tensor_name}")
                storage = tuple(map(int, row))
            tensor_id, byte_length, chunk_count = storage

            if layout is None:
                rows = conn.execute(
                    "SELECT chunk_index, raw_size FROM tensor_chunks "
                    "WHERE tensor_id=? ORDER BY chunk_index",
                    (tensor_id,),
                ).fetchall()
                if len(rows) != chunk_count:
                    raise ModelStoreError(f"chunk inventory mismatch: {tensor_name}")
                entries: list[tuple[int, int, int, int]] = []
                ends: list[int] = []
                cursor = 0
                for expected, row in enumerate(rows):
                    index, raw_size = map(int, row)
                    if index != expected or raw_size < 0:
                        raise ModelStoreError(f"invalid chunk inventory: {tensor_name}[{index}]")
                    end = cursor + raw_size
                    entries.append((index, cursor, end, raw_size))
                    ends.append(end)
                    cursor = end
                if cursor != byte_length:
                    raise ModelStoreError(
                        f"tensor chunk sizes do not match metadata: {tensor_name}"
                    )
                layout = (tuple(entries), tuple(ends))

        self._cache_read_metadata(key, storage=storage, layout=layout)
        return storage, layout

    @staticmethod
    def _validate_schema(conn: sqlite3.Connection) -> bool:
        """Validate existing model-store metadata without changing the database.

        A database with no application objects is eligible for first-time
        initialization. Once application objects exist, an exact schema
        version marker is mandatory; this store never migrates unknown schemas.
        """
        try:
            app_objects = conn.execute(
                "SELECT type, name FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' "
                "AND type IN ('table', 'view', 'trigger')"
            ).fetchall()
            if not app_objects:
                return False

            tables = {name for kind, name in app_objects if kind == "table"}
            if "model_store_meta" not in tables:
                raise ModelStoreError(
                    "existing SQLite database has application objects "
                    "but no schema version metadata"
                )

            metadata_columns = {
                row[1] for row in conn.execute(
                    "PRAGMA table_info(model_store_meta)"
                )
            }
            if not {"key", "value"}.issubset(metadata_columns):
                raise ModelStoreError(
                    "existing SQLite model-store metadata table is incompatible"
                )

            versions = conn.execute(
                "SELECT value FROM model_store_meta WHERE key='schema_version'"
            ).fetchall()
            if len(versions) != 1:
                raise ModelStoreError(
                    "existing SQLite model-store database has missing or "
                    "ambiguous schema version metadata"
                )

            version = str(versions[0][0])
            if version != str(SCHEMA_VERSION):
                raise ModelStoreError(
                    f"unsupported SQLite model-store schema version {version!r}; "
                    f"supported version is {SCHEMA_VERSION}"
                )
            return True
        except sqlite3.DatabaseError as exc:
            raise ModelStoreError(
                f"cannot inspect SQLite model-store schema: {exc}"
            ) from exc

    def _preflight_existing_database(self) -> None:
        """Inspect a non-empty existing database through a read-only connection.

        This runs before a writable connection, WAL mode, or DDL so an
        incompatible database is rejected without modifying its contents.
        """
        if not self.path.exists() or self.path.stat().st_size == 0:
            return

        uri = f"{self.path.resolve().as_uri()}?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=30)
            try:
                self._validate_schema(conn)
            finally:
                conn.close()
        except sqlite3.DatabaseError as exc:
            raise ModelStoreError(
                f"cannot open existing SQLite model-store database read-only: {exc}"
            ) from exc

    def _initialize(self) -> None:
        self._preflight_existing_database()
        with self._connect() as conn:
            self._validate_schema(conn)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS model_store_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS models (
                    model_id TEXT PRIMARY KEY,
                    upstream_name TEXT NOT NULL,
                    upstream_revision TEXT NOT NULL,
                    license TEXT,
                    manifest_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS tensors (
                    tensor_id INTEGER PRIMARY KEY,
                    model_id TEXT NOT NULL REFERENCES models(model_id) ON DELETE CASCADE,
                    tensor_name TEXT NOT NULL,
                    dtype TEXT NOT NULL,
                    shape_json TEXT NOT NULL,
                    layer_index INTEGER,
                    byte_length INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    sha256 TEXT,
                    UNIQUE(model_id, tensor_name)
                );
                CREATE TABLE IF NOT EXISTS tensor_chunks (
                    tensor_id INTEGER NOT NULL REFERENCES tensors(tensor_id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL,
                    raw_size INTEGER NOT NULL,
                    codec TEXT NOT NULL,
                    checksum TEXT NOT NULL,
                    payload BLOB NOT NULL,
                    PRIMARY KEY(tensor_id, chunk_index)
                );
                CREATE INDEX IF NOT EXISTS idx_tensors_model_layer
                    ON tensors(model_id, layer_index, tensor_name);
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO model_store_meta(key, value) VALUES('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )

    def register_model(
        self,
        model_id: str,
        *,
        upstream_name: str,
        upstream_revision: str,
        manifest: dict[str, Any] | None = None,
        license: str | None = None,
    ) -> None:
        if not model_id.strip() or not upstream_name.strip() or not upstream_revision.strip():
            raise ValueError("model_id, upstream_name, and upstream_revision are required")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO models(model_id, upstream_name, upstream_revision, license, manifest_json)
                   VALUES(?, ?, ?, ?, ?)
                   ON CONFLICT(model_id) DO UPDATE SET
                     upstream_name=excluded.upstream_name,
                     upstream_revision=excluded.upstream_revision,
                     license=excluded.license,
                     manifest_json=excluded.manifest_json""",
                (model_id, upstream_name, upstream_revision, license,
                 json.dumps(manifest or {}, sort_keys=True)),
            )

    @staticmethod
    def _split_chunks(
        source: Iterable[bytes], chunk_bytes: int
    ) -> Iterator[bytes | memoryview]:
        """Yield exact-size read-only views wherever the source permits.

        Large source buffers are sliced directly. Only bytes spanning source
        boundaries need the pending buffer and an allocation.
        """
        if chunk_bytes < 1:
            raise ValueError("chunk_bytes must be positive")
        pending = bytearray()
        for part in source:
            if not isinstance(part, (bytes, bytearray, memoryview)):
                raise TypeError("tensor stream must yield bytes-like objects")
            view = memoryview(part)
            if not view.c_contiguous:
                view = memoryview(view.tobytes())
            elif view.ndim != 1 or view.format != "B":
                view = view.cast("B")

            offset = 0
            if pending:
                take = min(chunk_bytes - len(pending), len(view))
                if take:
                    pending.extend(view[:take])
                    offset = take
                if len(pending) == chunk_bytes:
                    yield bytes(pending)
                    pending.clear()

            while len(view) - offset >= chunk_bytes:
                yield view[offset:offset + chunk_bytes].toreadonly()
                offset += chunk_bytes

            if offset < len(view):
                pending.extend(view[offset:])

        if pending:
            yield bytes(pending)

    def put_tensor_stream(
        self,
        model_id: str,
        tensor_name: str,
        chunks: Iterable[bytes],
        *,
        dtype: str,
        shape: tuple[int, ...] | list[int],
        layer_index: int | None = None,
        compression: bool = True,
        compression_codec: str = "zlib",
    ) -> dict[str, Any]:
        if not tensor_name.strip() or not dtype.strip():
            raise ValueError("tensor_name and dtype are required")
        if any(int(dim) < 0 for dim in shape):
            raise ValueError("tensor dimensions cannot be negative")

        if compression_codec not in {"zlib", "zstd"}:
            raise ValueError("compression_codec must be 'zlib' or 'zstd'")
        zstd_compressor = None
        if compression and compression_codec == "zstd":
            try:
                import zstandard
            except ImportError as exc:
                raise ModelStoreError(
                    "Zstandard support requires the optional 'zstandard' package"
                ) from exc
            zstd_compressor = zstandard.ZstdCompressor(level=3)

        tensor_digest = TensorSHA256()
        total = 0
        count = 0
        with self._connect() as conn:
            model = conn.execute("SELECT 1 FROM models WHERE model_id=?", (model_id,)).fetchone()
            if model is None:
                raise ModelStoreError(f"unknown model_id: {model_id}")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM tensors WHERE model_id=? AND tensor_name=?",
                (model_id, tensor_name),
            )
            cursor = conn.execute(
                """INSERT INTO tensors(model_id, tensor_name, dtype, shape_json, layer_index)
                   VALUES(?, ?, ?, ?, ?)""",
                (model_id, tensor_name, dtype, json.dumps(list(shape)), layer_index),
            )
            tensor_id = int(cursor.lastrowid)
            for raw in self._split_chunks(chunks, self.chunk_bytes):
                checksum = tensor_digest.add_chunk(raw)
                total += len(raw)
                codec = compression_codec if compression else "none"
                if not compression:
                    payload = raw
                elif codec == "zlib":
                    payload = zlib.compress(raw, level=3)
                else:
                    payload = zstd_compressor.compress(raw)
                conn.execute(
                    """INSERT INTO tensor_chunks
                       (tensor_id, chunk_index, raw_size, codec, checksum, payload)
                       VALUES(?, ?, ?, ?, ?, ?)""",
                    (tensor_id, count, len(raw), codec, checksum, payload),
                )
                count += 1
            conn.execute(
                "UPDATE tensors SET byte_length=?, chunk_count=?, sha256=? WHERE tensor_id=?",
                (total, count, tensor_digest.hexdigest(), tensor_id),
            )
        self._invalidate_read_metadata(model_id=model_id, tensor_name=tensor_name)
        return {"tensor_id": tensor_id, "byte_length": total, "chunk_count": count,
                "sha256": tensor_digest.hexdigest()}

    def put_tensor(self, model_id: str, tensor_name: str, data: bytes, **metadata: Any) -> dict[str, Any]:
        return self.put_tensor_stream(model_id, tensor_name, (data,), **metadata)

    def iter_tensor_chunks(self, model_id: str, tensor_name: str) -> Iterator[bytes]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT tensor_id FROM tensors WHERE model_id=? AND tensor_name=?""",
                (model_id, tensor_name),
            ).fetchone()
            if row is None:
                raise KeyError(f"tensor not found: {model_id}/{tensor_name}")
            tensor_id = int(row[0])
            chunks = conn.execute(
                """SELECT chunk_index, raw_size, codec, checksum, payload
                   FROM tensor_chunks WHERE tensor_id=? ORDER BY chunk_index""",
                (tensor_id,),
            )
            expected_index = 0
            for index, raw_size, codec, checksum, payload in chunks:
                if index != expected_index:
                    raise ModelStoreError(f"missing chunk {expected_index} for {tensor_name}")
                if codec == "zlib":
                    raw = zlib.decompress(payload)
                elif codec == "zstd":
                    try:
                        import zstandard
                    except ImportError as exc:
                        raise ModelStoreError(
                            "Reading this tensor requires the optional 'zstandard' package"
                        ) from exc
                    raw = zstandard.ZstdDecompressor().decompress(
                        payload, max_output_size=raw_size
                    )
                elif codec == "none":
                    raw = bytes(payload)
                else:
                    raise ModelStoreError(f"unsupported chunk codec: {codec}")
                if len(raw) != raw_size or sha256_hex(raw) != checksum:
                    raise ModelStoreError(f"chunk integrity failure: {tensor_name}[{index}]")
                expected_index += 1
                yield raw

    def get_tensor_bytes(self, model_id: str, tensor_name: str) -> bytes:
        return b"".join(self.iter_tensor_chunks(model_id, tensor_name))

    def read_tensor_range(
        self,
        model_id: str,
        tensor_name: str,
        offset: int,
        length: int,
        *,
        max_read_bytes: int = 16 * 1024 * 1024,
        max_chunk_bytes: int = 64 * 1024 * 1024,
    ) -> bytes:
        """Read a bounded range using cached chunk offsets and one payload query.

        Chunk indexes and byte offsets are immutable during inference, so they
        are computed once per tensor and reused across projection tiles. Each
        range fetch then selects only intersecting chunk payloads by primary
        key. Payloads are still decompressed and SHA-256 verified on every read.
        """
        if offset < 0 or length < 0:
            raise ValueError("offset and length must be non-negative")
        if max_read_bytes < 1 or max_chunk_bytes < 1:
            raise ValueError("read and chunk limits must be positive")
        if length > max_read_bytes:
            raise ModelStoreError(
                f"requested range exceeds max_read_bytes ({length} > {max_read_bytes})"
            )

        storage, layout = self._read_layout(model_id, tensor_name)
        tensor_id, byte_length, _ = storage
        entries, ends = layout
        request_end = offset + length
        if offset > byte_length or request_end > byte_length:
            raise ValueError(
                f"requested range [{offset}, {request_end}) exceeds tensor size {byte_length}"
            )
        if length == 0:
            return b""

        first = bisect_right(ends, offset)
        selected = []
        for entry in entries[first:]:
            index, chunk_start, chunk_end, raw_size = entry
            if chunk_start >= request_end:
                break
            if chunk_end > offset:
                if raw_size > max_chunk_bytes:
                    raise ModelStoreError(
                        f"chunk exceeds decompression limit: {tensor_name}[{index}]"
                    )
                selected.append(entry)
        if not selected:
            raise ModelStoreError(f"chunk inventory mismatch or empty range for {tensor_name}")

        placeholders = ",".join("?" for _ in selected)
        indices = [entry[0] for entry in selected]
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT chunk_index, raw_size, codec, checksum, payload "
                f"FROM tensor_chunks WHERE tensor_id=? AND chunk_index IN ({placeholders}) "
                "ORDER BY chunk_index",
                (tensor_id, *indices),
            ).fetchall()

        if len(rows) != len(selected):
            raise ModelStoreError(f"missing selected chunk payload: {tensor_name}")
        output = bytearray(length)
        written = 0
        for row, entry in zip(rows, selected):
            index, raw_size, codec, checksum, payload = row
            expected_index, chunk_start, chunk_end, expected_size = entry
            index = int(index)
            raw_size = int(raw_size)
            if index != expected_index or raw_size != expected_size:
                raise ModelStoreError(f"chunk layout changed during read: {tensor_name}[{index}]")

            if codec == "none":
                raw = bytes(payload)
            elif codec == "zlib":
                decoder = zlib.decompressobj()
                raw = decoder.decompress(payload, raw_size + 1)
                if decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
                    raise ModelStoreError(f"invalid compressed chunk: {tensor_name}[{index}]")
            elif codec == "zstd":
                try:
                    import zstandard
                except ImportError as exc:
                    raise ModelStoreError(
                        "Reading this tensor requires the optional 'zstandard' package"
                    ) from exc
                raw = zstandard.ZstdDecompressor().decompress(
                    payload, max_output_size=raw_size
                )
            else:
                raise ModelStoreError(f"unsupported chunk codec: {codec}")

            if len(raw) != raw_size or sha256_hex(raw) != checksum:
                raise ModelStoreError(f"chunk integrity failure: {tensor_name}[{index}]")

            left = max(offset, chunk_start)
            right = min(request_end, chunk_end)
            piece = raw[left - chunk_start:right - chunk_start]
            target_start = left - offset
            target_end = right - offset
            if len(piece) != target_end - target_start:
                raise ModelStoreError(f"invalid range slice: {tensor_name}[{index}]")
            output[target_start:target_end] = piece
            written += len(piece)

        if written != length:
            raise ModelStoreError(f"range read returned an incomplete result: {tensor_name}")
        return bytes(output)

    def read_tensor_rows(
        self,
        model_id: str,
        tensor_name: str,
        row_indices: Iterable[int],
        row_bytes: int,
        *,
        max_read_bytes: int = 64 * 1024 * 1024,
        max_chunk_bytes: int = 64 * 1024 * 1024,
        max_chunks_per_query: int = 512,
    ) -> bytes:
        """Fetch arbitrary rows while decoding each intersecting SQLite chunk once.

        Row order and duplicate row IDs are preserved. Selected chunk payloads
        are fetched in bounded batches, integrity-checked once per chunk, and
        sliced into the compact output buffer. This is intended for embedding
        lookups during batched prompt prefill.
        """
        indices = [int(index) for index in row_indices]
        if row_bytes < 1 or max_read_bytes < 1 or max_chunk_bytes < 1:
            raise ValueError("row and read/chunk limits must be positive")
        if max_chunks_per_query < 1 or max_chunks_per_query > 900:
            raise ValueError("max_chunks_per_query must be between 1 and 900")
        output_bytes = len(indices) * row_bytes
        if output_bytes > max_read_bytes:
            raise ModelStoreError(
                f"requested rows exceed max_read_bytes ({output_bytes} > {max_read_bytes})"
            )
        if not indices:
            return b""

        storage, layout = self._read_layout(model_id, tensor_name)
        tensor_id, byte_length, _ = storage
        if byte_length % row_bytes:
            raise ModelStoreError(f"tensor byte length is not divisible by row size: {tensor_name}")
        row_count = byte_length // row_bytes
        invalid = [index for index in indices if index < 0 or index >= row_count]
        if invalid:
            raise ValueError(
                f"row index {invalid[0]} is outside tensor {tensor_name} with {row_count} rows"
            )

        entries, ends = layout
        # Map a chunk to every output row that intersects it. Duplicated input
        # token IDs intentionally create separate output-row destinations.
        rows_by_chunk: dict[
            int, list[tuple[int, int, int]]
        ] = {}
        for output_index, row_index in enumerate(indices):
            start = row_index * row_bytes
            stop = start + row_bytes
            first = bisect_right(ends, start)
            for entry in entries[first:]:
                chunk_index, chunk_start, chunk_end, _ = entry
                if chunk_start >= stop:
                    break
                if chunk_end > start:
                    rows_by_chunk.setdefault(chunk_index, []).append(
                        (output_index, start, stop)
                    )

        selected = [entry for entry in entries if entry[0] in rows_by_chunk]
        if not selected:
            raise ModelStoreError(f"no chunks selected for tensor rows: {tensor_name}")

        batches: list[list[tuple[int, int, int, int]]] = []
        current: list[tuple[int, int, int, int]] = []
        current_bytes = 0
        for entry in selected:
            chunk_index, _, _, raw_size = entry
            if raw_size > max_chunk_bytes:
                raise ModelStoreError(
                    f"chunk exceeds decompression limit: {tensor_name}[{chunk_index}]"
                )
            if raw_size > max_read_bytes:
                raise ModelStoreError(
                    f"chunk exceeds row-read memory budget: {tensor_name}[{chunk_index}]"
                )
            if current and (
                current_bytes + raw_size > max_read_bytes
                or len(current) >= max_chunks_per_query
            ):
                batches.append(current)
                current = []
                current_bytes = 0
            current.append(entry)
            current_bytes += raw_size
        if current:
            batches.append(current)

        output = bytearray(output_bytes)
        written = [0] * len(indices)
        for batch in batches:
            chunk_ids = [entry[0] for entry in batch]
            placeholders = ",".join("?" for _ in chunk_ids)
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT chunk_index, raw_size, codec, checksum, payload "
                    f"FROM tensor_chunks WHERE tensor_id=? AND chunk_index IN ({placeholders}) "
                    "ORDER BY chunk_index",
                    (tensor_id, *chunk_ids),
                ).fetchall()
            if len(rows) != len(batch):
                raise ModelStoreError(f"missing selected chunk payload: {tensor_name}")

            for row, entry in zip(rows, batch):
                index, raw_size, codec, checksum, payload = row
                expected_index, chunk_start, chunk_end, expected_size = entry
                index = int(index)
                raw_size = int(raw_size)
                if index != expected_index or raw_size != expected_size:
                    raise ModelStoreError(
                        f"chunk layout changed during row read: {tensor_name}[{index}]"
                    )

                if codec == "none":
                    raw = bytes(payload)
                elif codec == "zlib":
                    decoder = zlib.decompressobj()
                    raw = decoder.decompress(payload, raw_size + 1)
                    if decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
                        raise ModelStoreError(
                            f"invalid compressed chunk: {tensor_name}[{index}]"
                        )
                elif codec == "zstd":
                    try:
                        import zstandard
                    except ImportError as exc:
                        raise ModelStoreError(
                            "Reading this tensor requires the optional 'zstandard' package"
                        ) from exc
                    raw = zstandard.ZstdDecompressor().decompress(
                        payload, max_output_size=raw_size
                    )
                else:
                    raise ModelStoreError(f"unsupported chunk codec: {codec}")

                if len(raw) != raw_size or sha256_hex(raw) != checksum:
                    raise ModelStoreError(f"chunk integrity failure: {tensor_name}[{index}]")

                for output_index, row_start, row_stop in rows_by_chunk[index]:
                    left = max(row_start, chunk_start)
                    right = min(row_stop, chunk_end)
                    if right <= left:
                        continue
                    piece = raw[left - chunk_start:right - chunk_start]
                    target_start = output_index * row_bytes + left - row_start
                    target_stop = target_start + len(piece)
                    output[target_start:target_stop] = piece
                    written[output_index] += len(piece)

        incomplete = [index for index, amount in enumerate(written) if amount != row_bytes]
        if incomplete:
            raise ModelStoreError(
                f"row read returned an incomplete result for {tensor_name}: output row {incomplete[0]}"
            )
        return bytes(output)

    def read_tensor_rows(
        self,
        model_id: str,
        tensor_name: str,
        row_indices: Iterable[int],
        row_bytes: int,
        *,
        max_read_bytes: int = 64 * 1024 * 1024,
        max_chunk_bytes: int = 64 * 1024 * 1024,
        max_chunks_per_query: int = 512,
    ) -> bytes:
        """Fetch arbitrary rows, decoding each intersecting SQLite chunk once.

        Row order and duplicate row IDs are preserved. Selected chunk payloads
        are fetched in bounded batches, integrity-checked once per chunk, and
        sliced into the compact output buffer. This is used by batched prompt
        prefill to gather only the requested embedding rows.
        """
        indices = [int(index) for index in row_indices]
        if row_bytes < 1 or max_read_bytes < 1 or max_chunk_bytes < 1:
            raise ValueError("row and read/chunk limits must be positive")
        if max_chunks_per_query < 1 or max_chunks_per_query > 900:
            raise ValueError("max_chunks_per_query must be between 1 and 900")
        output_bytes = len(indices) * row_bytes
        if output_bytes > max_read_bytes:
            raise ModelStoreError(
                f"requested rows exceed max_read_bytes ({output_bytes} > {max_read_bytes})"
            )
        if not indices:
            return b""

        storage, layout = self._read_layout(model_id, tensor_name)
        tensor_id, byte_length, _ = storage
        if byte_length % row_bytes:
            raise ModelStoreError(f"tensor byte length is not divisible by row size: {tensor_name}")
        row_count = byte_length // row_bytes
        invalid = [index for index in indices if index < 0 or index >= row_count]
        if invalid:
            raise ValueError(
                f"row index {invalid[0]} is outside tensor {tensor_name} with {row_count} rows"
            )

        entries, ends = layout
        rows_by_chunk: dict[int, list[tuple[int, int, int]]] = {}
        for output_index, row_index in enumerate(indices):
            start = row_index * row_bytes
            stop = start + row_bytes
            first = bisect_right(ends, start)
            for entry in entries[first:]:
                chunk_index, chunk_start, chunk_end, _ = entry
                if chunk_start >= stop:
                    break
                if chunk_end > start:
                    rows_by_chunk.setdefault(chunk_index, []).append(
                        (output_index, start, stop)
                    )

        selected = [entry for entry in entries if entry[0] in rows_by_chunk]
        if not selected:
            raise ModelStoreError(f"no chunks selected for tensor rows: {tensor_name}")

        batches: list[list[tuple[int, int, int, int]]] = []
        current: list[tuple[int, int, int, int]] = []
        current_bytes = 0
        for entry in selected:
            chunk_index, _, _, raw_size = entry
            if raw_size > max_chunk_bytes:
                raise ModelStoreError(
                    f"chunk exceeds decompression limit: {tensor_name}[{chunk_index}]"
                )
            if raw_size > max_read_bytes:
                raise ModelStoreError(
                    f"chunk exceeds row-read memory budget: {tensor_name}[{chunk_index}]"
                )
            if current and (
                current_bytes + raw_size > max_read_bytes
                or len(current) >= max_chunks_per_query
            ):
                batches.append(current)
                current = []
                current_bytes = 0
            current.append(entry)
            current_bytes += raw_size
        if current:
            batches.append(current)

        output = bytearray(output_bytes)
        written = [0] * len(indices)
        for batch in batches:
            chunk_ids = [entry[0] for entry in batch]
            placeholders = ",".join("?" for _ in chunk_ids)
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT chunk_index, raw_size, codec, checksum, payload "
                    f"FROM tensor_chunks WHERE tensor_id=? AND chunk_index IN ({placeholders}) "
                    "ORDER BY chunk_index",
                    (tensor_id, *chunk_ids),
                ).fetchall()
            if len(rows) != len(batch):
                raise ModelStoreError(f"missing selected chunk payload: {tensor_name}")

            for row, entry in zip(rows, batch):
                index, raw_size, codec, checksum, payload = row
                expected_index, chunk_start, chunk_end, expected_size = entry
                index = int(index)
                raw_size = int(raw_size)
                if index != expected_index or raw_size != expected_size:
                    raise ModelStoreError(
                        f"chunk layout changed during row read: {tensor_name}[{index}]"
                    )

                if codec == "none":
                    raw = bytes(payload)
                elif codec == "zlib":
                    decoder = zlib.decompressobj()
                    raw = decoder.decompress(payload, raw_size + 1)
                    if decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
                        raise ModelStoreError(
                            f"invalid compressed chunk: {tensor_name}[{index}]"
                        )
                elif codec == "zstd":
                    try:
                        import zstandard
                    except ImportError as exc:
                        raise ModelStoreError(
                            "Reading this tensor requires the optional 'zstandard' package"
                        ) from exc
                    raw = zstandard.ZstdDecompressor().decompress(
                        payload, max_output_size=raw_size
                    )
                else:
                    raise ModelStoreError(f"unsupported chunk codec: {codec}")

                if len(raw) != raw_size or sha256_hex(raw) != checksum:
                    raise ModelStoreError(f"chunk integrity failure: {tensor_name}[{index}]")

                for output_index, row_start, row_stop in rows_by_chunk[index]:
                    left = max(row_start, chunk_start)
                    right = min(row_stop, chunk_end)
                    if right <= left:
                        continue
                    piece = raw[left - chunk_start:right - chunk_start]
                    target_start = output_index * row_bytes + left - row_start
                    target_stop = target_start + len(piece)
                    output[target_start:target_stop] = piece
                    written[output_index] += len(piece)

        incomplete = [index for index, amount in enumerate(written) if amount != row_bytes]
        if incomplete:
            raise ModelStoreError(
                f"row read returned an incomplete result for {tensor_name}: output row {incomplete[0]}"
            )
        return bytes(output)

    def tensor_info(self, model_id: str, tensor_name: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                """SELECT dtype, shape_json, layer_index, byte_length, chunk_count, sha256
                   FROM tensors WHERE model_id=? AND tensor_name=?""",
                (model_id, tensor_name),
            ).fetchone()
        if row is None:
            raise KeyError(f"tensor not found: {model_id}/{tensor_name}")
        return {"dtype": row[0], "shape": json.loads(row[1]), "layer_index": row[2],
                "byte_length": row[3], "chunk_count": row[4], "sha256": row[5]}

    def list_tensors(self, model_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT tensor_name, dtype, shape_json, layer_index, byte_length,
                          chunk_count, sha256
                   FROM tensors WHERE model_id=?
                   ORDER BY COALESCE(layer_index, -1), tensor_name""",
                (model_id,),
            ).fetchall()
        return [{"tensor_name": r[0], "dtype": r[1], "shape": json.loads(r[2]),
                 "layer_index": r[3], "byte_length": r[4], "chunk_count": r[5],
                 "sha256": r[6]} for r in rows]

    def verify_tensor(self, model_id: str, tensor_name: str) -> bool:
        info = self.tensor_info(model_id, tensor_name)
        digest = new_sha256()
        total = 0
        for chunk in self.iter_tensor_chunks(model_id, tensor_name):
            digest.update(chunk)
            total += len(chunk)
        if total != info["byte_length"] or digest.hexdigest() != info["sha256"]:
            raise ModelStoreError(f"tensor integrity failure: {tensor_name}")
        return True

    def verify_database_integrity(self) -> dict[str, Any]:
        """Run SQLite page and foreign-key checks without loading model blobs into RAM."""
        with self._connect() as conn:
            integrity_rows = [str(row[0]) for row in conn.execute("PRAGMA integrity_check")]
            foreign_key_violations = [
                tuple(row) for row in conn.execute("PRAGMA foreign_key_check")
            ]
        if integrity_rows != ["ok"]:
            raise ModelStoreError(
                "SQLite database integrity_check failed: " + "; ".join(integrity_rows[:10])
            )
        if foreign_key_violations:
            raise ModelStoreError(
                "SQLite database foreign_key_check failed: "
                + repr(foreign_key_violations[:10])
            )
        return {
            "ok": True,
            "integrity_check": integrity_rows,
            "foreign_key_violations": 0,
        }

    def model_info(self, model_id: str) -> dict[str, Any]:
        """Return immutable model provenance and its parsed manifest."""
        with self._connect() as conn:
            row = conn.execute(
                """SELECT upstream_name, upstream_revision, license, manifest_json, created_at
                   FROM models WHERE model_id=?""",
                (model_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"model not found: {model_id}")
        return {
            "model_id": model_id,
            "upstream_name": row[0],
            "upstream_revision": row[1],
            "license": row[2],
            "manifest": json.loads(row[3]),
            "created_at": row[4],
        }

    def delete_model(self, model_id: str) -> bool:
        """Delete a model and its tensor chunks; returns whether it existed."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM models WHERE model_id=?", (model_id,))
            deleted = cursor.rowcount > 0
        if deleted:
            self._invalidate_read_metadata(model_id=model_id)
        return deleted

    def promote_model(
        self, staging_model_id: str, model_id: str, *, replace: bool = False
    ) -> None:
        """Atomically replace a canonical model with a fully imported staging model.

        Tensor BLOBs are reassigned inside SQLite; no model payload is copied
        through Python memory. The previous canonical model remains intact until
        the promotion transaction commits.
        """
        if not staging_model_id or not model_id or staging_model_id == model_id:
            raise ValueError("distinct staging_model_id and model_id are required")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            staged = conn.execute(
                """SELECT upstream_name, upstream_revision, license, manifest_json
                   FROM models WHERE model_id=?""",
                (staging_model_id,),
            ).fetchone()
            if staged is None:
                raise ModelStoreError(f"staging model not found: {staging_model_id}")
            existing = conn.execute(
                "SELECT 1 FROM models WHERE model_id=?", (model_id,)
            ).fetchone()
            if existing is not None and not replace:
                raise ModelStoreError(
                    f"canonical model already exists: {model_id}; pass replace=True to replace it"
                )
            if existing is not None:
                conn.execute("DELETE FROM models WHERE model_id=?", (model_id,))
            conn.execute(
                """INSERT INTO models(model_id, upstream_name, upstream_revision, license, manifest_json)
                   VALUES(?, ?, ?, ?, ?)""",
                (model_id, staged[0], staged[1], staged[2], staged[3]),
            )
            conn.execute(
                "UPDATE tensors SET model_id=? WHERE model_id=?",
                (model_id, staging_model_id),
            )
            conn.execute("DELETE FROM models WHERE model_id=?", (staging_model_id,))
        self._invalidate_read_metadata(model_id=model_id)
        self._invalidate_read_metadata(model_id=staging_model_id)

    def get_asset_bytes(self, model_id: str, filename: str) -> bytes:
        """Read an imported model asset using its safe POSIX-relative path."""
        if not isinstance(filename, str) or not filename or "\\" in filename:
            raise ValueError("asset filename must be a non-empty POSIX-relative path")
        relative = PurePosixPath(filename)
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            raise ValueError("asset path must not be absolute or traverse directories")
        return self.get_tensor_bytes(model_id, f"__asset__/{relative.as_posix()}")

    def list_layer_tensors(self, model_id: str, layer_index: int) -> list[dict[str, Any]]:
        """List tensor metadata for one transformer layer without loading payloads."""
        if layer_index < 0:
            raise ValueError("layer_index cannot be negative")
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT tensor_name, dtype, shape_json, byte_length, chunk_count, sha256
                   FROM tensors WHERE model_id=? AND layer_index=?
                   ORDER BY tensor_name""",
                (model_id, layer_index),
            ).fetchall()
        return [
            {"tensor_name": row[0], "dtype": row[1], "shape": json.loads(row[2]),
             "byte_length": row[3], "chunk_count": row[4], "sha256": row[5]}
            for row in rows
        ]

