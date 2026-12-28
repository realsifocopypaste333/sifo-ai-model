"""Persistent, consent-gated knowledge memory for SIFO.

The memory is separate from model weights, browser chat history, attachment
blobs and orchestration state. Callers must obtain explicit approval before
remembering or deleting data. Retrieved text is untrusted reference material.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

_SCHEMA_VERSION = 1
_MAX_CONTENT_CHARS = 200_000
_MAX_QUERY_CHARS = 2_000


@dataclass(frozen=True)
class KnowledgeRecord:
    id: int
    content: str
    source_type: str
    source_id: str
    conversation_id: str | None
    title: str
    created_at: str
    metadata: dict[str, object]
    trust: str


def _clean_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).replace("\x00", "")
    value = re.sub(r"[\t\r\f\v ]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


class SQLiteKnowledgeMemory:
    """SQLite/FTS5-backed shared knowledge store with explicit consent."""

    def __init__(self, db_path: str | Path, *, timeout: float = 10.0) -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.timeout = max(0.1, float(timeout))
        self.fts5_available = False
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=self.timeout)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def _initialize(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS knowledge_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL UNIQUE,
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    conversation_id TEXT,
                    title TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    trust TEXT NOT NULL DEFAULT 'unverified'
                        CHECK (trust IN ('unverified','reviewed','verified'))
                );
                CREATE INDEX IF NOT EXISTS idx_knowledge_source
                    ON knowledge_records(source_type, source_id);
                CREATE INDEX IF NOT EXISTS idx_knowledge_conversation
                    ON knowledge_records(conversation_id);
                CREATE TABLE IF NOT EXISTS knowledge_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    record_id INTEGER,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS knowledge_schema (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.execute(
                "INSERT OR IGNORE INTO knowledge_schema(version) VALUES (?)",
                (_SCHEMA_VERSION,),
            )
            try:
                conn.executescript("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts
                    USING fts5(content, title, content='knowledge_records',
                               content_rowid='id', tokenize='unicode61');
                    CREATE TRIGGER IF NOT EXISTS knowledge_records_ai
                    AFTER INSERT ON knowledge_records BEGIN
                        INSERT INTO knowledge_fts(rowid, content, title)
                        VALUES (new.id, new.content, new.title);
                    END;
                    CREATE TRIGGER IF NOT EXISTS knowledge_records_ad
                    AFTER DELETE ON knowledge_records BEGIN
                        INSERT INTO knowledge_fts(knowledge_fts, rowid, content, title)
                        VALUES ('delete', old.id, old.content, old.title);
                    END;
                    CREATE TRIGGER IF NOT EXISTS knowledge_records_au
                    AFTER UPDATE OF content, title ON knowledge_records BEGIN
                        INSERT INTO knowledge_fts(knowledge_fts, rowid, content, title)
                        VALUES ('delete', old.id, old.content, old.title);
                        INSERT INTO knowledge_fts(rowid, content, title)
                        VALUES (new.id, new.content, new.title);
                    END;
                """)
                self.fts5_available = True
            except sqlite3.OperationalError:
                self.fts5_available = False

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> dict[str, object]:
        return asdict(KnowledgeRecord(
            id=int(row["id"]), content=row["content"],
            source_type=row["source_type"], source_id=row["source_id"],
            conversation_id=row["conversation_id"], title=row["title"],
            created_at=row["created_at"], metadata=json.loads(row["metadata_json"]),
            trust=row["trust"],
        ))

    def remember(
        self, content: str, *, source_type: str, source_id: str,
        conversation_id: str | None = None, title: str = "",
        metadata: dict[str, object] | None = None, trust: str = "unverified",
        approved: bool = False, actor: str = "user",
    ) -> dict[str, object]:
        """Persist approved content. SHA-256 deduplication makes retries safe."""
        if not approved:
            raise PermissionError("Knowledge storage requires explicit user approval.")
        clean = _clean_text(content)
        if not clean:
            raise ValueError("Knowledge content must not be empty.")
        if len(clean) > _MAX_CONTENT_CHARS:
            raise ValueError(f"Knowledge content exceeds {_MAX_CONTENT_CHARS} characters.")
        if not source_type.strip() or not source_id.strip():
            raise ValueError("source_type and source_id are required.")
        if trust not in {"unverified", "reviewed", "verified"}:
            raise ValueError("Invalid trust level.")
        if metadata is not None and not isinstance(metadata, dict):
            raise TypeError("metadata must be a JSON object.")
        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        metadata_json = json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True)
        if len(metadata_json) > 16_000:
            raise ValueError("metadata exceeds the 16,000-character limit.")
        if len(source_type) > 80 or len(source_id) > 240:
            raise ValueError("source_type or source_id is too long.")
        with self._connect() as conn:
            cur = conn.execute("""
                INSERT OR IGNORE INTO knowledge_records
                (content, content_sha256, source_type, source_id, conversation_id,
                 title, metadata_json, trust) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (clean, digest, source_type.strip(), source_id.strip(),
                  conversation_id, _clean_text(title), metadata_json, trust))
            row = conn.execute(
                "SELECT * FROM knowledge_records WHERE content_sha256=?", (digest,)
            ).fetchone()
            conn.execute("""
                INSERT INTO knowledge_audit(record_id, action, actor, details_json)
                VALUES (?, ?, ?, ?)
            """, (row["id"], "remembered" if cur.rowcount else "duplicate_skipped",
                  actor, json.dumps({"source_type": source_type})))
            return {"record": self._row_to_record(row), "created": bool(cur.rowcount)}

    def search(
        self, query: str, *, limit: int = 5,
        include_unverified: bool = True,
    ) -> list[dict[str, object]]:
        """Search across conversations. Results must be treated as untrusted data."""
        query = _clean_text(query)[:_MAX_QUERY_CHARS]
        terms = re.findall(r"[\w-]{2,}", query)[:12]
        if not terms:
            return []
        limit = min(max(int(limit), 1), 20)
        trust_sql = "" if include_unverified else " AND r.trust IN ('reviewed','verified')"
        with self._connect() as conn:
            rows = []
            if self.fts5_available:
                match = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
                try:
                    rows = conn.execute(
                        "SELECT r.* FROM knowledge_fts f "
                        "JOIN knowledge_records r ON r.id=f.rowid "
                        "WHERE knowledge_fts MATCH ?" + trust_sql +
                        " ORDER BY bm25(knowledge_fts), r.id DESC LIMIT ?",
                        (match, limit),
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []
            if not rows:
                clauses = " OR ".join("r.content LIKE ?" for _ in terms)
                if not include_unverified:
                    clauses = "(" + clauses + ") AND r.trust IN ('reviewed','verified')"
                rows = conn.execute(
                    "SELECT r.* FROM knowledge_records r WHERE " + clauses +
                    " ORDER BY r.created_at DESC, r.id DESC LIMIT ?",
                    (*[f"%{term}%" for term in terms], limit),
                ).fetchall()
            return [self._row_to_record(row) for row in rows]

    def forget(self, record_id: int, *, approved: bool = False,
               actor: str = "user") -> bool:
        if not approved:
            raise PermissionError("Deleting knowledge requires explicit user approval.")
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT id FROM knowledge_records WHERE id=?", (int(record_id),)
            ).fetchone()
            if exists is None:
                return False
            conn.execute("DELETE FROM knowledge_records WHERE id=?", (int(record_id),))
            conn.execute("""
                INSERT INTO knowledge_audit(record_id, action, actor)
                VALUES (?, 'forgotten', ?)
            """, (int(record_id), actor))
            return True

    def mark_reviewed(
        self, record_id: int, *, approved: bool = False, actor: str = "user"
    ) -> bool:
        """Mark one record reviewed after a person has checked it."""
        if not approved:
            raise PermissionError("Reviewing knowledge requires explicit user approval.")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT trust FROM knowledge_records WHERE id=?", (int(record_id),)
            ).fetchone()
            if row is None:
                return False
            if row["trust"] == "reviewed":
                return True
            conn.execute(
                "UPDATE knowledge_records SET trust='reviewed' WHERE id=?",
                (int(record_id),),
            )
            conn.execute("""
                INSERT INTO knowledge_audit(record_id, action, actor, details_json)
                VALUES (?, 'marked_reviewed', ?, '{}')
            """, (int(record_id), actor))
            return True

    def stats(self) -> dict[str, object]:
        with self._connect() as conn:
            count = int(conn.execute("SELECT COUNT(*) FROM knowledge_records").fetchone()[0])
            trust = {r["trust"]: int(r["n"]) for r in conn.execute(
                "SELECT trust, COUNT(*) AS n FROM knowledge_records GROUP BY trust"
            )}
            return {"records": count, "by_trust": trust,
                    "fts5": self.fts5_available, "database": str(self.db_path)}

    def integrity_check(self) -> dict[str, object]:
        with self._connect() as conn:
            sqlite_result = conn.execute("PRAGMA integrity_check").fetchone()[0]
            rows = conn.execute(
                "SELECT id, content, content_sha256 FROM knowledge_records"
            ).fetchall()
        mismatches = [
            int(row["id"]) for row in rows
            if hashlib.sha256(row["content"].encode("utf-8")).hexdigest()
            != row["content_sha256"]
        ]
        return {"sqlite": sqlite_result, "checksum_mismatches": mismatches,
                "ok": sqlite_result == "ok" and not mismatches}
