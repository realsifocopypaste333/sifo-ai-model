import pytest

from sifo.storage.knowledge_memory import SQLiteKnowledgeMemory


def test_memory_requires_explicit_approval(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    with pytest.raises(PermissionError):
        memory.remember("SIFO fact", source_type="chat", source_id="m1")
    assert memory.stats()["records"] == 0


def test_memory_remembers_deduplicates_and_searches_across_conversations(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    first = memory.remember(
        "SIFO memakai SQLite sebagai memori pengetahuan.",
        source_type="chat", source_id="message-1", conversation_id="chat-a",
        approved=True,
    )
    second = memory.remember(
        "SIFO memakai SQLite sebagai memori pengetahuan.",
        source_type="document", source_id="doc-9", conversation_id="chat-b",
        approved=True,
    )
    assert first["created"] is True
    assert second["created"] is False
    matches = memory.search("SQLite memori pengetahuan")
    assert len(matches) == 1
    assert matches[0]["conversation_id"] == "chat-a"
    assert matches[0]["trust"] == "unverified"


def test_memory_search_can_exclude_unverified_records(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    memory.remember(
        "Hasil benchmark mesin uji adalah 123.",
        source_type="benchmark", source_id="run-1", approved=True,
    )
    assert memory.search("benchmark mesin", include_unverified=False) == []


def test_memory_forget_requires_approval_and_updates_search(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    result = memory.remember(
        "Informasi privat yang harus bisa dihapus.",
        source_type="chat", source_id="private-1", approved=True,
    )
    record_id = result["record"]["id"]
    with pytest.raises(PermissionError):
        memory.forget(record_id)
    assert memory.forget(record_id, approved=True) is True
    assert memory.search("Informasi privat") == []


def test_memory_integrity_and_limits(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    memory.remember("Data uji checksum.", source_type="test", source_id="1", approved=True)
    assert memory.integrity_check()["ok"] is True
    with pytest.raises(ValueError):
        memory.remember("x" * 200_001, source_type="test", source_id="2", approved=True)



def test_memory_review_requires_approval_and_promotes_only_selected_record(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    result = memory.remember(
        "A fact that has been manually checked.",
        source_type="chat", source_id="review-me", approved=True,
    )
    record_id = result["record"]["id"]
    with pytest.raises(PermissionError):
        memory.mark_reviewed(record_id)
    assert memory.search("manually checked", include_unverified=False) == []
    assert memory.mark_reviewed(record_id, approved=True) is True
    reviewed = memory.search("manually checked", include_unverified=False)
    assert len(reviewed) == 1
    assert reviewed[0]["trust"] == "reviewed"
