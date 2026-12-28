import sqlite3

import pytest

from sifo.storage.model_store import ModelStoreError, SQLiteModelStore


def _snapshot_database_files(path):
    """Capture database and SQLite sidecar bytes to detect accidental writes."""
    return {
        item.name: item.read_bytes()
        for item in path.parent.glob(path.name + "*")
        if item.is_file()
    }


def test_new_database_initializes_supported_schema_version(tmp_path):
    db_path = tmp_path / "new-model-store.sqlite3"

    SQLiteModelStore(db_path)

    with sqlite3.connect(db_path) as conn:
        version = conn.execute(
            "SELECT value FROM model_store_meta WHERE key='schema_version'"
        ).fetchone()
        assert version == ("1",)
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert {"model_store_meta", "models", "tensors", "tensor_chunks"} <= tables


def test_supported_schema_version_is_accepted(tmp_path):
    db_path = tmp_path / "schema-v1.sqlite3"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE model_store_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO model_store_meta(key, value) VALUES('schema_version', '1')"
        )
        conn.commit()
    finally:
        conn.close()

    SQLiteModelStore(db_path)

    with sqlite3.connect(db_path) as conn:
        assert conn.execute(
            "SELECT value FROM model_store_meta WHERE key='schema_version'"
        ).fetchone() == ("1",)
        assert conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tensor_chunks'"
        ).fetchone() == (1,)


def test_unknown_schema_version_is_rejected_without_modifying_database(tmp_path):
    db_path = tmp_path / "unknown-schema.sqlite3"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE model_store_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO model_store_meta(key, value) VALUES('schema_version', '999')"
        )
        conn.execute("CREATE TABLE preserved_payload(data BLOB)")
        conn.execute(
            "INSERT INTO preserved_payload(data) VALUES(?)", (b"must remain intact",)
        )
        conn.commit()
    finally:
        conn.close()

    before = _snapshot_database_files(db_path)
    with pytest.raises(ModelStoreError, match="unsupported SQLite model-store schema version"):
        SQLiteModelStore(db_path)
    assert _snapshot_database_files(db_path) == before


def test_unversioned_application_database_is_rejected_without_modifying_database(tmp_path):
    db_path = tmp_path / "unversioned.sqlite3"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("CREATE TABLE application_data(data BLOB)")
        conn.execute(
            "INSERT INTO application_data(data) VALUES(?)", (b"must remain intact",)
        )
        conn.commit()
    finally:
        conn.close()

    before = _snapshot_database_files(db_path)
    with pytest.raises(ModelStoreError, match="no schema version metadata"):
        SQLiteModelStore(db_path)
    assert _snapshot_database_files(db_path) == before




def test_chunked_round_trip_and_integrity(tmp_path):
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=7)
    store.register_model(
        "olmo1b",
        upstream_name="allenai/OLMo-1B",
        upstream_revision="pinned-test-revision",
        manifest={"tokenizer": "upstream tokenizer"},
    )
    source = b"0123456789abcdefghijklmnopqrstuvwxyz"
    result = store.put_tensor(
        "olmo1b", "transformer.blocks.0.attn.q_proj.weight", source,
        dtype="F16", shape=(6, 3), layer_index=0,
    )
    assert result["chunk_count"] == 6
    assert store.get_tensor_bytes("olmo1b", "transformer.blocks.0.attn.q_proj.weight") == source
    assert store.verify_tensor("olmo1b", "transformer.blocks.0.attn.q_proj.weight")
    info = store.tensor_info("olmo1b", "transformer.blocks.0.attn.q_proj.weight")
    assert info["shape"] == [6, 3]
    assert info["layer_index"] == 0


def test_stream_input_is_chunked_without_joining_source(tmp_path):
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    parts = (part for part in (b"abc", b"defgh", b"ijk"))
    result = store.put_tensor_stream("m", "t", parts, dtype="U8", shape=(11,))
    assert result["chunk_count"] == 3
    assert b"".join(store.iter_tensor_chunks("m", "t")) == b"abcdefghijk"


