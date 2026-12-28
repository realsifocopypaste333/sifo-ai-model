from __future__ import annotations

import io
import zipfile

import pytest

from sifo.storage.attachment_store import AttachmentError, SQLiteAttachmentStore


def test_text_attachment_is_chunked_extracted_and_scoped(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3", chunk_bytes=7)
    original = b"SQLite first, then native inference."
    item = store.store("chat_1", "notes.txt", original)

    assert item["category"] == "text"
    assert item["extraction_status"] == "ready"
    assert item["extracted_characters"] == len(original.decode())
    assert b"".join(store.iter_chunks(item["id"], "chat_1")) == original
    context = store.context_for([item["id"]], "chat_1")
    assert "SQLite first, then native inference." in context
    assert "untrusted" in context.lower()
    assert store.get(item["id"], "other_chat") is None
    with pytest.raises(AttachmentError):
        store.context_for([item["id"]], "other_chat")



def test_utf16_text_attachment_is_extracted_and_scoped(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3")
    original = "SIFO can read this document.\nSecond line.".encode("utf-16")
    item = store.store("chat_1", "notes.txt", original)

    assert item["extraction_status"] == "ready"
    assert "SIFO can read this document." in store.context_for([item["id"]], "chat_1")
    assert "Second line." in store.context_for([item["id"]], "chat_1")


def test_invalid_text_encoding_is_reported_as_attachment_error(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3")
    with pytest.raises(AttachmentError, match="UTF-8, UTF-16 or UTF-32"):
        store.store("chat_1", "broken.txt", b"\xff\xfe\x00")

def test_delete_removes_original_chunks(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3", chunk_bytes=4)
    item = store.store("chat_1", "code.py", b"print('hello')")

    assert store.delete(item["id"], "chat_1") is True
    assert store.get(item["id"], "chat_1") is None
    assert list(store.iter_chunks(item["id"], "chat_1")) == []
    assert store.delete(item["id"], "chat_1") is False


def test_unsupported_extension_and_mismatched_signature_are_rejected(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3")
    with pytest.raises(AttachmentError, match="Unsupported file type"):
        store.store("chat_1", "payload.exe", b"not executable")

    with pytest.raises(AttachmentError, match="signature"):
        store.store("chat_1", "photo.png", b"not a PNG")


def test_image_can_be_stored_but_is_not_claimed_as_understood(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3")
    png_header = b"\x89PNG\r\n\x1a\n" + b"small-test-image"
    item = store.store("chat_1", "photo.png", png_header)

    assert item["category"] == "image"
    assert item["extraction_status"] == "stored_only"
    assert "cannot interpret raw image" in item["extraction_note"]
    assert "No readable text" in store.context_for([item["id"]], "chat_1")


def test_docx_text_is_extracted_without_running_document_content(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3")
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="urn:test"><w:body><w:p><w:r><w:t>Project notes</w:t></w:r></w:p></w:body></w:document>',
        )
    item = store.store("chat_1", "notes.docx", payload.getvalue())

    assert item["extraction_status"] == "ready"
    assert "Project notes" in store.context_for([item["id"]], "chat_1")

def test_streaming_store_accepts_files_larger_than_32_mib(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3", chunk_bytes=256 * 1024)
    expected_size = 32 * 1024 * 1024 + 1
    header = b"\x00\x00\x00\x18ftypisom"

    def source():
        yield header
        remaining = expected_size - len(header)
        while remaining:
            size = min(128 * 1024, remaining)
            yield b"x" * size
            remaining -= size

    item = store.store_stream("chat_large", "large.mp4", source())

    assert item["size_bytes"] == expected_size
    assert item["category"] == "video"
    assert item["extraction_status"] == "stored_only"
    chunks = list(store.iter_chunks(item["id"], "chat_large"))
    assert sum(map(len, chunks)) == expected_size
    assert max(map(len, chunks)) <= 256 * 1024



def test_knowledge_items_for_requires_same_conversation_and_returns_extracted_text(tmp_path):
    store = SQLiteAttachmentStore(tmp_path / "attachments.sqlite3")
    item = store.store("conversation-a", "notes.txt", b"Only extracted text enters memory.")
    values = store.knowledge_items_for([item["id"]], "conversation-a")
    assert len(values) == 1
    assert values[0]["extracted_text"] == "Only extracted text enters memory."
    assert values[0]["sha256"] == item["sha256"]
    with pytest.raises(AttachmentError):
        store.knowledge_items_for([item["id"]], "conversation-b")
