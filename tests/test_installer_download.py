from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "packaging" / "install.sh"


def _python_heredocs() -> list[tuple[str, str]]:
    source = INSTALLER.read_text(encoding="utf-8")
    pattern = re.compile(
        r"<<'(?P<delimiter>PYTHON|PY)'\n(?P<body>.*?)\n(?P=delimiter)(?:\n|$)",
        re.DOTALL,
    )
    return [
        (match.group("delimiter"), match.group("body"))
        for match in pattern.finditer(source)
    ]


def test_installer_embedded_python_blocks_compile() -> None:
    blocks = _python_heredocs()
    assert len(blocks) >= 5
    for index, (delimiter, source) in enumerate(blocks, start=1):
        compile(source, f"install.sh heredoc {index} ({delimiter})", "exec")


def test_model_download_retries_after_sha256_mismatch(tmp_path: Path) -> None:
    source = INSTALLER.read_text(encoding="utf-8")
    match = re.search(
        r"""python3 - "\$RELEASE_JSON" "\$DOWNLOAD_ROOT" "\$DB" <<'PY'\n"""
        r"(?P<body>.*?)\nPY(?:\n|$)",
        source,
        re.DOTALL,
    )
    assert match is not None, "model-release downloader heredoc was not found"

    payload = b"verified model part payload\n"
    asset_name = "olmo3-1b-stage4-instruct.sqlite3.part-0000"
    release = {
        "tag_name": "test-release",
        "assets": [
            {
                "name": asset_name,
                "size": len(payload),
                "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
                "browser_download_url": f"https://example.invalid/{asset_name}",
            }
        ],
    }

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_wget = fake_bin / "wget"
    fake_wget.write_text(
        "#!/usr/bin/env python3\n"
        "import os, sys\n"
        "from pathlib import Path\n"
        "url = sys.argv[-1]\n"
        "target = Path(url.rsplit('/', 1)[-1])\n"
        "marker = Path(os.environ['FAKE_WGET_MARKER'])\n"
        "payload = Path(os.environ['FAKE_WGET_PAYLOAD']).read_bytes()\n"
        "if marker.exists():\n"
        "    target.write_bytes(payload)\n"
        "else:\n"
        "    marker.touch()\n"
        "    target.write_bytes(b'x' * len(payload))\n",
        encoding="utf-8",
    )
    fake_wget.chmod(0o755)

    payload_path = tmp_path / "payload.bin"
    payload_path.write_bytes(payload)
    marker_path = tmp_path / "first-attempt.marker"
    metadata_path = tmp_path / "release.json"
    metadata_path.write_text(json.dumps(release), encoding="utf-8")
    download_root = tmp_path / "downloads"
    output_path = tmp_path / "model.sqlite3"
    downloader_path = tmp_path / "download_release.py"
    downloader_path.write_text(match.group("body"), encoding="utf-8")

    env = os.environ.copy()
    env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
    env["FAKE_WGET_MARKER"] = str(marker_path)
    env["FAKE_WGET_PAYLOAD"] = str(payload_path)

    result = subprocess.run(
        [
            sys.executable,
            str(downloader_path),
            str(metadata_path),
            str(download_root),
            str(output_path),
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "SHA-256 mismatch" in result.stdout
    assert "retry 2/3" in result.stdout
    assert output_path.read_bytes() == payload
