"""SIFO Native Intelligence primitives adapted for the standalone SIFO runtime.

This module intentionally has no Django, shell, network, or write access. It
provides bounded read-only workspace inspection and deterministic intent
parsing so higher-level AI agents can ground decisions in repository evidence.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path, PurePosixPath
from typing import Any

MAX_FILE_BYTES = 512_000
MAX_FILES_SCANNED = 800
MAX_TOTAL_SCAN_BYTES = 32 * 1024 * 1024
MAX_LIST_RESULTS = 200
MAX_SEARCH_RESULTS = 30
MAX_READ_LINES = 400
MAX_READ_CHARS = 20_000
MAX_COMMAND_CHARS = 500

BLOCKED_PARTS = {
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", "node_modules",
    "vaults", "models", "uploads", "media", "dist", "build", "coverage",
    ".tox", ".mypy_cache", ".pytest_cache", ".next", ".cache",
}
BLOCKED_FILES = {
    ".env", ".secret_key", "brain.db", "brain.db-wal", "brain.db-shm",
    "db.sqlite3", "db.sqlite3-wal", "db.sqlite3-shm",
}
TEXT_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".html", ".htm", ".css", ".scss", ".sass", ".json", ".jsonc",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".md", ".mdx",
    ".txt", ".rst", ".xml", ".svg", ".sh", ".bash", ".zsh", ".sql",
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".rs", ".go",
    ".java", ".cs", ".php", ".rb", ".swift", ".zig", ".make", ".mk",
}
SPECIAL_TEXT_FILES = {
    "Dockerfile", "Makefile", "Containerfile", "Jenkinsfile", "Procfile",
    ".gitignore", ".gitattributes", ".editorconfig",
}
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
PROJECT_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,47}$")


class IntelligenceError(ValueError):
    """Invalid or unsafe native-intelligence request."""


def _root(root: str | Path) -> Path:
    try:
        resolved = Path(root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise IntelligenceError("Workspace root tidak ditemukan.") from exc
    if not resolved.is_dir():
        raise IntelligenceError("Workspace root harus berupa direktori.")
    return resolved


def _relative(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        raise IntelligenceError("Path wajib berupa path relatif yang valid.")
    raw = value.strip().replace("\\", "/")
    if raw.startswith("/") or raw.startswith("file://") or re.match(r"^[A-Za-z]:", raw):
        raise IntelligenceError("Gunakan path relatif dari root workspace.")
    path = PurePosixPath(raw)
    if not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise IntelligenceError("Path traversal tidak diizinkan.")
    if any(part in BLOCKED_PARTS for part in path.parts):
        raise IntelligenceError("Akses folder data, dependency, cache, atau build ditolak.")
    if path.name in BLOCKED_FILES or (
        path.name.startswith(".env.") and path.name != ".env.example"
    ):
        raise IntelligenceError("Akses file rahasia atau database ditolak.")
    return path


def _safe_file(root: Path, relative: str) -> tuple[Path, str]:
    path = _relative(relative)
    candidate = root.joinpath(*path.parts)
    current = root
    try:
        for part in path.parts:
            current = current / part
            if current.is_symlink():
                raise IntelligenceError("Symbolic link tidak diizinkan.")
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
        if not resolved.is_file():
            raise IntelligenceError("Path harus menunjuk ke file biasa.")
        if resolved.stat().st_size > MAX_FILE_BYTES:
            raise IntelligenceError("Ukuran file melewati batas pembacaan.")
        if resolved.suffix.lower() not in TEXT_EXTENSIONS and resolved.name not in SPECIAL_TEXT_FILES:
            raise IntelligenceError("Tipe file bukan source/text yang didukung.")
        return resolved, path.as_posix()
    except IntelligenceError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise IntelligenceError("File tidak ditemukan atau path tidak aman.") from exc


def _iter_files(root: Path):
    scanned = 0
    scanned_bytes = 0
    for current, directories, filenames in __import__("os").walk(root, topdown=True, followlinks=False):
        base = Path(current)
        directories[:] = [
            name for name in sorted(directories, key=str.casefold)
            if name not in BLOCKED_PARTS and not (base / name).is_symlink()
        ]
        for filename in sorted(filenames, key=str.casefold):
            candidate = base / filename
            if candidate.is_symlink() or filename in {"LICENSE", "COPYING", "NOTICE"}:
                continue
            try:
                relative = candidate.relative_to(root).as_posix()
                _relative(relative)
                if candidate.suffix.lower() not in TEXT_EXTENSIONS and filename not in SPECIAL_TEXT_FILES:
                    continue
                size = candidate.stat().st_size
                if size > MAX_FILE_BYTES:
                    continue
            except (OSError, ValueError, IntelligenceError):
                continue
            scanned += 1
            scanned_bytes += size
            if scanned > MAX_FILES_SCANNED or scanned_bytes > MAX_TOTAL_SCAN_BYTES:
                return
            yield candidate, relative


def workspace_list_files(
    root: str | Path, file_glob: str = "", max_results: int = 100
) -> dict[str, Any]:
    """List bounded source files; never exposes protected data or dependencies."""
    base = _root(root)
    pattern = str(file_glob or "").strip()
    if len(pattern) > 200:
        raise IntelligenceError("Pola file terlalu panjang.")
    limit = max(1, min(int(max_results), MAX_LIST_RESULTS))
    files = []
    for _path, relative in _iter_files(base):
        if not pattern or fnmatch.fnmatchcase(relative, pattern) or fnmatch.fnmatchcase(
            Path(relative).name, pattern
        ):
            files.append(relative)
            if len(files) >= limit:
                break
    return {"workspace": str(base), "files": files, "count": len(files), "read_only": True}


def workspace_search(
    root: str | Path, query: str, file_glob: str = "",
    max_results: int = 20, context_lines: int = 1,
) -> dict[str, Any]:
    """Search literal text with bounded results and context."""
    base = _root(root)
    term = str(query or "")
    if not term.strip() or len(term) > 500:
        raise IntelligenceError("Query pencarian wajib diisi (maksimal 500 karakter).")
    pattern = str(file_glob or "").strip()
    if len(pattern) > 200:
        raise IntelligenceError("Pola file terlalu panjang.")
    limit = max(1, min(int(max_results), MAX_SEARCH_RESULTS))
    context = max(0, min(int(context_lines), 3))
    results = []
    output_chars = 0
    folded = term.casefold()
    for path, relative in _iter_files(base):
        if pattern and not (
            fnmatch.fnmatchcase(relative, pattern)
            or fnmatch.fnmatchcase(path.name, pattern)
        ):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            continue
        for index, line in enumerate(lines):
            if folded not in line.casefold():
                continue
            start, end = max(0, index - context), min(len(lines), index + context + 1)
            snippet = "\\n".join(
                f"{number + 1}: {lines[number][:800]}" for number in range(start, end)
            )
            item = {"path": relative, "line": index + 1, "context": snippet}
            size = len(snippet) + len(relative) + 32
            if output_chars + size > MAX_READ_CHARS:
                return {"query": term, "matches": results, "count": len(results), "truncated": True}
            results.append(item)
            output_chars += size
            if len(results) >= limit:
                return {"query": term, "matches": results, "count": len(results), "truncated": False}
    return {"query": term, "matches": results, "count": len(results), "truncated": False}


def workspace_read(
    root: str | Path, file_path: str, start_line: int = 1, end_line: int = 180
) -> dict[str, Any]:
    """Read a bounded line range from one safe source file."""
    base = _root(root)
    path, relative = _safe_file(base, file_path)
    start = max(1, int(start_line))
    end = min(max(start, int(end_line)), start + MAX_READ_LINES - 1)
    lines = path.read_text(encoding="utf-8").splitlines()
    selected = lines[start - 1:end]
    content = "\\n".join(selected)
    if len(content) > MAX_READ_CHARS:
        content = content[:MAX_READ_CHARS]
    return {
        "path": relative, "start_line": start, "end_line": start + len(selected) - 1,
        "total_lines": len(lines), "content": content, "read_only": True,
    }


def interpret_command(command: str) -> dict[str, str]:
    """Parse only explicitly supported deterministic project intents; performs no writes."""
    if not isinstance(command, str) or not command.strip() or len(command) > MAX_COMMAND_CHARS:
        raise IntelligenceError(f"Perintah wajib diisi dan maksimal {MAX_COMMAND_CHARS} karakter.")
    value = command.strip()
    match = re.fullmatch(
        r"(?:buat|bikin|create|generate|build)\\s+(?:proyek|project|aplikasi|app)\\s+"
        r"(?:(python|c\\+\\+|cpp|c|rust)\\s+)?(?:bernama|nama|name)?\\s*"
        r"([A-Za-z][A-Za-z0-9_-]{0,47})"
        r"(?:\\s+(?:dengan\\s+(?:bahasa\\s+)?|using\\s+)(python|c\\+\\+|cpp|c|rust))?",
        value, re.I,
    )
    if not match:
        raise IntelligenceError("Perintah belum didukung oleh deterministic planner.")
    language = (match.group(1) or match.group(3) or "python").lower()
    if language == "c++":
        language = "cpp"
    return {"intent": "create_project", "language": language, "name": match.group(2).lower()}
