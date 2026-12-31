from pathlib import Path


def test_installer_restarts_existing_webchat_after_refreshing_package():
    root = Path(__file__).resolve().parents[1]
    installer = (root / "packaging" / "install.sh").read_text(encoding="utf-8")

    package_refresh = installer.index(
        '"$SIFO_HOME/venv/bin/python" -m pip install '
        '--disable-pip-version-check --no-cache-dir --no-deps '
        '--force-reinstall "$ROOT"'
    )
    restart_section = installer.index('say "7/7 · Restart SIFO')
    stop_service = installer.index('"$SIFO_HOME/bin/stop.sh"', restart_section)
    start_service = installer.index('"$SIFO_HOME/bin/start.sh"', restart_section)

    assert package_refresh < restart_section < stop_service < start_service
    assert '|| die "Could not safely stop the previous SIFO process' in installer
