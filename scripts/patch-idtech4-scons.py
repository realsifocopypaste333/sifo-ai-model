#!/usr/bin/env python3
"""Patch the pinned legacy id Tech 4 SCons output capture for Python 2.7.

SCons 2.5.1's POSIX subprocess launcher requires stdout/stderr objects with
real file descriptors. The upstream helper uses StringIO.StringIO(), which
has no fileno(). tempfile.TemporaryFile() provides a file descriptor while
preserving the upstream buffering and SILENT behavior.

This is applied only to the ephemeral submodule checkout in CI. The pinned
upstream commit and tracked submodule contents are not changed in Git.
"""
from pathlib import Path
import sys

OLD = "StringIO.StringIO()"
NEW = "tempfile.TemporaryFile()"
EXPECTED_OCCURRENCES = 2


def patch_scons_utils(path: Path) -> bool:
    source = path.read_text(encoding="utf-8")
    new_count = source.count(NEW)
    old_count = source.count(OLD)

    if new_count == EXPECTED_OCCURRENCES and old_count == 0:
        return False
    if old_count != EXPECTED_OCCURRENCES:
        raise RuntimeError(
            "Expected exactly %d upstream StringIO capture calls; found %d "
            "(already-patched calls: %d). Refusing to patch an unknown "
            "source revision."
            % (EXPECTED_OCCURRENCES, old_count, new_count)
        )

    path.write_text(
        source.replace(OLD, NEW),
        encoding="utf-8",
    )
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print(
            "usage: patch-idtech4-scons.py PATH_TO_scons_utils.py",
            file=sys.stderr,
        )
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        print("SCons helper not found: %s" % path, file=sys.stderr)
        return 2
    changed = patch_scons_utils(path)
    print(
        "[SIFO] %s SCons 2.5.1 file-descriptor-compatible output capture"
        % ("applied" if changed else "already present")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
