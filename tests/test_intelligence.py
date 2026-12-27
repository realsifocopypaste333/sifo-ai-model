from pathlib import Path

import pytest

from sifo.intelligence import (
    IntelligenceError,
    interpret_command,
    workspace_list_files,
    workspace_read,
    workspace_search,
)


def test_workspace_tools_list_search_and_read_only_source(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "engine.py").write_text(
        "class Engine:\\n    def run(self):\\n        return 'native'\\n",
        encoding="utf-8",
    )
    result = workspace_list_files(tmp_path, "*.py")
    assert result["files"] == ["src/engine.py"]
    assert result["read_only"] is True

    matches = workspace_search(tmp_path, "native", file_glob="*.py")
    assert matches["count"] == 1
    assert matches["matches"][0]["path"] == "src/engine.py"
    assert matches["matches"][0]["line"] == 3

    read = workspace_read(tmp_path, "src/engine.py", 2, 3)
    assert "return 'native'" in read["content"]
    assert read["read_only"] is True


def test_workspace_tools_exclude_secrets_and_dependency_directories(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "src" / "safe.py").write_text("SAFE = True\\n", encoding="utf-8")
    (tmp_path / ".env").write_text("TOKEN=secret\\n", encoding="utf-8")
    (tmp_path / "node_modules" / "hidden.py").write_text("HIDDEN = True\\n", encoding="utf-8")

    files = workspace_list_files(tmp_path)["files"]
    assert files == ["src/safe.py"]
    with pytest.raises(IntelligenceError):
        workspace_read(tmp_path, ".env")


def test_workspace_read_rejects_path_traversal(tmp_path: Path):
    outside = tmp_path.parent / "outside.py"
    outside.write_text("secret = True\\n", encoding="utf-8")
    with pytest.raises(IntelligenceError):
        workspace_read(tmp_path, "../outside.py")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("buat proyek python sifo_brain", {"intent": "create_project", "language": "python", "name": "sifo_brain"}),
        ("create project cpp native-core", {"intent": "create_project", "language": "cpp", "name": "native-core"}),
        ("buat aplikasi rust bernama idtech4_ai", {"intent": "create_project", "language": "rust", "name": "idtech4_ai"}),
    ],
)
def test_deterministic_intent_parser(command, expected):
    assert interpret_command(command) == expected


def test_deterministic_intent_parser_rejects_unsupported_or_ambiguous_commands():
    with pytest.raises(IntelligenceError):
        interpret_command("jalankan semua perintah shell")
