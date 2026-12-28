import json
import sqlite3
from pathlib import Path

import pytest

from sifo.learning_data import LearningStore, export_dataset, import_reviewed_memory


def _approve_all(store: LearningStore, ids: list[int]) -> None:
    for example_id in ids:
        assert store.decide(example_id, "approved", actor="test-reviewer")


def test_add_is_pending_and_duplicate_is_skipped(tmp_path: Path):
    store = LearningStore(tmp_path / "learning.sqlite3")
    first = store.add("Apa itu SIFO?", "SIFO adalah platform AI lokal.", source="guru")
    second = store.add("Apa itu SIFO?", "SIFO adalah platform AI lokal.", source="copy")
    assert first["created"] is True
    assert first["status"] == "pending"
    assert second["created"] is False
    assert store.stats() == {"pending": 1, "approved": 0, "rejected": 0, "total": 1}


def test_unreviewed_records_are_never_exported(tmp_path: Path):
    store = LearningStore(tmp_path / "learning.sqlite3")
    for index in range(20):
        store.add(f"Pertanyaan unik {index}?", f"Jawaban {index}.")
    with pytest.raises(ValueError, match="approved"):
        export_dataset(store, tmp_path / "dataset")


def test_export_uses_reviewed_data_and_holds_out_question_groups(tmp_path: Path):
    store = LearningStore(tmp_path / "learning.sqlite3")
    ids = []
    for index in range(30):
        ids.append(store.add(f"Pertanyaan {index}?", f"Jawaban yang benar untuk nomor {index}.")["id"])
    # Add a repeated question with a second answer: both versions must stay in one split.
    ids.append(store.add("Pertanyaan 0?", "Jawaban alternatif yang telah diverifikasi.")["id"])
    _approve_all(store, ids)

    result = export_dataset(store, tmp_path / "dataset", seed=17)
    assert result["train_examples"] >= 10
    assert result["eval_examples"] >= 3
    train = [json.loads(line) for line in (tmp_path / "dataset" / "train.jsonl").read_text().splitlines()]
    evaluation = [json.loads(line) for line in (tmp_path / "dataset" / "eval.jsonl").read_text().splitlines()]
    train_hashes = {row["metadata"]["question_sha256"] for row in train}
    eval_hashes = {row["metadata"]["question_sha256"] for row in evaluation}
    assert train_hashes.isdisjoint(eval_hashes)
    manifest = json.loads((tmp_path / "dataset" / "manifest.json").read_text())
    assert manifest["train_sha256"] and manifest["eval_sha256"]


def test_review_state_is_one_way_from_pending(tmp_path: Path):
    store = LearningStore(tmp_path / "learning.sqlite3")
    row = store.add("Apa ibu kota Indonesia?", "Jakarta.")
    assert store.decide(row["id"], "rejected")
    assert store.decide(row["id"], "approved") is False
    assert store.approved() == []


def test_memory_import_only_creates_pending_pairs_from_reviewed_records(tmp_path: Path):
    memory_db = tmp_path / "knowledge.sqlite3"
    with sqlite3.connect(memory_db) as conn:
        conn.execute("""
            CREATE TABLE knowledge_records (
                id INTEGER PRIMARY KEY, content TEXT, source_type TEXT, source_id TEXT,
                conversation_id TEXT, metadata_json TEXT, trust TEXT
            )
        """)
        rows = [
            (1, "Apa ibu kota Indonesia?", "chat", "conv-a:message:0", "conv-a",
             json.dumps({"role": "user"}), "reviewed"),
            (2, "Jakarta.", "chat", "conv-a:message:1", "conv-a",
             json.dumps({"role": "assistant"}), "reviewed"),
            (3, "Jangan impor", "chat", "conv-b:message:0", "conv-b",
             json.dumps({"role": "user"}), "unverified"),
            (4, "Jawaban belum ditinjau", "chat", "conv-b:message:1", "conv-b",
             json.dumps({"role": "assistant"}), "unverified"),
        ]
        conn.executemany("INSERT INTO knowledge_records VALUES (?, ?, ?, ?, ?, ?, ?)", rows)

    store = LearningStore(tmp_path / "learning.sqlite3")
    result = import_reviewed_memory(store, memory_db)
    assert result == {"imported": 1, "duplicates": 0}
    pending = store.pending()
    assert len(pending) == 1
    assert pending[0]["question"] == "Apa ibu kota Indonesia?"
    assert pending[0]["answer"] == "Jakarta."
    assert pending[0]["status"] == "pending"


def test_import_rejects_non_memory_database(tmp_path: Path):
    path = tmp_path / "not-memory.sqlite3"
    sqlite3.connect(path).close()
    with pytest.raises(ValueError, match="not a SIFO"):
        import_reviewed_memory(LearningStore(tmp_path / "learning.sqlite3"), path)


def test_add_rejects_empty_and_overlong_content(tmp_path: Path):
    store = LearningStore(tmp_path / "learning.sqlite3")
    with pytest.raises(ValueError, match="must not be empty"):
        store.add("  ", "answer")
    with pytest.raises(ValueError, match="character limit"):
        store.add("question", "x" * 200_001)


def test_export_is_deterministic_for_same_seed(tmp_path: Path):
    store = LearningStore(tmp_path / "learning.sqlite3")
    ids = [
        store.add(f"Distinct question {index}", f"Answer {index}")["id"]
        for index in range(20)
    ]
    _approve_all(store, ids)
    first = export_dataset(store, tmp_path / "one", seed=42)
    second = export_dataset(store, tmp_path / "two", seed=42)
    assert first["train_sha256"] == second["train_sha256"]
    assert first["eval_sha256"] == second["eval_sha256"]
