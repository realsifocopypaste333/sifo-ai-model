import sqlite3

import pytest

from sifo.storage.federation import FederationError, SQLiteGitFederation


def test_registers_multiple_owned_sqlite_databases(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    first = federation.register_database(
        "orchestration", tmp_path / "orchestration.sqlite3", owner="orchestrator"
    )
    second = federation.register_database(
        "models", tmp_path / "models.sqlite3", owner="model-store"
    )

    assert first["alias"] == "orchestration"
    assert second["alias"] == "models"
    assert [item["alias"] for item in federation.list_databases()] == [
        "models", "orchestration"
    ]


def test_database_owner_is_enforced(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("tasks", tmp_path / "tasks.sqlite3", owner="scheduler")

    with pytest.raises(FederationError, match="owned by"):
        federation.connect("tasks", owner="model-store")

    with federation.connect("tasks", owner="scheduler", readonly=False) as conn:
        conn.execute("CREATE TABLE task_data(value TEXT)")
        conn.execute("INSERT INTO task_data VALUES('safe')")

    with federation.connect("tasks", owner="scheduler") as conn:
        assert conn.execute("SELECT value FROM task_data").fetchone()[0] == "safe"


def test_readonly_connection_rejects_writes(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("events", tmp_path / "events.sqlite3", owner="events")

    with federation.connect("events", owner="events") as conn:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE forbidden(value TEXT)")


def test_outbox_relay_is_idempotent_and_acknowledgeable(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("orchestrator", tmp_path / "orchestrator.sqlite3", owner="core")
    federation.register_database("storage", tmp_path / "storage.sqlite3", owner="storage")

    event_id = federation.publish_event(
        "orchestrator",
        owner="core",
        event_type="model.chunk.ready",
        aggregate_id="model-a:layer-0",
        payload={"chunk": 7, "sha256": "abc123"},
        event_id="event-1",
    )

    assert event_id == "event-1"
    assert federation.relay_events(
        "orchestrator", "storage", source_owner="core", target_owner="storage"
    ) == 1
    assert federation.relay_events(
        "orchestrator", "storage", source_owner="core", target_owner="storage"
    ) == 0

    pending = federation.pending_events("storage", owner="storage")
    assert len(pending) == 1
    assert pending[0]["event_id"] == "event-1"
    assert pending[0]["payload"] == {"chunk": 7, "sha256": "abc123"}
    assert federation.acknowledge_event("storage", "event-1", owner="storage")
    assert not federation.acknowledge_event("storage", "event-1", owner="storage")
    assert federation.pending_events("storage", owner="storage") == []


def test_event_id_cannot_be_reused_for_different_content(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("tasks", tmp_path / "tasks.sqlite3", owner="core")
    federation.publish_event(
        "tasks", owner="core", event_type="task.created",
        aggregate_id="task-1", payload={"state": "queued"}, event_id="fixed-id",
    )

    with pytest.raises(FederationError, match="different content"):
        federation.publish_event(
            "tasks", owner="core", event_type="task.created",
            aggregate_id="task-1", payload={"state": "running"}, event_id="fixed-id",
        )


def test_registry_rejects_alias_or_path_rebinding(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("models", tmp_path / "models.sqlite3", owner="model-store")

    with pytest.raises(FederationError, match="already registered differently"):
        federation.register_database(
            "models", tmp_path / "other.sqlite3", owner="model-store"
        )
    with pytest.raises(FederationError, match="already registered"):
        federation.register_database(
            "other", tmp_path / "models.sqlite3", owner="model-store"
        )


def test_payload_size_is_bounded(tmp_path):
    federation = SQLiteGitFederation(
        tmp_path / "registry.sqlite3", max_event_bytes=256
    )
    federation.register_database("events", tmp_path / "events.sqlite3", owner="events")

    with pytest.raises(FederationError, match="size limit"):
        federation.publish_event(
            "events", owner="events", event_type="payload.large",
            aggregate_id="large", payload={"data": "x" * 300},
        )



def test_relay_rejects_conflicting_target_event_id_without_acknowledging_source(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("source", tmp_path / "source.sqlite3", owner="source-owner")
    federation.register_database("target", tmp_path / "target.sqlite3", owner="target-owner")
    federation.publish_event(
        "source", owner="source-owner", event_type="task.updated",
        aggregate_id="task-9", payload={"state": "ready"}, event_id="shared-id",
    )

    with federation.transaction("target", owner="target-owner") as conn:
        conn.execute(
            """INSERT INTO _sifo_inbox
               (event_id,source_alias,event_type,aggregate_id,payload_json)
               VALUES(?,?,?,?,?)""",
            ("shared-id", "other-source", "task.updated", "task-9", '{"state":"old"}'),
        )

    with pytest.raises(FederationError, match="target inbox with different content"):
        federation.relay_events(
            "source", "target",
            source_owner="source-owner", target_owner="target-owner",
        )

    with federation.transaction("source", owner="source-owner", readonly=True) as conn:
        delivered_at = conn.execute(
            "SELECT delivered_at FROM _sifo_outbox WHERE event_id='shared-id'"
        ).fetchone()[0]
    assert delivered_at is None
