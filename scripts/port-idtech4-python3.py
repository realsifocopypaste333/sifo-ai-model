#!/usr/bin/env python3
"""Port the pinned id Tech 4 SCons build scripts to SIFO's Python 3.11 toolchain.

Only the ephemeral GitHub Actions checkout of the upstream submodule is
rewritten. No converted upstream files are committed to this repository.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from lib2to3.refactor import RefactoringTool, get_fixers_from_package

MIN_PYTHON = (3, 11)


def build_file_list(neo: Path) -> list[Path]:
    files = {neo / "SConstruct"}
    files.update(p for p in neo.rglob("SConscript*") if p.is_file())
    helper_dir = neo / "sys" / "scons"
    if helper_dir.exists():
        files.update(p for p in helper_dir.rglob("*.py") if p.is_file())
    missing = [p for p in files if not p.is_file()]
    if missing:
        raise RuntimeError("Missing expected build scripts: " + ", ".join(map(str, missing)))
    return sorted(files)



def _convert_legacy_imports(match: re.Match[str]) -> str:
    prefix, module_list = match.groups()
    modules = [item.strip() for item in module_list.split(",") if item.strip()]
    converted = []
    for module in modules:
        if module == "commands":
            converted.append("subprocess as commands")
        elif module == "popen2":
            # The pinned SCons source imports popen2 but never calls its API.
            continue
        else:
            converted.append(module)
    return prefix + ("import " + ", ".join(converted) if converted else "")


def convert_file(path: Path, tool: RefactoringTool) -> None:
    original = path.read_text(encoding="utf-8")
    text = original if original.endswith("\n") else original + "\n"
    converted = str(tool.refactor_string(text, str(path)))

    # Python 2 modules removed in Python 3.11:
    # commands.getoutput/getstatusoutput map directly to subprocess helpers.
    converted = re.sub(
        r"(?m)^(\s*)import ([^\n]+)$",
        _convert_legacy_imports,
        converted,
    )

    # Python 2 allowed string exceptions; Python 3 requires an exception type.
    converted = re.sub(
        r"(?m)^(\s*)raise\s+(['\"])([^\n]*?)\2\s*$",
        lambda m: m.group(1) + "raise RuntimeError(" + repr(m.group(3)) + ")",
        converted,
    )
    if re.search(r"\bpopen2\b", converted):
        raise RuntimeError("Python 2 popen2 import remains in %s" % path)
    if re.search(r"(?m)^\s*import\s+commands(?:\s|,|$)", converted):
        raise RuntimeError("Python 2 commands import remains in %s" % path)
    compile(converted, str(path), "exec")
    if converted != original:
        path.write_text(converted, encoding="utf-8")


def patch_sconstruct(neo: Path) -> None:
    path = neo / "SConstruct"
    source = path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(?ms)^cpu\s*=.*?\nexp\s*=\s*re\.compile\(.*?"
        r"\nif\s+exp\.match\(cpu\):.*?^g_os\s*=\s*'Linux'\s*$"
    )
    replacement = """# The build flags below force -m32, so x86_64 runners produce x86 artifacts.
