"""Download and import OLMo 3 directly into the SIFO-native SQLite store.

This module has no GGUF, llama.cpp, FUSE or Ollama dependency. It resolves the
Hub branch to an immutable commit before downloading any checkpoint files.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from sifo.importers.olmo3_safetensors import MODEL_ID, MODEL_REPO, import_olmo3_stage4_sft
from sifo.storage.model_store import SQLiteModelStore


_REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
DEFAULT_OLMO3_REVISION = "927c7e727f830e647007195de7c3cdb6508b5d87"


class NativeSetupError(RuntimeError):
    """Raised when a safe, immutable native OLMo 3 setup cannot proceed."""


def setup_native_olmo3(
    database_path: str | Path,
    download_cache: str | Path,
    *,
    model_id: str = MODEL_ID,
    revision: str | None = DEFAULT_OLMO3_REVISION,
    chunk_bytes: int = 4 * 1024 * 1024,
    read_bytes: int = 4 * 1024 * 1024,
    hf_api: Any | None = None,
    snapshot_download_fn: Callable[..., str] | None = None,
    importer: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Resolve, download and fully verify an immutable checkpoint into SQLite.

    Existing model IDs are never replaced by this command. Download-cache
    contents are retained so interrupted transfers can be resumed safely.
    Dependencies can be injected by tests without network access.
    """
    if not model_id or not model_id.strip():
        raise ValueError("model_id is required")
    if chunk_bytes < 1 or read_bytes < 1:
        raise ValueError("chunk_bytes and read_bytes must be positive")
    requested_revision = revision.lower() if revision else DEFAULT_OLMO3_REVISION
    if revision and not _REVISION_RE.fullmatch(requested_revision):
        raise NativeSetupError("--revision must be an immutable 40-character Hugging Face commit SHA")

    database = Path(database_path).expanduser().resolve()
    cache = Path(download_cache).expanduser().resolve()
    store = SQLiteModelStore(database, chunk_bytes=chunk_bytes)
    try:
        store.model_info(model_id)
    except KeyError:
        pass
    else:
        raise NativeSetupError(
            f"model already exists in {database}: {model_id}; choose a separate model ID "
            "or database. Native setup never overwrites an existing checkpoint."
        )

    if hf_api is None or snapshot_download_fn is None:
        try:
            from huggingface_hub import HfApi, snapshot_download
        except ImportError as exc:
            raise NativeSetupError(
                "native model setup requires the optional huggingface_hub dependency"
            ) from exc
        if hf_api is None:
            hf_api = HfApi()
        if snapshot_download_fn is None:
            snapshot_download_fn = snapshot_download

    try:
        info = hf_api.model_info(MODEL_REPO, revision=requested_revision, timeout=30)
    except Exception as exc:
        raise NativeSetupError(f"could not resolve {MODEL_REPO}@{requested_revision}: {exc}") from exc
    resolved_revision = str(getattr(info, "sha", "") or "").lower()
    if not _REVISION_RE.fullmatch(resolved_revision):
        raise NativeSetupError("Hugging Face did not return a valid immutable 40-character commit SHA")
    if resolved_revision != requested_revision:
        raise NativeSetupError(
            f"Hugging Face resolved {MODEL_REPO}@{requested_revision} to unexpected "
            f"commit {resolved_revision}"
        )

    snapshot_path_target = (
        cache
        / f"models--{MODEL_REPO.replace('/', '--')}"
        / "snapshots"
        / resolved_revision
    )
    snapshot_path_target.mkdir(parents=True, exist_ok=True)
    try:
        snapshot_path = Path(snapshot_download_fn(
            repo_id=MODEL_REPO,
            revision=resolved_revision,
            local_dir=str(snapshot_path_target),
        )).expanduser().resolve()
    except Exception as exc:
        raise NativeSetupError(
            f"snapshot download failed for {MODEL_REPO}@{resolved_revision}; "
            f"download cache retained at {cache}: {exc}"
        ) from exc
    if not snapshot_path.is_dir():
        raise NativeSetupError(f"Hub returned a missing snapshot directory: {snapshot_path}")

    license_id = (getattr(info, "cardData", None) or {}).get("license")
    import_fn = importer or import_olmo3_stage4_sft
    try:
        imported = import_fn(
            store,
            snapshot_path,
            model_id=model_id,
            upstream_revision=resolved_revision,
            license_id=license_id,
            read_bytes=read_bytes,
            replace=False,
            require_complete=True,
        )
    except Exception as exc:
        raise NativeSetupError(
            f"native SQLite import/verification failed for revision {resolved_revision}; "
            f"snapshot retained at {snapshot_path}: {exc}"
        ) from exc

    return {
        "model_id": model_id,
        "repository": MODEL_REPO,
        "revision": resolved_revision,
        "database_path": str(database),
        "snapshot_path": str(snapshot_path),
        "import": imported,
        "verification": imported.get("verification"),
        "ollama_modified": False,
        "legacy_backend_used": False,
    }
