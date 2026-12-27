import sqlite3
import subprocess

import pytest

from sifo.orchestration.engine import OrchestrationError, SQLiteGitOrchestrator


def make_repo(path):
    path.mkdir()
    subprocess.run(["git", "-C", str(path), "init"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(path), "config", "user.name", "SIFO Test"], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.email", "sifo-test@example.invalid"], check=True)
    (path / "README.md").write_text("initial\n")
    subprocess.run(["git", "-C", str(path), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-m", "initial"], check=True, capture_output=True)
    return path


def fake_plan(monkeypatch, actions):
    monkeypatch.setattr(
        SQLiteGitOrchestrator,
        "_ollama_plan",
        staticmethod(lambda _request, _model, _url: actions),
    )



def test_repository_inspection_reports_git_metadata(tmp_path):
    repo = make_repo(tmp_path / "repo")
    engine = SQLiteGitOrchestrator(tmp_path / "orchestration.sqlite3")

    report = engine.inspect_repo(repo)

    assert report["path"] == str(repo.resolve())
    assert report["branch"] in {"master", "main"}
    assert len(report["head"]) == 40
    assert "##" in report["status"] or "##" not in report["status"]
    assert "initial" in report["recent_commits"]


def test_empty_model_plan_is_persisted_for_clarification(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo")
    engine = SQLiteGitOrchestrator(tmp_path / "orchestration.sqlite3")
    fake_plan(monkeypatch, [])

    plan = engine.plan(repo, "Do something ambiguous", model="local-test-model")
    assert plan["state"] == "needs_clarification"
    assert plan["actions"] == []
    assert plan["approval_required"] is False
    assert engine.run_info(plan["run_id"])["state"] == "needs_clarification"
    with pytest.raises(OrchestrationError, match="not awaiting approval"):
        engine.approve_and_execute(plan["run_id"])

def test_status_plan_is_persisted_and_executed(tmp_path):
    repo = make_repo(tmp_path / "repo")
    engine = SQLiteGitOrchestrator(tmp_path / "orchestration.sqlite3")

    plan = engine.plan(repo, "cek status repository")
    assert plan["planner"] == "deterministic"
    assert plan["actions"] == [{"action": "status", "args": {}, "approval_required": False}]

    result = engine.approve_and_execute(plan["run_id"])
    assert result["state"] == "succeeded"
    assert "README.md" not in result["results"][0]["result"]["status"] or "clean" in result["results"][0]["result"]["status"]
    assert engine.run_info(plan["run_id"])["state"] == "succeeded"


def test_git_write_is_not_executed_before_explicit_approval(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo")
    engine = SQLiteGitOrchestrator(tmp_path / "orchestration.sqlite3")
    fake_plan(monkeypatch, [{"action": "create_branch", "args": {"name": "feature/sifo-test"}}])

    plan = engine.plan(repo, "create branch feature/sifo-test", model="local-test-model")
    assert plan["approval_required"] is True
    assert subprocess.check_output(
        ["git", "-C", str(repo), "branch", "--show-current"], text=True
    ).strip() != "feature/sifo-test"

    result = engine.approve_and_execute(plan["run_id"])
    assert result["state"] == "succeeded"
    assert result["results"][0]["result"]["created_branch"] == "feature/sifo-test"


def test_sqlite_table_inspection_is_read_only(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo")
    database = tmp_path / "app.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute("CREATE TABLE notes(id INTEGER PRIMARY KEY, body TEXT)")
        conn.execute("INSERT INTO notes(body) VALUES ('kept')")

    engine = SQLiteGitOrchestrator(tmp_path / "orchestration.sqlite3")
    fake_plan(monkeypatch, [{"action": "sqlite_tables", "args": {"database": str(database)}}])
    plan = engine.plan(repo, f"list tables in SQLite database {database}", model="local-test-model")
    result = engine.approve_and_execute(plan["run_id"])
    assert result["results"][0]["result"]["rows"] == [{"name": "notes", "type": "table"}]

    with sqlite3.connect(database) as conn:
        assert conn.execute("SELECT body FROM notes").fetchone()[0] == "kept"


def test_sqlite_path_must_be_present_in_original_request(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo")
    database = tmp_path / "app.sqlite3"
    engine = SQLiteGitOrchestrator(tmp_path / "orchestration.sqlite3")
    fake_plan(monkeypatch, [{"action": "sqlite_tables", "args": {"database": str(database)}}])

    with pytest.raises(OrchestrationError, match="explicitly included"):
        engine.plan(repo, "list the database tables", model="local-test-model")


@pytest.mark.parametrize("query", [
    "UPDATE notes SET body='x'",
    "DELETE FROM notes",
    "PRAGMA table_info(notes)",
    "SELECT 1; SELECT 2",
])
def test_sqlite_planner_rejects_non_select_or_multiple_statements(query):
    with pytest.raises(OrchestrationError):
        SQLiteGitOrchestrator._validate({
            "action": "sqlite_select",
            "args": {"database": "/tmp/app.sqlite3", "query": query},
        })


@pytest.mark.parametrize("path", ["../outside", "/etc/passwd", "-f", ":(glob)*"])
def test_stage_rejects_unsafe_paths(path):
    with pytest.raises(OrchestrationError):
        SQLiteGitOrchestrator._validate({
            "action": "stage",
            "args": {"paths": [path]},
        })


def test_ollama_planner_normalizes_host_without_scheme(monkeypatch):
    import json
    from types import SimpleNamespace
    from sifo.orchestration import engine

    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps({
                "message": {
                    "content": json.dumps({
                        "actions": [{"action": "status", "args": {}}]
                    })
                }
            }).encode()

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(engine.urllib.request, "urlopen", fake_urlopen)
    result = engine.SQLiteGitOrchestrator._ollama_plan(
        "Check status", "sifo-test", "127.0.0.1:11434"
    )
    assert seen["url"] == "http://127.0.0.1:11434/api/chat"
    assert result == [{"action": "status", "args": {}}]