_machine = __import__('platform').machine().lower()
if _machine in ('i386', 'i486', 'i586', 'i686', 'x86_64', 'amd64'):
\tcpu = 'x86'
elif _machine in ('ppc', 'powerpc', 'ppc64', 'ppc64le'):
\tcpu = 'ppc'
else:
\tcpu = 'cpu'
g_os = 'Linux'"""
    converted, count = pattern.subn(replacement, source, count=1)
    if count != 1:
        raise RuntimeError("Could not locate the expected upstream Linux architecture block in SConstruct")
    compile(converted, str(path), "exec")
    path.write_text(converted, encoding="utf-8")


def patch_scons_utils(neo: Path) -> None:
    path = neo / "sys" / "scons" / "scons_utils.py"
    source = path.read_text(encoding="utf-8")

    # The 2to3 import fixer changes StringIO to io. Replace the simple legacy
    # string.split calls that remain in this upstream helper with str.split.
    source = re.sub(r"string\.split\(\s*s_string\s*\)", "s_string.split()", source)
    source = re.sub(
        r"""string\.split\(\s*output\s*,\s*(['"])\\n\1\s*\)""",
        lambda _match: "output.split('\\n')",
        source,
    )

    start = source.find("\tdef buffered_spawn(")
    end = source.find("\nclass idSetupBase", start)
    if start < 0 or end < 0:
        raise RuntimeError("Could not locate the upstream buffered_spawn method")
    method = """\tdef buffered_spawn(self, sh, escape, cmd, args, env):
\t\t# Real temporary files provide fileno() to subprocess.Popen on Python 3.
\t\tstderr = tempfile.TemporaryFile(mode='w+b')
\t\tstdout = tempfile.TemporaryFile(mode='w+b')
\t\tcommand_string = ' '.join(str(part) for part in args)
\t\ttry:
\t\t\ttry:
\t\t\t\tretval = self.env['PSPAWN'](sh, escape, cmd, args, env, stdout, stderr)
\t\t\texcept OSError as error:
\t\t\t\tif error.errno != 10:
\t\t\t\t\traise
\t\t\t\tprint('OSError ignored on command: %s' % command_string)
\t\t\t\tretval = 0
\t\t\tprint(command_string)
\t\t\tif retval != 0 or not self.silent:
\t\t\t\tfor target, capture in ((sys.stdout, stdout), (sys.stderr, stderr)):
\t\t\t\t\tcapture.seek(0)
\t\t\t\t\tdata = capture.read()
\t\t\t\t\tencoding = getattr(target, 'encoding', None) or 'utf-8'
\t\t\t\t\ttarget.write(data.decode(encoding, errors='replace'))
\t\t\treturn retval
\t\tfinally:
\t\t\tstdout.close()
\t\t\tstderr.close()
"""
    source = source[:start] + method + source[end:]
    compile(source, str(path), "exec")

    if "StringIO.StringIO()" in source or "io.StringIO()" in source:
        raise RuntimeError("StringIO output capture remains in scons_utils.py")
    if re.search(r"\bstring\.split\s*\(", source):
        raise RuntimeError("Unconverted string.split call remains in scons_utils.py")
    path.write_text(source, encoding="utf-8")



def patch_legacy_runtime_helpers(neo: Path) -> None:
    # The pinned engine's GL log parser is imported by SCons while generating
    # build sources, but is outside the SCons script list. Python 3 removed
    # string.split; convert this upstream Python-2 call in the ephemeral CI tree.
    path = neo / "sys" / "gllog" / "read.py"
    source = path.read_text(encoding="utf-8")
    pattern = re.compile(r"(?m)^(\\s*)lines\\s*=\\s*string\\.split\\(buffer,\\s*(['\"])\\\\n\\2\\s*\\)$")
    converted, count = pattern.subn(lambda match: match.group(1) + "lines = buffer.split('\\\\n')", source, count=1)
    if count != 1:
        raise RuntimeError("Could not locate the expected legacy string.split call in sys/gllog/read.py")
    compile(converted, str(path), "exec")
    path.write_text(converted, encoding="utf-8")

def main() -> int:
    if sys.version_info < MIN_PYTHON:
        print("Python 3.11 or newer is required; found %s" % sys.version, file=sys.stderr)
        return 2
    if len(sys.argv) != 2:
        print("usage: port-idtech4-python3.py PATH_TO_neo", file=sys.stderr)
        return 2

    neo = Path(sys.argv[1]).resolve()
    if not (neo / "SConstruct").is_file():
        print("SConstruct not found under: %s" % neo, file=sys.stderr)
        return 2

    tool = RefactoringTool(get_fixers_from_package("lib2to3.fixes"))
    files = build_file_list(neo)
    for path in files:
        convert_file(path, tool)
    patch_sconstruct(neo)
    patch_scons_utils(neo)
    patch_legacy_runtime_helpers(neo)

    # Final syntax gate over every transformed SCons entry point/helper.
    for path in files:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    print(
        "[SIFO] Ported %d id Tech 4 SCons scripts to Python %d.%d"
        % (len(files), sys.version_info.major, sys.version_info.minor)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
