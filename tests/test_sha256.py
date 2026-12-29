from __future__ import annotations
import hashlib
import io
import pytest
from sifo.storage.sha256 import (
    TensorSHA256, new_sha256, sha256_backend_info, sha256_chunks,
    sha256_file, sha256_hex, sha256_path,
)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
        (b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    ],
)
def test_sha256_known_vectors(payload, expected):
    assert sha256_hex(payload) == expected
    assert sha256_hex(memoryview(payload)) == expected


def test_sha256_accepts_bytearray_and_multidimensional_contiguous_views():
    payload = bytearray(b"buffer-protocol")
    view = memoryview(payload).cast("B", shape=(3, 5))
    assert sha256_hex(view) == hashlib.sha256(payload).hexdigest()


def test_sha256_copies_non_contiguous_views_safely():
    payload = memoryview(b"0123456789")[::2]
    assert sha256_hex(payload) == hashlib.sha256(b"02468").hexdigest()


def test_tensor_sha256_tracks_chunk_and_whole_tensor_digests():
    pieces = (b"alpha", b"", memoryview(b"beta"), bytearray(b"gamma"))
    tensor = TensorSHA256()
    chunk_digests = [tensor.add_chunk(piece) for piece in pieces]
    whole = b"".join(bytes(piece) for piece in pieces)
    assert chunk_digests == [hashlib.sha256(bytes(x)).hexdigest() for x in pieces]
    assert tensor.hexdigest() == hashlib.sha256(whole).hexdigest()
    assert tensor.digest() == hashlib.sha256(whole).digest()
    assert tensor.byte_length == len(whole)
    assert tensor.chunk_count == len(pieces)


def test_sha256_chunks_reports_bytes_and_chunk_count():
    digest, byte_length, chunk_count = sha256_chunks([b"ab", memoryview(b"cde")])
    assert digest == hashlib.sha256(b"abcde").hexdigest()
    assert (byte_length, chunk_count) == (5, 2)


def test_sha256_file_hashes_from_current_position():
    stream = io.BytesIO(b"prefix-payload")
    stream.seek(len(b"prefix-"))
    assert sha256_file(stream) == hashlib.sha256(b"payload").hexdigest()
    assert stream.tell() == len(b"prefix-payload")


def test_sha256_path_streams_file_without_loading_it_whole(tmp_path):
    path = tmp_path / "model.safetensors"
    payload = bytes(range(251)) * 100
    path.write_bytes(payload)
    assert sha256_path(path, buffering=127) == hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValueError, match="buffering"):
        sha256_path(path, buffering=0)


def test_sha256_backend_info_is_explicit_and_stable():
    info = sha256_backend_info()
    assert info["algorithm"] == "sha256"
    assert info["digest_bytes"] == 32
    assert info["block_bytes"] == 64
    assert isinstance(info["uses_native_hashlib_backend"], bool)
    assert new_sha256().name == "sha256"
