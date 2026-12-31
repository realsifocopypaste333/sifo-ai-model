from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_websearch_extra_pins_full_direct_search_stack():
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    extra = next(line for line in project.splitlines() if line.startswith("websearch ="))
    assert "ddgs>=9.0" in extra
    assert "yt-dlp[default,deno]>=2026.12.12" in extra
    assert "requests>=2.31" in extra
    assert "py7zr>=0.22" in extra
    attachments = next(line for line in project.splitlines() if line.startswith("attachments ="))
    assert "pypdf>=5.0" in attachments
    assert "openpyxl>=3.1" in attachments
    assert "python-pptx>=1.0" in attachments


def test_installer_smoke_checks_search_provider_runtime_and_archive_support():
    installer = (ROOT / "packaging" / "install.sh").read_text(encoding="utf-8")
    assert '"$ROOT[import,inference,vulkan,websearch,attachments]"' in installer
    for dependency in ('"ddgs"', '"yt-dlp"', '"yt-dlp-ejs"', '"deno"', '"py7zr"', '"requests"'):
        assert dependency in installer
    assert "direct web/media search dependency check: PASS" in installer

def test_installer_checks_the_refreshed_search_status_runtime():
    installer = (ROOT / "packaging" / "install.sh").read_text(encoding="utf-8")
    assert "DIRECT_SEARCH_PROVIDER_TIMEOUT_SECONDS" in installer
    assert "direct search timeout/status runtime check: PASS" in installer
    wrapper = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'exec bash "$INSTALLER" "$@"' in wrapper
    assert '[[ -r "$INSTALLER" ]]' in wrapper
