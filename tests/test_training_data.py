import json
from pathlib import Path

import pytest

from training.train_lora import load_records


def _record(completion=None):
    return {
        "messages": [
            {"role": "system", "content": "Return typed SIFO actions."},
            {"role": "user", "content": "Check repository status."},
        ],
        "completion": completion or json.dumps({
            "actions": [{"action": "status", "args": {}}]
        }),
    }


def _write_dataset(path: Path, records):
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def test_checked_in_training_dataset_passes_action_validation():
    dataset = Path(__file__).resolve().parents[1] / "training" / "sqlite_git_orchestration.jsonl"
    records = load_records(dataset)
    assert len(records) >= 10



def test_training_dataset_accepts_empty_clarification_plan(tmp_path):
    record = _record(json.dumps({"actions": []}))
    path = tmp_path / "empty-plan.jsonl"
    _write_dataset(path, [record] * 10)

    assert len(load_records(path)) == 10

def test_training_dataset_rejects_unknown_action(tmp_path):
    bad = _record(json.dumps({
        "actions": [{"action": "run_shell", "args": {"command": "rm -rf /"}}]
    }))
    path = tmp_path / "bad.jsonl"
    _write_dataset(path, [bad] * 10)

    with pytest.raises(SystemExit, match="unsupported action"):
        load_records(path)


def test_training_dataset_rejects_sqlite_write_query(tmp_path):
    bad = _record(json.dumps({
        "actions": [{
            "action": "sqlite_select",
            "args": {"database": "/tmp/app.sqlite3", "query": "DELETE FROM notes"},
        }]
    }))
    path = tmp_path / "bad-sql.jsonl"
    _write_dataset(path, [bad] * 10)

    with pytest.raises(SystemExit, match="read-only SELECT/CTE"):
        load_records(path)


def test_training_dataset_requires_user_message(tmp_path):
    bad = _record()
    bad["messages"] = [{"role": "system", "content": "Only system prompt."}]
    path = tmp_path / "no-user.jsonl"
    _write_dataset(path, [bad] * 10)

    with pytest.raises(SystemExit, match="user message"):
        load_records(path)