def test_unknown_model_rejected(tmp_path):
    store = SQLiteModelStore(tmp_path / "models.sqlite3")
    try:
        store.put_tensor("missing", "t", b"x", dtype="U8", shape=(1,))
    except ModelStoreError as exc:
        assert "unknown model_id" in str(exc)
    else:
        raise AssertionError("expected ModelStoreError")

 
def test_zstd_chunk_round_trip_when_available(tmp_path):
    import pytest
    pytest.importorskip("zstandard")
    store = SQLiteModelStore(tmp_path / "zstd.sqlite3", chunk_bytes=9)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    original = (b"OLMo-SQLite-Zstandard-" * 100)
    store.put_tensor_stream(
        "m", "compressed", (original[i:i + 13] for i in range(0, len(original), 13)),
        dtype="U8", shape=(len(original),), compression=True, compression_codec="zstd",
    )
    assert b"".join(store.iter_tensor_chunks("m", "compressed")) == original
    assert store.verify_tensor("m", "compressed")





def test_corrupt_zstd_chunk_reports_tensor_and_chunk_index(tmp_path):
    pytest.importorskip("zstandard")
    store = SQLiteModelStore(tmp_path / "zstd-corrupt.sqlite3", chunk_bytes=128)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    store.put_tensor(
        "m", "model.layers.0.weight", b"valid model bytes",
        dtype="U8", shape=(17,), compression=True, compression_codec="zstd",
    )
    with store._connect() as conn:
        conn.execute(
            "UPDATE tensor_chunks SET payload=? WHERE tensor_id=("
            "SELECT tensor_id FROM tensors WHERE model_id=? AND tensor_name=?) "
            "AND chunk_index=0",
            (sqlite3.Binary(b"not a valid zstandard frame"), "m", "model.layers.0.weight"),
        )

    with pytest.raises(
        ModelStoreError,
        match=r"Zstandard input stream is invalid for model\\.layers\\.0\\.weight\\[0\\]",
    ):
        store.get_tensor_bytes("m", "model.layers.0.weight")


def test_promote_model_atomically_replaces_old_tensor_payloads(tmp_path):
    store = SQLiteModelStore(tmp_path / "promote.sqlite3", chunk_bytes=2)
    store.register_model("canonical", upstream_name="old-source", upstream_revision="old")
    store.put_tensor(
        "canonical", "stale.weight", b"old", dtype="U8", shape=(3,), compression=False
    )
    store.register_model("staging", upstream_name="new-source", upstream_revision="new")
    store.put_tensor(
        "staging", "fresh.weight", b"new-model", dtype="U8", shape=(9,), compression=False
    )

    store.promote_model("staging", "canonical", replace=True)

    assert store.model_info("canonical")["upstream_name"] == "new-source"
    assert store.get_tensor_bytes("canonical", "fresh.weight") == b"new-model"
    assert [item["tensor_name"] for item in store.list_tensors("canonical")] == ["fresh.weight"]
    with pytest.raises(KeyError, match="staging"):
        store.model_info("staging")


def test_promote_model_requires_existing_staging_model(tmp_path):
    store = SQLiteModelStore(tmp_path / "promote.sqlite3")
    with pytest.raises(ModelStoreError, match="staging model not found"):
        store.promote_model("missing-stage", "canonical")


def test_bounded_range_read_crosses_chunks_without_reading_full_tensor(tmp_path):
    store = SQLiteModelStore(tmp_path / "range.sqlite3", chunk_bytes=5)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = b"0123456789abcdefghijklmnopqrstuvwxyz"
    store.put_tensor("m", "weights", source, dtype="U8", shape=(len(source),), compression=False)

    assert store.read_tensor_range("m", "weights", 3, 17) == source[3:20]
    assert store.read_tensor_range("m", "weights", 0, 5) == source[:5]
    assert store.read_tensor_range("m", "weights", len(source), 0) == b""
    with pytest.raises(ValueError, match="exceeds tensor size"):
        store.read_tensor_range("m", "weights", len(source) - 1, 2)
    with pytest.raises(ModelStoreError, match="max_read_bytes"):
        store.read_tensor_range("m", "weights", 0, 10, max_read_bytes=9)


