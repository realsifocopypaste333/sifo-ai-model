from __future__ import annotations

from types import SimpleNamespace

import pytest

from sifo.model_setup_native import NativeSetupError, setup_native_olmo3
from sifo.storage.model_store import SQLiteModelStore


_REVISION = "927c7e727f830e647007195de7c3cdb6508b5d87"


class FakeHub:
    def __init__(self, sha=_REVISION):
        self.sha = sha
        self.calls = []

    def model_info(self, repo_id, *, revision, timeout):
        self.calls.append((repo_id, revision, timeout))
        return SimpleNamespace(sha=self.sha, cardData={"license": "apache-2.0"})


def test_native_setup_uses_pinned_immutable_sha_and_imports_that_revision(tmp_path):
    hub = FakeHub()
    downloads = []
    imports = []
    snapshot = tmp_path / "hub" / "snapshots" / _REVISION
    snapshot.mkdir(parents=True)

    def download(**kwargs):
        downloads.append(kwargs)
        return str(snapshot)

    def importer(store, source, **kwargs):
        imports.append((source, kwargs))
        return {
            "model_id": kwargs["model_id"],
            "revision": kwargs["upstream_revision"],
            "verification": {"complete": True, "native_parameter_contract": True},
        }

    result = setup_native_olmo3(
        tmp_path / "models" / "native.sqlite3",
        tmp_path / "hf-cache",
        hf_api=hub,
        snapshot_download_fn=download,
        importer=importer,
    )

    assert hub.calls == [
        ("ArchSpace-Collection/OLMo3-1B-stage4-instruct", _REVISION, 30)
    ]
    assert downloads[0]["revision"] == _REVISION
    expected_local_dir = (
        tmp_path / "hf-cache"
        / "models--ArchSpace-Collection--OLMo3-1B-stage4-instruct"
        / "snapshots" / _REVISION
    ).resolve()
    assert downloads[0]["local_dir"] == str(expected_local_dir)
    assert imports[0][0] == snapshot.resolve()
    assert imports[0][1]["upstream_revision"] == _REVISION
    assert imports[0][1]["replace"] is False
    assert imports[0][1]["require_complete"] is True
    assert result["revision"] == _REVISION
    assert result["verification"]["complete"] is True
    assert result["ollama_modified"] is False
    assert result["legacy_backend_used"] is False


def test_native_setup_rejects_existing_model_before_network_or_replacement(tmp_path):
    database = tmp_path / "existing.sqlite3"
    store = SQLiteModelStore(database)
    store.register_model("olmo3-1b-stage4-instruct", upstream_name="existing", upstream_revision=_REVISION)
    hub = FakeHub()
    downloads = []

    with pytest.raises(NativeSetupError, match="never overwrites"):
        setup_native_olmo3(
            database, tmp_path / "cache",
            hf_api=hub,
            snapshot_download_fn=lambda **kwargs: downloads.append(kwargs),
        )

    assert hub.calls == []
    assert downloads == []
    assert store.model_info("olmo3-1b-stage4-instruct")["upstream_name"] == "existing"


def test_native_setup_rejects_mutable_or_mismatched_revision(tmp_path):
    hub = FakeHub(sha="b" * 40)

    with pytest.raises(NativeSetupError, match="immutable"):
        setup_native_olmo3(
            tmp_path / "mutable.sqlite3", tmp_path / "cache", revision="main",
            hf_api=hub, snapshot_download_fn=lambda **kwargs: str(tmp_path),
        )

    with pytest.raises(NativeSetupError, match="unexpected commit"):
        setup_native_olmo3(
            tmp_path / "mismatch.sqlite3", tmp_path / "cache", revision=_REVISION,
            hf_api=hub, snapshot_download_fn=lambda **kwargs: str(tmp_path),
        )
