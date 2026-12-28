#!/usr/bin/env python3
"""Apply a CI-only compatibility shim to the pinned id Tech 4 SCons 2.5.1 build.

The upstream helper captures child output in StringIO, but SCons 2.5.1's
POSIX spawn implementation passes those objects to subprocess.Popen, which
requires file descriptors. Use the existing SCons PSPAWN implementation with
the real inherited stdout/stderr streams instead. The upstream submodule
revision and its tracked files are never committed or changed in Git.
"""
from pathlib import Path
import sys

OLD = "\tenv['SPAWN'] = buf.buffered_spawn"
NEW = """\tdef sifo_direct_spawn(sh, escape, cmd, args, spawn_env):
\t\treturn spawn_env['PSPAWN'](
\t\t\tsh, escape, cmd, args, spawn_env, sys.stdout, sys.stderr
\t\t)
\tenv['SPAWN'] = sifo_direct_spawn"""


def patch_scons_utils(path: Path) -> bool:
    source = path.read_text(encoding="utf-8")
    if NEW in source:
        return False
    occurrences = source.count(OLD)
    if occurrences != 1:
        raise RuntimeError(
            "Expected exactly one upstream buffered SPAWN assignment; "
            "found %d. Refusing to patch an unknown source revision." % occurrences
        )
    path.write_text(source.replace(OLD, NEW, 1), encoding="utf-8")
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch-idtech4-scons.py PATH_TO_scons_utils.py", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        print("SCons helper not found: %s" % path, file=sys.stderr)
        return 2
    changed = patch_scons_utils(path)
    print(
        "[SIFO] %s upstream SCons output-capture compatibility shim"
        % ("applied" if changed else "already present")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
