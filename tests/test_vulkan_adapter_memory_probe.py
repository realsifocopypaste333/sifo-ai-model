"""Regression tests for matching wgpu adapter IDs to Linux DRM VRAM counters."""

from pathlib import Path

from sifo.runtime import vulkan_backend


def _write_drm_device(root: Path, card: str, *, vendor: str, device: str,
                      total: int, used: int) -> Path:
    path = root / card / "device"
    path.mkdir(parents=True)
    (path / "vendor").write_text(vendor, encoding="ascii")
    (path / "device").write_text(device, encoding="ascii")
    (path / "mem_info_vram_total").write_text(str(total), encoding="ascii")
    (path / "mem_info_vram_used").write_text(str(used), encoding="ascii")
    return path


def test_wgpu_numeric_pci_ids_match_the_correct_linux_drm_gpu(monkeypatch, tmp_path):
    first = _write_drm_device(
        tmp_path, "card0", vendor="0x1002", device="0x73df",
        total=8 * 1024**3, used=7 * 1024**3,
    )
    selected = _write_drm_device(
        tmp_path, "card1", vendor="0x1002", device="0x73ff",
        total=12 * 1024**3, used=3 * 1024**3,
    )
    monkeypatch.setattr(vulkan_backend.sys, "platform", "linux")
    monkeypatch.setattr(
        vulkan_backend.Path, "glob",
        lambda _path, pattern: iter((first, selected)),
    )

    profile = vulkan_backend._probe_linux_vulkan_memory({
        "vendor": "AMD open-source Mesa driver",
        "device": "AMD Radeon RX test adapter",
        "vendor_id": 0x1002,
        "device_id": 0x73FF,
        "adapter_type": "DiscreteGpu",
    })

    assert profile == (
        12 * 1024**3,
        9 * 1024**3,
        "drm:" + str(selected),
    )


def test_wgpu_adapter_id_helpers_prefer_numeric_ids_and_parse_vendor_names():
    assert vulkan_backend._adapter_vendor_id({
        "vendor": "Intel open-source Mesa driver",
        "vendor_id": "0x8086",
    }) == 0x8086
    assert vulkan_backend._adapter_device_id({
        "device": "Intel UHD Graphics",
        "device_id": "0x46a6",
    }) == 0x46A6
    assert vulkan_backend._adapter_vendor_id({
        "vendor": "NVIDIA Corporation",
    }) == 0x10DE


def test_vulkan_probe_does_not_guess_between_same_vendor_gpus(monkeypatch, tmp_path):
    first = _write_drm_device(
        tmp_path, "card0", vendor="0x1002", device="0x73df",
        total=8 * 1024**3, used=2 * 1024**3,
    )
    second = _write_drm_device(
        tmp_path, "card1", vendor="0x1002", device="0x73ff",
        total=12 * 1024**3, used=3 * 1024**3,
    )
    monkeypatch.setattr(vulkan_backend.sys, "platform", "linux")
    monkeypatch.setattr(
        vulkan_backend.Path, "glob",
        lambda _path, pattern: iter((first, second)),
    )

    profile = vulkan_backend._probe_linux_vulkan_memory({
        "vendor": "AMD",
        "device": "AMD Radeon",
        "vendor_id": 0x1002,
        "adapter_type": "DiscreteGpu",
    })

    assert profile is None


def test_installer_reports_vulkan_probe_errors_as_compute_probe_failures():
    installer = (
        Path(__file__).resolve().parents[1] / "packaging" / "install.sh"
    ).read_text(encoding="utf-8")

    assert "WGPU_BACKEND_TYPE=Vulkan" in installer
    assert "Vulkan compute probe did not initialize" in installer
    assert "No usable Vulkan adapter was initialized" not in installer
    assert "See adapter and VRAM diagnostics above." in installer