def test_bounded_range_read_verifies_only_intersecting_chunk_payloads(tmp_path):
    store = SQLiteModelStore(tmp_path / "range-check.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = b"abcdefghijkl"
    store.put_tensor("m", "weights", source, dtype="U8", shape=(len(source),), compression=False)
    with store._connect() as conn:
        conn.execute(
            "UPDATE tensor_chunks SET checksum=? WHERE tensor_id=(SELECT tensor_id FROM tensors WHERE model_id=? AND tensor_name=?) AND chunk_index=?",
            ("0" * 64, "m", "weights", 2),
        )

    # Corruption in a later, non-intersecting chunk does not force that chunk
    # into memory for this bounded read; selecting it must detect the bad hash.
    assert store.read_tensor_range("m", "weights", 0, 4) == source[:4]
    with pytest.raises(ModelStoreError, match="chunk integrity failure"):
        store.read_tensor_range("m", "weights", 8, 4)



def _make_test_gguf(path):
    import struct

    def string(value):
        encoded = value.encode()
        return struct.pack("<Q", len(encoded)) + encoded

    metadata = string("general.alignment") + struct.pack("<I", 4) + struct.pack("<I", 32)
    tensor_info = (
        string("tensor.f32") + struct.pack("<I", 1) + struct.pack("<Q", 4)
        + struct.pack("<IQ", 0, 0)
        + string("tensor.f16") + struct.pack("<I", 1) + struct.pack("<Q", 4)
        + struct.pack("<IQ", 1, 32)
    )
    header = b"GGUF" + struct.pack("<IQQ", 3, 2, 1) + metadata + tensor_info
    data_start = ((len(header) + 31) // 32) * 32
    header += bytes(data_start - len(header))
    tensor1 = struct.pack("<4f", 1.0, 2.0, 3.0, 4.0)
    tensor2 = struct.pack("<4e", 5.0, 6.0, 7.0, 8.0)
    path.write_bytes(header + tensor1 + bytes(16) + tensor2)
    return path.read_bytes()


def test_gguf_import_splits_tensors_and_reconstructs_virtual_file(tmp_path):
    from sifo.runtime.virtual_gguf import (
        SQLiteVirtualGGUF, TENSOR_PREFIX, import_gguf,
    )

    source = tmp_path / "model.gguf"
    original = _make_test_gguf(source)
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=11)
    store.register_model(
        "olmo3", upstream_name="source/model", upstream_revision="pinned-revision",
        manifest={"architecture": "Olmo3ForCausalLM"},
    )

    result = import_gguf(store, source, model_id="olmo3", read_bytes=7)
    virtual = SQLiteVirtualGGUF(store, "olmo3", max_read_bytes=1024)

    assert result["format"] == "GGUF"
    assert result["version"] == 3
    assert result["tensor_count"] == 2
    assert result["storage"] == "sqlite-per-tensor-chunks"
    assert result["persistent_gguf_file"] is False
    assert virtual.size == len(original)
    assert virtual.read(0, len(original)) == original
    assert virtual.verify()["verified"] is True
    tensor_names = [x["tensor_name"] for x in store.list_tensors("olmo3")]
    assert f"{TENSOR_PREFIX}00000000" in tensor_names
    assert f"{TENSOR_PREFIX}00000001" in tensor_names
    assert "__gguf__/model.gguf" not in tensor_names


def test_gguf_import_rejects_invalid_and_unsupported_files(tmp_path):
    from sifo.runtime.virtual_gguf import VirtualGGUFError, import_gguf

    store = SQLiteModelStore(tmp_path / "models.sqlite3")
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    invalid = tmp_path / "not.gguf"
    invalid.write_bytes(b"NOPE" + bytes(64))
    with pytest.raises(VirtualGGUFError, match="GGUF magic"):
        import_gguf(store, invalid, model_id="m")

    unsupported = tmp_path / "future.gguf"
    unsupported.write_bytes(b"GGUF" + (99).to_bytes(4, "little") + bytes(64))
    with pytest.raises(VirtualGGUFError, match="unsupported GGUF version"):
        import_gguf(store, unsupported, model_id="m")


def test_virtual_gguf_read_is_bounded(tmp_path):
    from sifo.runtime.virtual_gguf import SQLiteVirtualGGUF, import_gguf

    source = tmp_path / "model.gguf"
    _make_test_gguf(source)
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=32)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    import_gguf(store, source, model_id="m")
    virtual = SQLiteVirtualGGUF(store, "m", max_read_bytes=16)
    with pytest.raises(ModelStoreError, match="max_read_bytes"):
        virtual.read(0, 17)


