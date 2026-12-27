"""Local multi-database SQLite-Git federation primitives for SIFO.

Each SQLite file has one logical owner. Cross-database delivery uses a
transactional outbox/inbox and idempotent event IDs; it deliberately does not
pretend that independent SQLite files share one ACID transaction.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
_ALIAS_RE = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")
_EVENT_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,95}$")


class FederationError(RuntimeError):
    """Raised for invalid federation metadata, ownership, or event operations."""


class SQLiteGitFederation:
    """Registry and durable event relay for several independently owned SQLite DBs.

    The registry is intentionally small. Model tensors remain in the existing
    chunk store; do not create one database per tensor or tiny task.
    """

    def __init__(
        self,
        registry_path: str | Path,
        *,
        timeout: float = 5.0,
        max_event_bytes: int = 64 * 1024,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if max_event_bytes < 256:
            raise ValueError("max_event_bytes must be at least 256")
        self.registry_path = Path(registry_path).expanduser().resolve()
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.max_event_bytes = max_event_bytes
        with self._session_path(self.registry_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS federation_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS federation_databases (
                    alias TEXT PRIMARY KEY,
                    path TEXT NOT NULL UNIQUE,
                    owner TEXT NOT NULL,
                    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            row = conn.execute(
                "SELECT value FROM federation_meta WHERE key='schema_version'"
            ).fetchone()
            if row is not None and row[0] != str(SCHEMA_VERSION):
                raise FederationError(
                    f"unsupported federation schema version {row[0]!r}"
                )
            conn.execute(
                "INSERT OR IGNORE INTO federation_meta(key, value) VALUES(?, ?)",
                ("schema_version", str(SCHEMA_VERSION)),
            )

    def _connect_path(self, path: Path, *, readonly: bool = False) -> sqlite3.Connection:
        if readonly:
            if not path.is_file():
                raise FederationError(f"database does not exist: {path}")
            uri = path.as_uri() + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=self.timeout)
            conn.execute("PRAGMA query_only=ON")
        else:
            conn = sqlite3.connect(path, timeout=self.timeout)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
        return conn

    @contextmanager
    def _session_path(self, path: Path, *, readonly: bool = False):
        """Close every connection and commit only successful writable sessions."""
        conn = self._connect_path(path, readonly=readonly)
        try:
            yield conn
            if not readonly:
                conn.commit()
        except BaseException:
            if not readonly:
                conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def _session(self, alias: str, *, owner: str, readonly: bool = False):
        path = self._resolve(alias, owner)
        if not path.is_file():
            raise FederationError(f"registered database is missing: {path}")
        with self._session_path(path, readonly=readonly) as conn:
            yield conn

    @staticmethod
    def _validate_identity(alias: str, owner: str) -> None:
        if not isinstance(alias, str) or not _ALIAS_RE.fullmatch(alias):
            raise ValueError("alias must match [a-z][a-z0-9_-]{0,47}")
        if not isinstance(owner, str) or not owner.strip() or len(owner) > 128:
            raise ValueError("owner must contain 1..128 characters")

    def register_database(
        self, alias: str, path: str | Path, *, owner: str
    ) -> dict[str, str]:
        """Register a local SQLite file and initialize namespaced relay tables."""
        self._validate_identity(alias, owner)
        resolved = Path(path).expanduser().resolve()
        if resolved == self.registry_path:
            raise FederationError("the registry database cannot register itself")
        resolved.parent.mkdir(parents=True, exist_ok=True)

        # Preflight ownership before any writable connection or DDL.
        if resolved.is_file() and resolved.stat().st_size:
            try:
                with self._session_path(resolved, readonly=True) as conn:
                    tables = {
                        row["name"]
                        for row in conn.execute(
                            "SELECT name FROM sqlite_master WHERE type='table'"
                        )
                    }
                    if "_sifo_federation_meta" in tables:
                        meta = dict(conn.execute(
                            "SELECT key, value FROM _sifo_federation_meta"
                        ).fetchall())
                        version = meta.get("schema_version")
                        if version != str(SCHEMA_VERSION):
                            raise FederationError(
                                f"unsupported database schema version {version!r}"
                            )
                        existing_owner = meta.get("owner")
                        if existing_owner and existing_owner != owner:
                            raise FederationError(
                                f"database is owned by {existing_owner!r}, not {owner!r}"
                            )
            except sqlite3.DatabaseError as exc:
                raise FederationError(f"cannot inspect database {resolved}: {exc}") from exc

        try:
            with self._session_path(resolved) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS _sifo_federation_meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS _sifo_outbox (
                        event_id TEXT PRIMARY KEY,
                        event_type TEXT NOT NULL,
                        aggregate_id TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        delivered_at TEXT
                    );
                    CREATE INDEX IF NOT EXISTS _sifo_outbox_pending
                        ON _sifo_outbox(delivered_at, created_at);
                    CREATE TABLE IF NOT EXISTS _sifo_inbox (
                        event_id TEXT PRIMARY KEY,
                        source_alias TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        aggregate_id TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        processed_at TEXT
                    );
                    CREATE INDEX IF NOT EXISTS _sifo_inbox_pending
                        ON _sifo_inbox(processed_at, received_at);
                    """
                )
                conn.execute(
                    "INSERT OR IGNORE INTO _sifo_federation_meta(key,value) VALUES('schema_version',?)",
                    (str(SCHEMA_VERSION),),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO _sifo_federation_meta(key,value) VALUES('owner',?)",
                    (owner,),
                )
                actual_owner = conn.execute(
                    "SELECT value FROM _sifo_federation_meta WHERE key='owner'"
                ).fetchone()[0]
                if actual_owner != owner:
                    raise FederationError(
                        f"database is owned by {actual_owner!r}, not {owner!r}"
                    )
        except sqlite3.DatabaseError as exc:
            raise FederationError(f"cannot initialize database {resolved}: {exc}") from exc

        try:
            with self._session_path(self.registry_path) as conn:
                conn.execute(
                    """INSERT INTO federation_databases(alias,path,owner)
                       VALUES(?,?,?)
                       ON CONFLICT(alias) DO UPDATE SET path=excluded.path, owner=excluded.owner
                       WHERE federation_databases.path=excluded.path
                         AND federation_databases.owner=excluded.owner""",
                    (alias, str(resolved), owner),
                )
                row = conn.execute(
                    "SELECT alias,path,owner FROM federation_databases WHERE alias=?",
                    (alias,),
                ).fetchone()
                if row is None or row["path"] != str(resolved) or row["owner"] != owner:
                    raise FederationError(
                        f"alias {alias!r} or database path is already registered differently"
                    )
                return dict(row)
        except sqlite3.IntegrityError as exc:
            raise FederationError(f"database path is already registered: {resolved}") from exc

    def list_databases(self) -> list[dict[str, str]]:
        with self._session_path(self.registry_path, readonly=True) as conn:
            rows = conn.execute(
                "SELECT alias,path,owner FROM federation_databases ORDER BY alias"
            ).fetchall()
            return [dict(row) for row in rows]

    def _resolve(self, alias: str, owner: str) -> Path:
        self._validate_identity(alias, owner)
        with self._session_path(self.registry_path, readonly=True) as conn:
            row = conn.execute(
                "SELECT path,owner FROM federation_databases WHERE alias=?",
                (alias,),
            ).fetchone()
        if row is None:
            raise FederationError(f"unknown database alias: {alias}")
        if row["owner"] != owner:
            raise FederationError(
                f"database {alias!r} is owned by {row['owner']!r}, not {owner!r}"
            )
        path = Path(row["path"])
        if not path.is_file():
            raise FederationError(f"registered database is missing: {path}")
        try:
            with self._session_path(path, readonly=True) as database:
                tables = {
                    item["name"]
                    for item in database.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                if "_sifo_federation_meta" not in tables:
                    raise FederationError(f"registered database lost federation metadata: {alias}")
                metadata = dict(database.execute(
                    "SELECT key,value FROM _sifo_federation_meta"
                ).fetchall())
                if metadata.get("schema_version") != str(SCHEMA_VERSION):
                    raise FederationError(f"registered database schema changed: {alias}")
                if metadata.get("owner") != owner:
                    raise FederationError(f"registered database owner changed: {alias}")
        except sqlite3.DatabaseError as exc:
            raise FederationError(f"cannot validate registered database {alias}: {exc}") from exc
        return path

    def connect(
        self, alias: str, *, owner: str, readonly: bool = True
    ) -> sqlite3.Connection:
        """Open a registered database; caller is responsible for closing it."""
        path = self._resolve(alias, owner)
        if not path.is_file():
            raise FederationError(f"registered database is missing: {path}")
        return self._connect_path(path, readonly=readonly)

    @contextmanager
    def transaction(self, alias: str, *, owner: str, readonly: bool = False):
        """Open a short owner-checked unit of work with automatic commit/rollback."""
        with self._session(alias, owner=owner, readonly=readonly) as conn:
            yield conn

    def append_event(
        self,
        conn: sqlite3.Connection,
        *,
        event_type: str,
        aggregate_id: str,
        payload: dict[str, Any],
        event_id: str | None = None,
    ) -> str:
        """Append to an existing owner transaction for a true transactional outbox."""
        if not isinstance(event_type, str) or not _EVENT_RE.fullmatch(event_type):
            raise ValueError("invalid event_type")
        if not isinstance(aggregate_id, str) or not aggregate_id or len(aggregate_id) > 256:
            raise ValueError("aggregate_id must contain 1..256 characters")
        if not isinstance(payload, dict):
            raise TypeError("payload must be a JSON object")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        if len(encoded.encode("utf-8")) > self.max_event_bytes:
            raise FederationError("event payload exceeds configured size limit")
        identifier = event_id or str(uuid.uuid4())
        if not isinstance(identifier, str) or not identifier or len(identifier) > 128:
            raise ValueError("event_id must contain 1..128 characters")
        conn.execute(
            """INSERT INTO _sifo_outbox
               (event_id,event_type,aggregate_id,payload_json)
               VALUES(?,?,?,?)
               ON CONFLICT(event_id) DO NOTHING""",
            (identifier, event_type, aggregate_id, encoded),
        )
        existing = conn.execute(
            "SELECT event_type,aggregate_id,payload_json FROM _sifo_outbox WHERE event_id=?",
            (identifier,),
        ).fetchone()
        if tuple(existing) != (event_type, aggregate_id, encoded):
            raise FederationError("event_id already exists with different content")
        return identifier

    def publish_event(
        self,
        source_alias: str,
        *,
        owner: str,
        event_type: str,
        aggregate_id: str,
        payload: dict[str, Any],
        event_id: str | None = None,
    ) -> str:
        """Append a standalone event; use append_event inside domain transactions."""
        with self.transaction(source_alias, owner=owner) as conn:
            return self.append_event(
                conn,
                event_type=event_type,
                aggregate_id=aggregate_id,
                payload=payload,
                event_id=event_id,
            )

    def relay_events(
        self,
        source_alias: str,
        target_alias: str,
        *,
        source_owner: str,
        target_owner: str,
        limit: int = 100,
    ) -> int:
        """Deliver source outbox rows to target inbox with at-least-once semantics.

        Target inbox deduplicates event IDs. If the process crashes after target
        commit but before source acknowledgement, retrying is safe.
        """
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self._session(source_alias, owner=source_owner, readonly=True) as source:
            rows = source.execute(
                """SELECT event_id,event_type,aggregate_id,payload_json
                   FROM _sifo_outbox WHERE delivered_at IS NULL
                   ORDER BY created_at,event_id LIMIT ?""",
                (limit,),
            ).fetchall()
        if not rows:
            return 0

        delivered_ids = []
        with self._session(target_alias, owner=target_owner, readonly=False) as target:
            target.execute("BEGIN IMMEDIATE")
            for row in rows:
                target.execute(
                    """INSERT INTO _sifo_inbox
                       (event_id,source_alias,event_type,aggregate_id,payload_json)
                       VALUES(?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING""",
                    (row["event_id"], source_alias, row["event_type"],
                     row["aggregate_id"], row["payload_json"]),
                )
                existing = target.execute(
                    """SELECT source_alias,event_type,aggregate_id,payload_json
                       FROM _sifo_inbox WHERE event_id=?""",
                    (row["event_id"],),
                ).fetchone()
                expected = (
                    source_alias, row["event_type"], row["aggregate_id"],
                    row["payload_json"],
                )
                if tuple(existing) != expected:
                    raise FederationError(
                        f"event_id {row['event_id']!r} already exists in target "
                        "inbox with different content"
                    )
                delivered_ids.append(row["event_id"])

        # Acknowledge only after the target transaction commits.
        with self._session(source_alias, owner=source_owner, readonly=False) as source:
            source.execute("BEGIN IMMEDIATE")
            source.executemany(
                "UPDATE _sifo_outbox SET delivered_at=CURRENT_TIMESTAMP "
                "WHERE event_id=? AND delivered_at IS NULL",
                [(event_id,) for event_id in delivered_ids],
            )
        return len(delivered_ids)

    def pending_events(
        self, alias: str, *, owner: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self._session(alias, owner=owner, readonly=True) as conn:
            rows = conn.execute(
                """SELECT event_id,source_alias,event_type,aggregate_id,payload_json,received_at
                   FROM _sifo_inbox WHERE processed_at IS NULL
                   ORDER BY received_at,event_id LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {**dict(row), "payload": json.loads(row["payload_json"])}
            for row in rows
        ]

    def acknowledge_event(
        self, alias: str, event_id: str, *, owner: str
    ) -> bool:
        if not isinstance(event_id, str) or not event_id:
            raise ValueError("event_id is required")
        with self._session(alias, owner=owner, readonly=False) as conn:
            cursor = conn.execute(
                """UPDATE _sifo_inbox SET processed_at=CURRENT_TIMESTAMP
                   WHERE event_id=? AND processed_at IS NULL""",
                (event_id,),
            )
            return cursor.rowcount == 1
