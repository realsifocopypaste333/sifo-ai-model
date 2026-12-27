#!/usr/bin/env python3
"""Fail CI when an Indonesian document is missing or its English source changed."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "i18n-sync.json"


def git_blob_sha(path: str) -> str:
    completed = subprocess.run(
        ["git", "rev-parse", f"HEAD:{path}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def main() -> int:
    if not MANIFEST.is_file():
        print("ERROR: docs/i18n-sync.json is missing")
        return 1

    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    pairs = data.get("pairs", [])
    errors: list[str] = []

    if not pairs:
        errors.append("manifest contains no translation pairs")

    for pair in pairs:
        source = str(pair["source"])
        translation = str(pair["translation"])
        expected = str(pair["source_blob_sha"])

        source_path = ROOT / source
        translation_path = ROOT / translation

        if not source_path.is_file():
            errors.append(f"missing English source: {source}")
            continue
        if not translation_path.is_file():
            errors.append(f"missing Indonesian translation: {translation}")
            continue

        actual = git_blob_sha(source)
        if actual != expected:
            errors.append(
                f"stale translation: {translation} (source changed: {source}); "
                "review/update the translation and refresh docs/i18n-sync.json"
            )

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print(f"Indonesian documentation sync check passed: {len(pairs)} source/translation pairs.")
    print("Note: fingerprint validation detects changed source files; semantic translation review remains required.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
