"""Small, read-only-first command-line interface."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_HOME = Path(os.environ.get("SIFO_HOME", Path.home() / ".local" / "share" / "sifo"))


def ollama_status(url: str) -> dict[str, object]:
    endpoint = url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(endpoint, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return {"available": True, "url": url, "models": [m.get("name") for m in payload.get("models", [])]}
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        return {"available": False, "url": url, "reason": str(exc)}


def initialize(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    db = home / "state.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, workflow TEXT NOT NULL, state TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, metadata_json TEXT NOT NULL DEFAULT '{}'
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(run_id) REFERENCES runs(id)
        )""")
        conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (1)")
    print(f"Initialized SIFO state database: {db}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="sifo", description="Local-first deterministic orchestration")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="show runtime and resource information")
    sub.add_parser("init", help="initialize local SQLite state")
    sub.add_parser("db-check", help="check SQLite integrity")
    ollama = sub.add_parser("ollama", help="inspect existing Ollama without changing it")
    ollama.add_argument("action", choices=["status"])
    ollama.add_argument("--url", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
    model_info = sub.add_parser("model-info", help="inspect an imported SQLite OLMo checkpoint")
    model_info.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo-1b.sqlite3"))
    model_info.add_argument("--model-id", default="olmo-1b")
    model_import = sub.add_parser(
        "model-import-olmo1b", help="import a local pretrained OLMo 1B Safetensors snapshot into SQLite"
    )
    model_import.add_argument("--source-dir", required=True)
    model_import.add_argument("--revision", required=True, help="immutable 40-character HF commit SHA")
    model_import.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo-1b.sqlite3"))
    model_import.add_argument("--model-id", default="olmo-1b")
    model_import.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_import.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)
    args = parser.parse_args()

    if args.command == "init":
        initialize(DEFAULT_HOME)
    elif args.command == "db-check":
        db = DEFAULT_HOME / "state.sqlite3"
        if not db.exists():
            raise SystemExit("Database not initialized; run: sifo init")
        with sqlite3.connect(db) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        print(result)
        raise SystemExit(0 if result == "ok" else 1)
    elif args.command == "ollama":
        result = ollama_status(args.url)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["available"] else 1)
    elif args.command == "model-info":
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMoCheckpoint
        from sifo.storage.model_store import SQLiteModelStore

        checkpoint = SQLiteOLMoCheckpoint(SQLiteModelStore(args.db), args.model_id)
        print(json.dumps({
            "provenance": checkpoint.provenance,
            "num_layers": checkpoint.num_layers,
            "hidden_size": checkpoint.hidden_size,
            "max_context": checkpoint.max_context,
            "layer_tensor_counts": {
                str(index): len(checkpoint.layer_tensors(index))
                for index in range(checkpoint.num_layers)
            },
            "tokenizer_asset_present": True,
            "inference_ready": False,
            "note": "Checkpoint and tokenizer are readable; a validated OLMo execution backend is still required.",
        }, indent=2))
    elif args.command == "model-import-olmo1b":
        from sifo.importers.olmo_safetensors import import_olmo1b_safetensors
        from sifo.storage.model_store import SQLiteModelStore

        store = SQLiteModelStore(args.db, chunk_bytes=args.chunk_bytes)
        result = import_olmo1b_safetensors(
            store, args.source_dir, model_id=args.model_id,
            upstream_revision=args.revision, read_bytes=args.read_bytes,
        )
        print(json.dumps(result, indent=2))
    elif args.command == "doctor":
        import platform
        print(json.dumps({
            "python": platform.python_version(),
            "platform": platform.platform(),
            "home": str(DEFAULT_HOME),
            "ollama": ollama_status(os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")),
            "ollama_mutated": False,
        }, indent=2))


if __name__ == "__main__":
    main()