def test_build_virtual_gguf_imports_tensors_and_removes_temporary_file(tmp_path, monkeypatch):
    from sifo.runtime import virtual_gguf

    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=19)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source_bytes = _make_test_gguf(tmp_path / "fixture.gguf")

    def fake_export(_store, output_dir, **kwargs):
        output = __import__("pathlib").Path(output_dir)
        output.mkdir(parents=True)
        model_file = output / "model-q4_K_M.gguf"
        model_file.write_bytes(source_bytes)
        return {
            "format": "GGUF", "quantization": kwargs["quantize"],
            "model_file_path": str(model_file),
        }

    monkeypatch.setattr(
        "sifo.exporters.ollama_gguf.export_olmo3_sqlite_to_ollama_gguf",
        fake_export,
    )
    result = virtual_gguf.build_virtual_gguf(
        store, llama_cpp_dir=tmp_path / "llama.cpp",
        model_id="m", temp_parent=tmp_path,
    )

    assert result["persistent_gguf_file"] is False
    assert result["temporary_export_removed"] is True
    assert result["virtual_gguf"]["storage"] == "sqlite-per-tensor-chunks"
    virtual = virtual_gguf.SQLiteVirtualGGUF(store, "m")
    assert virtual.read(0, len(source_bytes)) == source_bytes
    assert not list(tmp_path.glob("sifo-virtual-gguf-*"))


def test_virtual_gguf_eof_reads_and_fuse_permissions(tmp_path):
    import os
    from sifo.runtime.virtual_gguf import SQLiteVirtualGGUF, _FuseOperations, import_gguf

    source = tmp_path / "model.gguf"
    payload = _make_test_gguf(source)
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=64)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    import_gguf(store, source, model_id="m")
    virtual = SQLiteVirtualGGUF(store, "m")
    assert virtual.read(virtual.size + 10, 32) == b""
    ops = _FuseOperations(virtual)
    assert ops.access("/", os.X_OK) == 0
    assert ops.access("/model.gguf", os.R_OK) == 0
    with pytest.raises(OSError):
        ops.access("/model.gguf", os.W_OK)
    with pytest.raises(OSError):
        ops.open("/model.gguf", os.O_WRONLY)
    assert ops.read("/model.gguf", 8, 0, 0) == payload[:8]


def test_gguf_import_rejects_nonzero_alignment_padding(tmp_path):
    from sifo.runtime.virtual_gguf import VirtualGGUFError, import_gguf

    source = tmp_path / "bad-padding.gguf"
    payload = bytearray(_make_test_gguf(source))
    payload[-9] = 1
    source.write_bytes(payload)
    store = SQLiteModelStore(tmp_path / "models.sqlite3")
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    with pytest.raises(VirtualGGUFError, match="padding contains non-zero"):
        import_gguf(store, source, model_id="m")


