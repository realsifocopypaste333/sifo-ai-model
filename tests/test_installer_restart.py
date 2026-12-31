from pathlib import Path


def test_installer_restarts_tracked_sifo_process_after_refreshing_package():
    installer = Path(__file__).resolve().parents[1] / "packaging" / "install.sh"
    script = installer.read_text(encoding="utf-8")

    restart_step = script.split(
        'say "7/7 · Restart SIFO and open your default browser"', maxsplit=1
    )
    assert len(restart_step) == 2
    restart_step = restart_step[1].split('WEB_HOST=', maxsplit=1)[0]

    stop_guard = 'if [[ -s "$SIFO_HOME/run/webchat.pid" ]]; then'
    stop_command = '"$SIFO_HOME/bin/stop.sh"'
    start_command = '"$SIFO_HOME/bin/start.sh"'

    assert stop_guard in restart_step
    assert stop_command in restart_step
    assert start_command in restart_step
    assert restart_step.index(stop_guard) < restart_step.index(stop_command)
    assert restart_step.index(stop_command) < restart_step.index(start_command)
