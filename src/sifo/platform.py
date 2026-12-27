"""Portable runtime platform detection for SIFO."""
from __future__ import annotations
import platform
import re
import struct
from pathlib import Path
from typing import Any

_ARCH_ALIASES = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64", "riscv64": "riscv64", "riscv": "riscv"}

def _read_cpuinfo(path: Path = Path("/proc/cpuinfo")) -> dict[str, str]:
    """Read selected CPU information without requiring procfs."""
    values: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            normalized = key.strip().lower()
            if normalized in {"isa", "isa extensions", "extensions", "model name", "hardware"}:
                values.setdefault(normalized, value.strip())
    except OSError:
        pass
    return values

def _riscv_extensions(isa: str) -> list[str]:
    """Return conservative extension tokens from a RISC-V ISA string."""
    value = isa.strip().lower()
    if not value.startswith(("rv32", "rv64")):
        return []
    tokens: list[str] = []
    base = re.match(r"rv(?:32|64)([a-z]+)", value)
    if base:
        tokens.extend(base.group(1))
    tokens.extend(item for item in value.split("_")[1:] if item)
    return tokens

def detect_runtime_platform(cpuinfo_path: Path = Path("/proc/cpuinfo")) -> dict[str, Any]:
    """Return stable, JSON-serializable host and ISA diagnostics."""
    machine_raw = platform.machine().lower()
    machine = _ARCH_ALIASES.get(machine_raw, machine_raw or "unknown")
    cpuinfo = _read_cpuinfo(cpuinfo_path)
    isa = cpuinfo.get("isa", cpuinfo.get("isa extensions", "")).lower()
    extensions = _riscv_extensions(isa) if machine.startswith("riscv") else []
    rvv = any(token == "v" or token.startswith(("zve", "zv")) for token in extensions)
    return {
        "system": platform.system().lower(), "machine": machine, "machine_raw": machine_raw,
        "word_bits": struct.calcsize("P") * 8, "is_64_bit": struct.calcsize("P") * 8 == 64,
        "riscv_isa": isa or None, "riscv_extensions": extensions,
        "rvv_reported": rvv if machine.startswith("riscv") else None,
        "cpuinfo_available": bool(cpuinfo), "execution_policy": "portable-cpu-first",
        "vulkan": "optional-runtime-probe",
    }