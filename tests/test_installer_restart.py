from pathlib import Path


def test_installer_restarts_tracked_sifo_process_after_refreshing_package():
    installer = Path(__file__).resolve().parents[1] / "packaging" / "install.sh"
    script = installer.read_text(encoding="utf-8")

    stop_guard = 'if [[ -s "$SIFO_HOME/run/webchat.pid" ]]; then'
    stop_command = '"$SIFO_HOME/bin/stop.sh"'
    start_command = '"$SIFO_HOME/bin/start.sh"'

    assert stop_guard in script
    assert stop_command in script
    assert script.index(stop_guard) < script.index(stop_command)
    assert script.index(stop_command) < script.index(start_command)
