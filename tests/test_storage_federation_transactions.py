import pytest

from sifo.storage.federation import SQLiteGitFederation


def test_outbox_can_commit_atomically_with_domain_write(tmp_path):
    federation = SQLiteGitFederation(tmp_path / "registry.sqlite3")
    federation.register_database("tasks", tmp_path / "tasks.sqlite3", owner="scheduler")
    with federation.transaction("tasks", owner="scheduler") as conn:
        conn.execute("CREATE TABLE task_state(task_id TEXT PRIMARY KEY, state TEXT NOT NULL)")

    with federation.transaction("tasks", owner="scheduler") as conn:
        conn.execute("INSERT INTO task_state VALUES('task-1','queued')")
        federation.append_event(
            conn,
            event_type="task.created",
            aggregate_id="task-1",
            payload={"state": "queued"},
            event_id="task-created-1",
        )

    with federation.transaction("tasks", owner="scheduler", readonly=True) as conn:
        assert conn.execute("SELECT state FROM task_state WHERE task_id='task-1'").fetchone()[0] == "queued"
        assert conn.execute("SELECT event_id FROM _sifo_outbox").fetchone()[0] == "task-created-1"

    with pytest.raises(RuntimeError, match="force rollback"):
        with federation.transaction("tasks", owner="scheduler") as conn:
            conn.execute("UPDATE task_state SET state='running' WHERE task_id='task-1'")
            federation.append_event(
                conn,
                event_type="task.started",
                aggregate_id="task-1",
                payload={"state": "running"},
                event_id="task-started-1",
            )
            raise RuntimeError("force rollback")

    with federation.transaction("tasks", owner="scheduler", readonly=True) as conn:
        assert conn.execute("SELECT state FROM task_state WHERE task_id='task-1'").fetchone()[0] == "queued"
        assert conn.execute("SELECT COUNT(*) FROM _sifo_outbox").fetchone()[0] == 1
