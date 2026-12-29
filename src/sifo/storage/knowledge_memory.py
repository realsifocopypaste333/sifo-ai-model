"""Persistent, consent-gated knowledge memory for SIFO.

The memory is separate from model weights, browser chat history, attachment
blobs and orchestration state. Callers must obtain explicit approval before
remembering or deleting data. Retrieved text is always untrusted reference data.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import sqlite3
import unicodedata
from threading import RLock
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

_SCHEMA_VERSION = 3
_MAX_CONTENT_CHARS = 200_000
_MAX_QUERY_CHARS = 2_000
_MAX_METADATA_CHARS = 16_000
_MAX_BATCH_RECORDS = 500
_MAX_TITLE_VOCABULARY = 5_000
_ALLOWED_STORED_TRUST = {"unverified"}
_SEARCHABLE_TRUST = ("reviewed", "verified")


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
    if not isinstance(value, str):
        raise TypeError("text values must be strings")
    value = unicodedata.normalize("NFKC", value).replace("\x00", "")
    value = re.sub(r"[\t\r\f\v ]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _required_identifier(value: str, name: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    value = value.strip()
    if not value:
        raise ValueError(f"{name} is required")
    if len(value) > maximum:
        raise ValueError(f"{name} exceeds the {maximum}-character limit")
    return value


class SQLiteKnowledgeMemory:
    """SQLite/FTS5-backed local knowledge store with explicit user consent."""

    def __init__(self, db_path: str | Path, *, timeout: float = 10.0) -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.timeout = max(0.1, float(timeout))
        self.fts5_available = False
        self._title_terms_lock = RLock()
        self._title_terms_cache: dict[bool, tuple[int, frozenset[str], tuple[str, ...]]] = {}
        self._initialize()
        # Knowledge can contain private conversation and document text. Restrict
        # the database file on POSIX without changing permissions on an existing
        # parent directory selected by the user.
        if os.name == "posix":
            try:
                self.db_path.chmod(0o600)
            except OSError:
                pass

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=self.timeout)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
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
                CREATE INDEX IF NOT EXISTS idx_knowledge_title
                    ON knowledge_records(title);
                CREATE INDEX IF NOT EXISTS idx_knowledge_trust_title
                    ON knowledge_records(trust, title);
                CREATE TABLE IF NOT EXISTS knowledge_meta (
                    key TEXT PRIMARY KEY,
                    value INTEGER NOT NULL
                );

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
                CREATE INDEX IF NOT EXISTS idx_knowledge_audit_record
                    ON knowledge_audit(record_id, id);
                CREATE TABLE IF NOT EXISTS knowledge_schema (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.execute(
                "INSERT OR IGNORE INTO knowledge_schema(version) VALUES (1)"
            )
            conn.execute(
                "INSERT OR IGNORE INTO knowledge_meta(key,value) VALUES('title_terms_revision',1)"
            )
            conn.executescript("""
                CREATE TRIGGER IF NOT EXISTS knowledge_title_revision_ai
                AFTER INSERT ON knowledge_records BEGIN
                    UPDATE knowledge_meta SET value=value+1 WHERE key='title_terms_revision';
                END;
                CREATE TRIGGER IF NOT EXISTS knowledge_title_revision_ad
                AFTER DELETE ON knowledge_records BEGIN
                    UPDATE knowledge_meta SET value=value+1 WHERE key='title_terms_revision';
                END;
                CREATE TRIGGER IF NOT EXISTS knowledge_title_revision_au
                AFTER UPDATE OF title,trust ON knowledge_records
                WHEN OLD.title IS NOT NEW.title OR OLD.trust IS NOT NEW.trust
                BEGIN
                    UPDATE knowledge_meta SET value=value+1 WHERE key='title_terms_revision';
                END;
            """)
            fts_preexisting = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_fts'"
            ).fetchone() is not None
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
                applied = int(conn.execute(
                    "SELECT COALESCE(MAX(version), 1) FROM knowledge_schema"
                ).fetchone()[0])
                # Version 2 repairs the external-content FTS index once after
                # upgrading. A newly created FTS table must also be populated.
                if not fts_preexisting or applied < _SCHEMA_VERSION:
                    conn.execute("INSERT INTO knowledge_fts(knowledge_fts) VALUES ('rebuild')")
                conn.execute(
                    "INSERT OR IGNORE INTO knowledge_schema(version) VALUES (?)",
                    (_SCHEMA_VERSION,),
                )
            except sqlite3.OperationalError:
                # FTS5 is optional. The LIKE fallback remains fully functional.
                self.fts5_available = False
                conn.execute(
                    "INSERT OR IGNORE INTO knowledge_schema(version) VALUES (?)",
                    (_SCHEMA_VERSION,),
                )

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> dict[str, object]:
        return asdict(KnowledgeRecord(
            id=int(row["id"]),
            content=row["content"],
            source_type=row["source_type"],
            source_id=row["source_id"],
            conversation_id=row["conversation_id"],
            title=row["title"],
            created_at=row["created_at"],
            metadata=json.loads(row["metadata_json"]),
            trust=row["trust"],
        ))

    @staticmethod
    def _validate_item(item: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(item, Mapping):
            raise TypeError("each knowledge batch item must be an object")
        content = _clean_text(item.get("content"))
        if not content:
            raise ValueError("Knowledge content must not be empty")
        if len(content) > _MAX_CONTENT_CHARS:
            raise ValueError(f"Knowledge content exceeds {_MAX_CONTENT_CHARS} characters")
        source_type = _required_identifier(item.get("source_type"), "source_type", 80)
        source_id = _required_identifier(item.get("source_id"), "source_id", 240)
        conversation_id = item.get("conversation_id")
        if conversation_id is not None:
            conversation_id = _required_identifier(conversation_id, "conversation_id", 128)
        title_value = item.get("title", "")
        if not isinstance(title_value, str):
            raise TypeError("title must be a string")
        title = _clean_text(title_value)
        if len(title) > 400:
            title = title[:400]
        trust = item.get("trust", "unverified")
        if trust not in _ALLOWED_STORED_TRUST:
            raise ValueError(
                "New knowledge must be unverified; review and verification are separate operations"
            )
        metadata = item.get("metadata")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise TypeError("metadata must be a JSON object")
        try:
            metadata_json = json.dumps(
                metadata, ensure_ascii=False, sort_keys=True, allow_nan=False
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("metadata must contain only finite JSON-compatible values") from exc
        if len(metadata_json) > _MAX_METADATA_CHARS:
            raise ValueError(f"metadata exceeds the {_MAX_METADATA_CHARS}-character limit")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return {
            "content": content,
            "source_type": source_type,
            "source_id": source_id,
            "conversation_id": conversation_id,
            "title": title,
            "metadata_json": metadata_json,
            "trust": "unverified",
            "digest": digest,
        }

    def remember(
        self, content: str, *, source_type: str, source_id: str,
        conversation_id: str | None = None, title: str = "",
        metadata: dict[str, object] | None = None, trust: str = "unverified",
        approved: bool = False, actor: str = "user",
    ) -> dict[str, object]:
        """Persist one approved item; new records always start unverified."""
        results = self.remember_many([{
            "content": content,
            "source_type": source_type,
            "source_id": source_id,
            "conversation_id": conversation_id,
            "title": title,
            "metadata": metadata,
            "trust": trust,
        }], approved=approved, actor=actor)
        return results[0]

    def remember_many(
        self, items: Iterable[Mapping[str, Any]], *,
        approved: bool = False, actor: str = "user",
    ) -> list[dict[str, object]]:
        """Validate first, then write every record and audit event atomically."""
        if approved is not True:
            raise PermissionError("Knowledge storage requires explicit user approval")
        actor = _required_identifier(actor, "actor", 120)
        if isinstance(items, (str, bytes, Mapping)):
            raise TypeError("items must be an iterable of knowledge objects")
        prepared: list[dict[str, Any]] = []
        for item in items:
            if len(prepared) >= _MAX_BATCH_RECORDS:
                raise ValueError(f"A batch may contain at most {_MAX_BATCH_RECORDS} records")
            prepared.append(self._validate_item(item))
        if not prepared:
            raise ValueError("At least one knowledge record is required")

        results: list[dict[str, object]] = []
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for item in prepared:
                cur = conn.execute("""
                    INSERT OR IGNORE INTO knowledge_records
                    (content, content_sha256, source_type, source_id, conversation_id,
                     title, metadata_json, trust)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'unverified')
                """, (
                    item["content"], item["digest"], item["source_type"],
                    item["source_id"], item["conversation_id"], item["title"],
                    item["metadata_json"],
                ))
                row = conn.execute(
                    "SELECT * FROM knowledge_records WHERE content_sha256=?",
                    (item["digest"],),
                ).fetchone()
                if row is None:
                    raise sqlite3.DatabaseError("Inserted knowledge record could not be read back")
                created = cur.rowcount == 1
                audit_details = json.dumps({
                    "source_type": item["source_type"],
                    "source_id": item["source_id"],
                    "conversation_id": item["conversation_id"],
                    "content_sha256": item["digest"],
                }, ensure_ascii=False, sort_keys=True)
                conn.execute("""
                    INSERT INTO knowledge_audit(record_id, action, actor, details_json)
                    VALUES (?, ?, ?, ?)
                """, (
                    row["id"], "remembered" if created else "duplicate_skipped",
                    actor, audit_details,
                ))
                results.append({
                    "record": self._row_to_record(row),
                    "created": created,
                })
        return results

    def _title_vocabulary(
        self, conn: sqlite3.Connection, *, include_unverified: bool
    ) -> tuple[frozenset[str], tuple[str, ...]]:
        """Return cached title tokens, invalidated transactionally by record/trust changes."""
        revision_row = conn.execute(
            "SELECT value FROM knowledge_meta WHERE key='title_terms_revision'"
        ).fetchone()
        revision = int(revision_row["value"]) if revision_row is not None else 0
        with self._title_terms_lock:
            cached = self._title_terms_cache.get(include_unverified)
            if cached is not None and cached[0] == revision:
                return cached[1], cached[2]

            trust_sql = "" if include_unverified else " AND trust IN ('reviewed','verified')"
            title_rows = conn.execute(
                "SELECT DISTINCT title FROM knowledge_records "
                "WHERE title <> ''" + trust_sql + " ORDER BY title LIMIT ?",
                (_MAX_TITLE_VOCABULARY,),
            ).fetchall()
            tokens = {
                token.casefold()
                for row in title_rows
                for token in re.findall(r"[\w-]{4,}", str(row["title"]), flags=re.UNICODE)
            }
            token_set = frozenset(tokens)
            vocabulary = tuple(sorted(token_set))
            self._title_terms_cache[include_unverified] = (
                revision, token_set, vocabulary
            )
            return token_set, vocabulary

    def search(
        self, query: str, *, limit: int = 5,
        include_unverified: bool = True,
    ) -> list[dict[str, object]]:
        """Search across conversations; return only untrusted reference material."""
        query = _clean_text(query)[:_MAX_QUERY_CHARS]
        terms = list(dict.fromkeys(re.findall(r"[\w-]{2,}", query, flags=re.UNICODE)))[:12]
        if not terms:
            return []
        limit = min(max(int(limit), 1), 20)
        trust_sql = "" if include_unverified else " AND r.trust IN ('reviewed','verified')"
        with self._connect() as conn:
            # Saved-source titles provide a compact vocabulary for correcting
            # obvious typing errors in named entities. This is deliberately
            # conservative: only add a close title-token match when the query
            # token itself is absent, and never fuzzy-match short/common words.
            title_terms, title_vocabulary = self._title_vocabulary(
                conn, include_unverified=include_unverified
            )
            aliases: dict[str, str] = {}
            for term in terms:
                folded = term.casefold()
                if len(folded) < 5 or folded in title_terms:
                    continue
                # Short named-entity tokens need a slightly lower threshold to
                # tolerate one-character substitutions (for example linux -> linus).
                # Longer tokens retain the stricter threshold to avoid noisy matches.
                cutoff = 0.78 if len(folded) <= 6 else 0.84
                matches = difflib.get_close_matches(folded, title_vocabulary, n=1, cutoff=cutoff)
                if matches:
                    aliases[folded] = matches[0]
            search_terms = list(dict.fromkeys([*terms, *aliases.values()]))[:24]
            patterns = [f"%{term}%" for term in search_terms]
            rows: list[sqlite3.Row] = []
            if self.fts5_available:
                match = " OR ".join('"' + term.replace('"', '""') + '"' for term in search_terms)
                try:
                    rows = conn.execute(
                        "SELECT r.*, bm25(knowledge_fts) AS _rank "
                        "FROM knowledge_fts f "
                        "JOIN knowledge_records r ON r.id=f.rowid "
                        "WHERE knowledge_fts MATCH ?" + trust_sql +
                        " ORDER BY _rank, r.id DESC LIMIT ?",
                        (match, min(200, limit * 10)),
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []
            if not rows:
                clauses = " OR ".join(
                    "(r.content LIKE ? OR r.title LIKE ?)" for _ in search_terms
                )
                if not include_unverified:
                    clauses = "(" + clauses + ") AND r.trust IN ('reviewed','verified')"
                params: list[Any] = []
                for pattern in patterns:
                    params.extend((pattern, pattern))
                params.append(min(200, limit * 10))
                rows = conn.execute(
                    "SELECT r.*, 0.0 AS _rank FROM knowledge_records r WHERE " +
                    clauses + " ORDER BY r.created_at DESC, r.id DESC LIMIT ?",
                    params,
                ).fetchall()

            # FTS5 OR matching favours recall. Rank by original query coverage
            # (allowing only the conservative title-derived aliases above),
            # then by BM25, then recency.
            def score(row: sqlite3.Row) -> tuple[float, float, int]:
                haystack_tokens = set(re.findall(
                    r"[\w-]{2,}", (row["title"] + " " + row["content"]).casefold(),
                    flags=re.UNICODE,
                ))
                matched = sum(
                    1 for term in terms
                    if term.casefold() in haystack_tokens
                    or aliases.get(term.casefold(), "") in haystack_tokens
                )
                coverage = matched / len(terms)
                return (-coverage, float(row["_rank"]), -int(row["id"]))

            rows.sort(key=score)
            return [self._row_to_record(row) for row in rows[:limit]]

    def forget(
        self, record_id: int, *, approved: bool = False, actor: str = "user",
    ) -> bool:
        if approved is not True:
            raise PermissionError("Deleting knowledge requires explicit user approval")
        if isinstance(record_id, bool) or not isinstance(record_id, int) or record_id < 1:
            raise ValueError("record_id must be a positive integer")
        actor = _required_identifier(actor, "actor", 120)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT id, source_type, source_id FROM knowledge_records WHERE id=?",
                (record_id,),
            ).fetchone()
            if row is None:
                return False
            conn.execute("DELETE FROM knowledge_records WHERE id=?", (record_id,))
            conn.execute("""
                INSERT INTO knowledge_audit(record_id, action, actor, details_json)
                VALUES (?, 'forgotten', ?, ?)
            """, (
                record_id, actor,
                json.dumps({"source_type": row["source_type"], "source_id": row["source_id"]}),
            ))
            return True

    def mark_reviewed(
        self, record_id: int, *, approved: bool = False, actor: str = "user",
    ) -> bool:
        """Mark one record reviewed; never downgrade an existing verified record."""
        if approved is not True:
            raise PermissionError("Reviewing knowledge requires explicit user approval")
        if isinstance(record_id, bool) or not isinstance(record_id, int) or record_id < 1:
            raise ValueError("record_id must be a positive integer")
        actor = _required_identifier(actor, "actor", 120)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT trust FROM knowledge_records WHERE id=?", (record_id,)
            ).fetchone()
            if row is None:
                return False
            if row["trust"] in {"reviewed", "verified"}:
                return True
            conn.execute(
                "UPDATE knowledge_records SET trust='reviewed' WHERE id=?",
                (record_id,),
            )
            conn.execute("""
                INSERT INTO knowledge_audit(record_id, action, actor, details_json)
                VALUES (?, 'marked_reviewed', ?, '{}')
            """, (record_id, actor))
            return True

    def rebuild_fts_index(self) -> bool:
        """Rebuild the optional external-content FTS index from source records."""
        if not self.fts5_available:
            return False
        with self._connect() as conn:
            conn.execute("INSERT INTO knowledge_fts(knowledge_fts) VALUES ('rebuild')")
        return True

    def stats(self) -> dict[str, object]:
        """Return safe operational counts; never disclose the database filesystem path."""
        with self._connect() as conn:
            count = int(conn.execute(
                "SELECT COUNT(*) FROM knowledge_records"
            ).fetchone()[0])
            trust = {row["trust"]: int(row["n"]) for row in conn.execute(
                "SELECT trust, COUNT(*) AS n FROM knowledge_records GROUP BY trust"
            )}
            return {
                "records": count,
                "by_trust": trust,
                "fts5": self.fts5_available,
                "schema_version": _SCHEMA_VERSION,
            }

    def integrity_check(self) -> dict[str, object]:
        with self._connect() as conn:
            sqlite_result = conn.execute("PRAGMA integrity_check").fetchone()[0]
            mismatches: list[int] = []
            for row in conn.execute(
                "SELECT id, content, content_sha256 FROM knowledge_records"
            ):
                digest = hashlib.sha256(row["content"].encode("utf-8")).hexdigest()
                if digest != row["content_sha256"]:
                    mismatches.append(int(row["id"]))
            fts_result: str | None = None
            fts_error: str | None = None
            if self.fts5_available:
                try:
                    conn.execute(
                        "INSERT INTO knowledge_fts(knowledge_fts, rank) "
                        "VALUES ('integrity-check', 1)"
                    )
                    fts_result = "ok"
                except sqlite3.Error as exc:
                    fts_result = "error"
                    fts_error = exc.__class__.__name__
        ok = sqlite_result == "ok" and not mismatches and fts_result != "error"
        return {
            "sqlite": sqlite_result,
            "fts5": fts_result if self.fts5_available else "unavailable",
            "fts5_error": fts_error,
            "checksum_mismatches": mismatches,
            "ok": ok,
        }