def test_ollama_compat_api_tags_and_non_streaming_chat(tmp_path):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.request import Request, urlopen
    from sifo.runtime.ollama_compat import create_ollama_compat_server

    seen = {}

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            seen["request"] = json.loads(self.rfile.read(length))
            body = json.dumps({
                "choices": [{
                    "message": {"role": "assistant", "content": "hello from SQLite"},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3},
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    upstream_thread.start()
    server = create_ollama_compat_server(
        "127.0.0.1", 0,
        upstream_url=f"http://127.0.0.1:{upstream.server_port}",
        model_name="sifo-olmo3", model_size=123456,
        model_digest="a" * 64, quantization="Q4_K_M",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        with urlopen(base + "/api/tags") as response:
            tags = json.loads(response.read())
        assert tags["models"][0]["name"] == "sifo-olmo3:latest"
        assert tags["models"][0]["size"] == 123456
        with urlopen(base + "/api/version") as response:
            assert json.loads(response.read())["version"].endswith("-sifo")
        show_request = Request(
            base + "/api/show",
            data=json.dumps({"model": "sifo-olmo3"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(show_request) as response:
            shown = json.loads(response.read())
        assert shown["details"]["family"] == "olmo"
        assert shown["model_info"]["general.architecture"] == "olmo2"
        request = Request(
            base + "/api/chat",
            data=json.dumps({
                "model": "sifo-olmo3",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": False,
                "options": {"temperature": 0, "num_predict": 12},
            }).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            result = json.loads(response.read())
        assert result["message"]["content"] == "hello from SQLite"
        assert result["done"] is True
        assert seen["request"]["model"] == "sifo-olmo3"
        assert seen["request"]["max_tokens"] == 12
    finally:
        server.shutdown()
        server.server_close()
        upstream.shutdown()
        upstream.server_close()


def test_ollama_compat_streaming_chat_returns_ndjson_chunks(tmp_path):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.request import Request, urlopen
    from sifo.runtime.ollama_compat import create_ollama_compat_server

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            events = [
                {"choices": [{"delta": {"content": "hello "}, "finish_reason": None}]},
                {"choices": [{"delta": {"content": "world"}, "finish_reason": None}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            ]
            body = "".join(
                "data: " + json.dumps(event) + "\n\n" for event in events
            ) + "data: [DONE]\n\n"
            encoded = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, *_args):
            pass

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    server = create_ollama_compat_server(
        "127.0.0.1", 0,
        upstream_url=f"http://127.0.0.1:{upstream.server_port}",
        model_name="sifo-olmo3", model_size=123,
        model_digest="b" * 64,
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/chat",
            data=json.dumps({
                "model": "sifo-olmo3",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": True,
            }).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            chunks = [json.loads(line) for line in response.read().splitlines() if line]
        assert [x["message"]["content"] for x in chunks[:-1]] == ["hello ", "world"]
        assert chunks[-1]["done"] is True
    finally:
        server.shutdown()
        server.server_close()
        upstream.shutdown()
        upstream.server_close()


def test_promote_model_refuses_implicit_canonical_replacement(tmp_path):
    store = SQLiteModelStore(tmp_path / "promote-safe.sqlite3", chunk_bytes=2)
    store.register_model("canonical", upstream_name="original", upstream_revision="rev-1")
    store.put_tensor(
        "canonical", "original.weight", b"old", dtype="U8",
        shape=(3,), compression=False,
    )
    store.register_model("staging", upstream_name="replacement", upstream_revision="rev-2")
    store.put_tensor(
        "staging", "replacement.weight", b"new", dtype="U8",
        shape=(3,), compression=False,
    )

    with pytest.raises(ModelStoreError, match="pass replace=True"):
        store.promote_model("staging", "canonical")

    assert store.model_info("canonical")["upstream_name"] == "original"
    assert store.get_tensor_bytes("canonical", "original.weight") == b"old"
    assert store.get_tensor_bytes("staging", "replacement.weight") == b"new"



def test_chunk_splitter_uses_read_only_views_for_full_source_chunks():
    source = bytearray(b"abcdefghijkl")
    chunks = list(SQLiteModelStore._split_chunks([source], 4))
    assert [bytes(chunk) for chunk in chunks] == [b"abcd", b"efgh", b"ijkl"]
    assert all(isinstance(chunk, memoryview) and chunk.readonly for chunk in chunks)


def test_chunk_splitter_handles_boundaries_and_non_contiguous_views():
    source = memoryview(b"0123456789")[::2]
    chunks = list(SQLiteModelStore._split_chunks([b"ab", source, b"XYZ"], 4))
    assert [bytes(chunk) for chunk in chunks] == [b"ab02", b"468X", b"YZ"]


def test_model_store_accepts_zero_copy_views_as_sqlite_blobs(tmp_path):
    store = SQLiteModelStore(tmp_path / "memoryview.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = bytearray(b"abcdefghijkl")
    result = store.put_tensor_stream(
        "m", "weights", [source], dtype="U8", shape=(len(source),), compression=False,
    )
    assert result["chunk_count"] == 3
    assert store.get_tensor_bytes("m", "weights") == bytes(source)
    assert store.verify_tensor("m", "weights")



def test_range_read_fetches_selected_payloads_in_one_sql_statement(tmp_path, monkeypatch):
    store = SQLiteModelStore(tmp_path / "range-one-query.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = b"0123456789abcdef"
    store.put_tensor("m", "weights", source, dtype="U8", shape=(len(source),), compression=False)

    statements = []
    original_connect = store._connect

    class TracedConnection:
        def __init__(self, connection):
            self.connection = connection
        def __enter__(self):
            self.connection.set_trace_callback(statements.append)
            return self.connection
        def __exit__(self, exc_type, exc, tb):
            self.connection.close()
            return False

    # Warm the one-time tensor/chunk offset metadata first.
    assert store.read_tensor_range("m", "weights", 0, 1) == source[:1]
    monkeypatch.setattr(store, "_connect", lambda: TracedConnection(original_connect()))
    assert store.read_tensor_range("m", "weights", 3, 9) == source[3:12]
    selects = [
        sql for sql in statements
        if sql.lstrip().upper().startswith(("SELECT", "WITH"))
    ]
    assert len(selects) == 1
    assert "FROM tensor_chunks WHERE tensor_id=" in selects[0]
    assert "AND chunk_index IN (" in selects[0]


def test_range_read_detects_missing_chunk_inventory(tmp_path):
    store = SQLiteModelStore(tmp_path / "range-missing.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = b"abcdefgh"
    store.put_tensor("m", "weights", source, dtype="U8", shape=(len(source),), compression=False)
    with store._connect() as conn:
        conn.execute(
            "DELETE FROM tensor_chunks WHERE tensor_id=("
            "SELECT tensor_id FROM tensors WHERE model_id=? AND tensor_name=?) AND chunk_index=1",
            ("m", "weights"),
        )
    with pytest.raises(ModelStoreError, match="invalid chunk inventory|chunk inventory mismatch"):
        store.read_tensor_range("m", "weights", 0, 4)



def test_range_read_reuses_chunk_layout_and_invalidates_after_tensor_replace(tmp_path, monkeypatch):
    store = SQLiteModelStore(tmp_path / "range-layout-cache.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    first = b"abcdefghijkl"
    store.put_tensor("m", "weights", first, dtype="U8", shape=(len(first),), compression=False)
    assert store.read_tensor_range("m", "weights", 2, 6) == first[2:8]
    assert ("m", "weights") in store._chunk_layout_cache

    # A replacement must invalidate tensor_id, size and offsets in both caches.
    second = b"ABCDEFGHIJKLMNOPQRST"
    store.put_tensor("m", "weights", second, dtype="U8", shape=(len(second),), compression=False)
    assert ("m", "weights") not in store._chunk_layout_cache
    assert store.read_tensor_range("m", "weights", 10, 8) == second[10:18]
    assert store._chunk_layout_cache[("m", "weights")][0][-1][2] == len(second)


def test_range_read_checks_selected_chunk_limit_after_layout_cache_hit(tmp_path):
    store = SQLiteModelStore(tmp_path / "range-limit-cache.sqlite3", chunk_bytes=8)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = b"abcdefghABCDEFGH"
    store.put_tensor("m", "weights", source, dtype="U8", shape=(len(source),), compression=False)
    assert store.read_tensor_range("m", "weights", 0, 2) == source[:2]
    with pytest.raises(ModelStoreError, match="chunk exceeds decompression limit"):
        store.read_tensor_range("m", "weights", 8, 2, max_chunk_bytes=4)



def test_read_tensor_rows_preserves_order_and_duplicates_with_one_chunk_fetch(tmp_path, monkeypatch):
    store = SQLiteModelStore(tmp_path / "rows-batched.sqlite3", chunk_bytes=16)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = bytes(range(96))
    store.put_tensor("m", "embedding", source, dtype="U8", shape=(12,8), compression=False)

    # Warm tensor/chunk metadata; then observe only payload-fetch queries.
    assert store.read_tensor_rows("m", "embedding", [0], 8) == source[:8]
    statements=[]
    original_connect=store._connect
    class TracedConnection:
        def __init__(self,connection): self.connection=connection
        def __enter__(self):
            self.connection.set_trace_callback(statements.append)
            return self.connection
        def __exit__(self,exc_type,exc,tb):
            self.connection.close()
            return False
    monkeypatch.setattr(store,"_connect",lambda:TracedConnection(original_connect()))
    expected=b"".join(source[i*8:(i+1)*8] for i in [7,1,7,5])
    actual=store.read_tensor_rows("m","embedding",[7,1,7,5],8)
    assert actual==expected
    selects=[sql for sql in statements if sql.lstrip().upper().startswith(("SELECT","WITH"))]
    assert len(selects)==1
    assert "AND chunk_index IN (" in selects[0]


def test_read_tensor_rows_rejects_invalid_indices_and_respects_memory_bounds(tmp_path):
    store = SQLiteModelStore(tmp_path / "rows-bounds.sqlite3", chunk_bytes=16)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source=bytes(range(64))
    store.put_tensor("m","embedding",source,dtype="U8",shape=(8,8),compression=False)
    with pytest.raises(ValueError,match="outside tensor"):
        store.read_tensor_rows("m","embedding",[8],8)
    with pytest.raises(ModelStoreError,match="requested rows exceed max_read_bytes"):
        store.read_tensor_rows("m","embedding",[0,1],8,max_read_bytes=8)



def test_read_tensor_rows_preserves_order_and_duplicates_with_one_chunk_fetch(tmp_path, monkeypatch):
    store = SQLiteModelStore(tmp_path / "rows-batched.sqlite3", chunk_bytes=16)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    source = bytes(range(96))
    store.put_tensor("m", "embedding", source, dtype="U8", shape=(12,8), compression=False)
    assert store.read_tensor_rows("m", "embedding", [0], 8) == source[:8]

    statements=[]
    original_connect=store._connect
    class TracedConnection:
        def __init__(self,connection): self.connection=connection
        def __enter__(self):
            self.connection.set_trace_callback(statements.append)
            return self.connection
        def __exit__(self,exc_type,exc,tb):
            self.connection.close()
            return False
    monkeypatch.setattr(store,"_connect",lambda:TracedConnection(original_connect()))
    expected=b"".join(source[i*8:(i+1)*8] for i in [7,1,7,5])
    actual=store.read_tensor_rows("m","embedding",[7,1,7,5],8)
    assert actual==expected
    selects=[sql for sql in statements if sql.lstrip().upper().startswith(("SELECT","WITH"))]
    assert len(selects)==1
    assert "AND chunk_index IN (" in selects[0]


def test_read_tensor_rows_rejects_invalid_indices_and_respects_memory_bounds(tmp_path):
    store=SQLiteModelStore(tmp_path/"rows-bounds.sqlite3",chunk_bytes=16)
    store.register_model("m",upstream_name="source",upstream_revision="rev")
    source=bytes(range(64))
    store.put_tensor("m","embedding",source,dtype="U8",shape=(8,8),compression=False)
    with pytest.raises(ValueError,match="outside tensor"):
        store.read_tensor_rows("m","embedding",[8],8)
    with pytest.raises(ModelStoreError,match="requested rows exceed max_read_bytes"):
        store.read_tensor_rows("m","embedding",[0,1],8,max_read_bytes=8)
