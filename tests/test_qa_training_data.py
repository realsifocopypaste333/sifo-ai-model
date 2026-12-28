import json
from pathlib import Path

import pytest

from training.train_lora_qa import load_records, validate_split


def _row(question: str, answer: str = "A factual answer.") -> dict:
    return {
        "messages": [
            {"role": "system", "content": "Answer accurately."},
            {"role": "user", "content": question},
        ],
        "completion": answer,
    }


def _write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_qa_loader_accepts_plain_text_completion(tmp_path: Path):
    path = tmp_path / "qa.jsonl"
    _write(path, [_row("Apa ibu kota Indonesia?", "Jakarta.")])
    assert load_records(path)[0]["completion"] == "Jakarta."


def test_qa_loader_rejects_empty_completion(tmp_path: Path):
    path = tmp_path / "bad.jsonl"
    _write(path, [_row("Question", " ")])
    with pytest.raises(SystemExit, match="completion must be non-empty"):
        load_records(path)


def test_qa_loader_requires_user_message(tmp_path: Path):
    row = _row("Question")
    row["messages"] = [{"role": "system", "content": "Only system."}]
    path = tmp_path / "bad.jsonl"
    _write(path, [row])
    with pytest.raises(SystemExit, match="user message"):
        load_records(path)


def test_validate_split_rejects_duplicate_question_leakage():
    train = [_row(f"Unique training question {i}") for i in range(10)]
    evaluation = [_row("Unique evaluation question one"),
                  _row("Unique evaluation question two"),
                  _row("Unique training question 0")]
    with pytest.raises(SystemExit, match="leakage"):
        validate_split(train, evaluation)


def test_validate_split_requires_independent_minimums():
    with pytest.raises(SystemExit, match="Training split"):
        validate_split([_row("Only one")], [_row("Eval A"), _row("Eval B"), _row("Eval C")])
