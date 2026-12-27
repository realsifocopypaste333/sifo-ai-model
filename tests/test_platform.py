from sifo.platform import _riscv_extensions, detect_runtime_platform

def test_parse_rv64_single_and_multi_letter_extensions():
    assert _riscv_extensions("rv64imafdcv_zicsr_zifencei") == ["i", "m", "a", "f", "d", "c", "v", "zicsr", "zifencei"]

def test_parse_rvv_vector_subextensions():
    assert "zve64d" in _riscv_extensions("rv64imafdc_zve64d_zvl128b")

def test_non_riscv_isa_is_ignored():
    assert _riscv_extensions("x86_64") == []

def test_platform_diagnostics_are_portable(tmp_path, monkeypatch):
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("isa : rv64imafdcv_zicsr\nmodel name : test-cpu\n")
    monkeypatch.setattr("sifo.platform.platform.machine", lambda: "riscv64")
    result = detect_runtime_platform(cpuinfo)
    assert result["machine"] == "riscv64"
    assert result["riscv_isa"] == "rv64imafdcv_zicsr"
    assert result["rvv_reported"] is True
    assert result["execution_policy"] == "portable-cpu-first"

def test_platform_detection_handles_missing_procfs(tmp_path, monkeypatch):
    monkeypatch.setattr("sifo.platform.platform.machine", lambda: "aarch64")
    result = detect_runtime_platform(tmp_path / "missing-cpuinfo")
    assert result["machine"] == "aarch64"
    assert result["cpuinfo_available"] is False
    assert result["riscv_isa"] is None