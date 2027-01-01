import json
import os
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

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


def test_memory_search_corrects_obvious_typo_using_reviewed_wikipedia_title(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    saved = memory.remember(
        "Linus Torvalds is a Finnish-American software engineer known for his work on operating-system development.",
        source_type="wikipedia",
        source_id="wikipedia:linus-torvalds",
        title="Linus Torvalds",
        metadata={"source_url": "https://en.wikipedia.org/wiki/Linus_Torvalds"},
        approved=True,
    )
    record_id = saved["record"]["id"]
    assert memory.mark_reviewed(record_id, approved=True) is True

    results = memory.search(
        "who is linux torlvald",
        include_unverified=False,
    )
    assert results
    assert results[0]["source_type"] == "wikipedia"
    assert results[0]["title"] == "Linus Torvalds"
    assert results[0]["metadata"]["source_url"].endswith("/Linus_Torvalds")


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


def test_batch_validation_fails_before_any_write(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    with pytest.raises(ValueError):
        memory.remember_many([
            {
                "content": "valid first item",
                "source_type": "chat",
                "source_id": "first",
            },
            {
                "content": "invalid trust must not be accepted",
                "source_type": "chat",
                "source_id": "second",
                "trust": "verified",
            },
        ], approved=True)
    assert memory.stats()["records"] == 0


def test_batch_database_failure_rolls_back_records_and_audit(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    with memory._connect() as conn:
        conn.execute("""
            CREATE TRIGGER fail_selected_insert
            BEFORE INSERT ON knowledge_records
            WHEN NEW.source_id = 'fail'
            BEGIN
                SELECT RAISE(ABORT, 'forced test failure');
            END
        """)
    with pytest.raises(sqlite3.IntegrityError):
        memory.remember_many([
            {"content": "first item should roll back", "source_type": "chat", "source_id": "first"},
            {"content": "second item forces failure", "source_type": "chat", "source_id": "fail"},
        ], approved=True)
    assert memory.stats()["records"] == 0
    with memory._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM knowledge_audit").fetchone()[0] == 0
    assert memory.search("first item") == []


def test_new_records_cannot_be_marked_reviewed_or_verified_at_ingestion(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    for trust in ("reviewed", "verified"):
        with pytest.raises(ValueError):
            memory.remember(
                "A trust level must not be caller supplied.",
                source_type="test",
                source_id=f"trust-{trust}",
                trust=trust,
                approved=True,
            )
    assert memory.stats()["records"] == 0


def test_review_does_not_downgrade_verified_legacy_record(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    result = memory.remember(
        "Legacy verified record should retain its trust.",
        source_type="test", source_id="legacy", approved=True,
    )
    record_id = result["record"]["id"]
    with memory._connect() as conn:
        conn.execute("UPDATE knowledge_records SET trust='verified' WHERE id=?", (record_id,))
    assert memory.mark_reviewed(record_id, approved=True) is True
    records = memory.search("Legacy verified", include_unverified=False)
    assert len(records) == 1
    assert records[0]["trust"] == "verified"


def test_fts_rebuild_repairs_external_content_index(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    memory.remember(
        "A unique reconstruction marker for the FTS index.",
        source_type="test", source_id="fts", approved=True,
    )
    if not memory.fts5_available:
        pytest.skip("SQLite build does not provide FTS5")
    with memory._connect() as conn:
        conn.execute("INSERT INTO knowledge_fts(knowledge_fts) VALUES ('delete-all')")
    assert memory.integrity_check()["ok"] is False
    assert memory.rebuild_fts_index() is True
    assert memory.integrity_check()["ok"] is True
    assert len(memory.search("reconstruction marker")) == 1


def test_search_ranks_records_with_more_query_term_coverage_first(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    memory.remember(
        "alpha is mentioned here",
        source_type="test", source_id="partial", title="Partial match", approved=True,
    )
    memory.remember(
        "alpha beta are both central concepts",
        source_type="test", source_id="strong", title="Stronger match", approved=True,
    )
    results = memory.search("alpha beta gamma", limit=2)
    assert len(results) == 2
    assert results[0]["source_id"] == "strong"


def test_search_fallback_includes_titles(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    memory.remember(
        "A short body with no searchable title terms.",
        source_type="test", source_id="title-only",
        title="SIFO specialized retrieval subsystem", approved=True,
    )
    memory.fts5_available = False
    results = memory.search("specialized retrieval")
    assert len(results) == 1
    assert results[0]["source_id"] == "title-only"


def test_metadata_must_be_finite_json_and_bounded(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    with pytest.raises(ValueError):
        memory.remember(
            "Reject NaN metadata",
            source_type="test", source_id="nan",
            metadata={"value": float("nan")}, approved=True,
        )
    with pytest.raises(ValueError):
        memory.remember(
            "Reject oversized metadata",
            source_type="test", source_id="large",
            metadata={"value": "x" * 17_000}, approved=True,
        )
    assert memory.stats()["records"] == 0


def test_stats_do_not_disclose_database_path(tmp_path):
    path = tmp_path / "private" / "knowledge.sqlite3"
    memory = SQLiteKnowledgeMemory(path)
    stats = memory.stats()
    assert "database" not in stats
    assert str(path) not in json.dumps(stats)


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions only")
def test_database_file_permissions_are_private(tmp_path):
    path = tmp_path / "knowledge.sqlite3"
    SQLiteKnowledgeMemory(path)
    assert path.stat().st_mode & 0o777 == 0o600



def test_batch_limit_is_enforced_while_consuming_iterable(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    items = (
        {
            "content": f"bounded iterator item {index}",
            "source_type": "test",
            "source_id": str(index),
        }
        for index in range(501)
    )
    with pytest.raises(ValueError, match="at most 500"):
        memory.remember_many(items, approved=True)
    assert memory.stats()["records"] == 0



def test_concurrent_duplicate_saves_are_serialized_and_audited(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    barrier = threading.Barrier(8)

    def save(index: int):
        barrier.wait(timeout=5)
        return memory.remember(
            "One shared fact should produce exactly one memory record.",
            source_type="chat",
            source_id=f"parallel-{index}",
            conversation_id=f"conversation-{index}",
            approved=True,
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(save, range(8)))

    assert sum(result["created"] is True for result in results) == 1
    assert sum(result["created"] is False for result in results) == 7
    assert memory.stats()["records"] == 1
    with memory._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM knowledge_audit").fetchone()[0] == 8



def test_search_caches_title_vocabulary_and_invalidates_on_record_changes(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    saved = memory.remember(
        "Linus Torvalds wrote the Linux kernel.",
        source_type="test",
        source_id="linus",
        title="Linus Torvalds",
        approved=True,
    )
    assert memory.search("who is linux torlvald")
    first_revision = memory._title_terms_cache[True][0]
    first_vocabulary = memory._title_terms_cache[True][2]
    assert "linus" in first_vocabulary

    # A second lookup reuses the in-memory token set.
    assert memory.search("tell me about linus torvalds")
    assert memory._title_terms_cache[True][0] == first_revision
    assert memory._title_terms_cache[True][2] is first_vocabulary

    # Database triggers invalidate the cache for writes from any connection.
    memory.remember(
        "Ada Lovelace contributed to early computing.",
        source_type="test",
        source_id="ada",
        title="Ada Lovelace",
        approved=True,
    )
    assert memory._title_terms_cache[True][0] == first_revision
    assert memory.search("ada lovelace")
    second_revision = memory._title_terms_cache[True][0]
    assert second_revision > first_revision
    assert "lovelace" in memory._title_terms_cache[True][2]

    record_id = saved["record"]["id"]
    assert memory.mark_reviewed(record_id, approved=True)
    assert memory.search("linux torlvald", include_unverified=False)
    reviewed_revision = memory._title_terms_cache[False][0]
    assert reviewed_revision > second_revision

    assert memory.forget(record_id, approved=True)
    assert memory.search("linux torlvald", include_unverified=False) == []
    assert memory._title_terms_cache[False][0] > reviewed_revision
