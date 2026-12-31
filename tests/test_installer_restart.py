import os
import subprocess
import sys
import time
from pathlib import Path


def _start_fake_sifo(home: Path, *, include_sifo_home: bool = True, command: str = "ollama-native-serve"):
    sifo_home = home / ".local" / "share" / "sifo"
    executable = sifo_home / "venv" / "bin" / "sifo"
    database = sifo_home / "models" / "olmo3-native.sqlite3"
    executable.parent.mkdir(parents=True)
    database.parent.mkdir(parents=True)
    executable.write_text(
        f"#!{sys.executable}\n"
        "import time\n"
        "while True:\n"
        "    time.sleep(1)\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)

    process_env = os.environ.copy()
    process_env["HOME"] = str(home)
    if include_sifo_home:
        process_env["SIFO_HOME"] = str(sifo_home)
    else:
        process_env.pop("SIFO_HOME", None)

    process = subprocess.Popen(
        [str(executable), command, "--db", str(database)],
        env=process_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        if process.poll() is not None:
            raise AssertionError("fake SIFO process exited before the stop test could inspect it")
        cmdline = Path(f"/proc/{process.pid}/cmdline")
        if cmdline.exists() and str(executable).encode() in cmdline.read_bytes():
            break
        time.sleep(0.01)
    else:
        process.terminate()
        process.wait(timeout=5)
        raise AssertionError("fake SIFO process did not appear in /proc")

    stop_env = os.environ.copy()
    stop_env["HOME"] = str(home)
    stop_env.pop("SIFO_HOME", None)
    pidfile = sifo_home / "run" / "webchat.pid"
    return process, stop_env, pidfile


def _run_stop(stop_env):
    stop_script = Path(__file__).resolve().parents[1] / "packaging" / "stop.sh"
    return subprocess.run(
        ["bash", str(stop_script)],
        env=stop_env,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


def _terminate_if_running(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def test_installer_always_calls_guarded_stop_helper_before_start():
    installer = Path(__file__).resolve().parents[1] / "packaging" / "install.sh"
    script = installer.read_text(encoding="utf-8")

    restart_step = script.split(
        'say "7/7 · Restart SIFO and open your default browser"', maxsplit=1
    )
    assert len(restart_step) == 2
    restart_step = restart_step[1].split('WEB_HOST=', maxsplit=1)[0]

    stop_command = '"$SIFO_HOME/bin/stop.sh"'
    start_command = '"$SIFO_HOME/bin/start.sh"'

    assert stop_command in restart_step
    assert start_command in restart_step
    assert 'if [[ -s "$SIFO_HOME/run/webchat.pid" ]]' not in restart_step
    assert restart_step.index(stop_command) < restart_step.index(start_command)


def test_stop_discovers_and_stops_sifo_when_pidfile_is_missing(tmp_path):
    process, stop_env, pidfile = _start_fake_sifo(tmp_path)
    try:
        assert not pidfile.exists()
        result = _run_stop(stop_env)
        assert result.returncode == 0, result.stderr + result.stdout
        assert f"Discovered SIFO server without a PID file (PID {process.pid})." in result.stdout
        assert "SIFO stopped successfully" in result.stdout
        process.wait(timeout=5)
        assert not pidfile.exists()
    finally:
        _terminate_if_running(process)


def test_stop_stops_verified_sifo_when_pidfile_is_present(tmp_path):
    process, stop_env, pidfile = _start_fake_sifo(tmp_path)
    try:
        pidfile.parent.mkdir(parents=True, exist_ok=True)
        pidfile.write_text(f"{process.pid}\n", encoding="utf-8")
        result = _run_stop(stop_env)
        assert result.returncode == 0, result.stderr + result.stdout
        assert "Sending SIGTERM to verified SIFO PID" in result.stdout
        assert "SIFO stopped successfully" in result.stdout
        process.wait(timeout=5)
        assert not pidfile.exists()
    finally:
        _terminate_if_running(process)


def test_stop_does_not_kill_lookalike_process_without_sifo_home_environment(tmp_path):
    process, stop_env, pidfile = _start_fake_sifo(
        tmp_path, include_sifo_home=False
    )
    try:
        result = _run_stop(stop_env)
        assert result.returncode == 0, result.stderr + result.stdout
        assert "No matching SIFO server process found" in result.stdout
        assert process.poll() is None
        assert not pidfile.exists()
    finally:
        _terminate_if_running(process)


def test_stop_does_not_kill_process_with_unrecognized_server_command(tmp_path):
    process, stop_env, pidfile = _start_fake_sifo(
        tmp_path, command="unrelated-command"
    )
    try:
        result = _run_stop(stop_env)
        assert result.returncode == 0, result.stderr + result.stdout
        assert "No matching SIFO server process found" in result.stdout
        assert process.poll() is None
        assert not pidfile.exists()
    finally:
        _terminate_if_running(process)

def test_stop_recovers_when_pidfile_points_to_a_reused_unrelated_pid(tmp_path):
    process, stop_env, pidfile = _start_fake_sifo(tmp_path)
    unrelated = subprocess.Popen(
        ["sleep", "30"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        pidfile.parent.mkdir(parents=True, exist_ok=True)
        pidfile.write_text(f"{unrelated.pid}\\n", encoding="utf-8")

        result = _run_stop(stop_env)

        assert result.returncode == 0, result.stderr + result.stdout
        assert "discarding the stale PID file" in result.stdout
        assert f"Discovered SIFO server without a PID file (PID {process.pid})." in result.stdout
        assert "SIFO stopped successfully" in result.stdout
        process.wait(timeout=5)
        assert unrelated.poll() is None, "stop helper must never signal the unrelated reused-PID process"
        assert not pidfile.exists()
    finally:
        _terminate_if_running(process)
        _terminate_if_running(unrelated)
