#!/usr/bin/env python3
"""Regression tests for the SIFO Flatpak cross-instance control channel."""
from __future__ import annotations

import os
import runpy
import signal
import socketserver
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


CONTROL = Path(__file__).resolve().parents[1] / "packaging/flatpak/bin/sifo-flatpak-control"


class FlatpakControlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sifo-flatpak-control-")
        self.root = Path(self.temp.name)
        self.socket_path = self.root / "control.sock"
        self.child = None
        self.daemon = None
        package = self.root / "sifo"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "cli.py").write_text(
            "import time\nwhile True: time.sleep(1)\n", encoding="utf-8"
        )

    def tearDown(self):
        for process in (self.child, self.daemon):
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
        self.temp.cleanup()

    def start_child(self, expected_server=True):
        if expected_server:
            command = [sys.executable, "-u", "-m", "sifo.cli", "ollama-native-serve"]
            env = {**os.environ, "PYTHONPATH": str(self.root)}
        else:
            command = [sys.executable, "-c", "import time; time.sleep(60)"]
            env = os.environ.copy()
        self.child = subprocess.Popen(
            command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        time.sleep(0.1)
        return self.child

    def start_daemon(self):
        self.daemon = subprocess.Popen(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if self.socket_path.exists():
                return
            if self.daemon.poll() is not None:
                self.fail("control daemon exited before creating its socket")
            time.sleep(0.05)
        self.fail("control daemon did not create its socket")

    def test_control_server_waits_for_stop_handler_before_socket_cleanup(self):
        control = runpy.run_path(str(CONTROL))
        server_type = control["_ControlServer"]
        self.assertTrue(issubclass(server_type, socketserver.UnixStreamServer))
        self.assertFalse(issubclass(server_type, socketserver.ThreadingMixIn))

    def test_linux_pidfd_api_is_available_for_safe_process_signalling(self):
        self.assertTrue(callable(getattr(os, "pidfd_open", None)))
        self.assertTrue(callable(getattr(signal, "pidfd_send_signal", None)))

    def test_pidfd_liveness_remains_valid_when_process_exits(self):
        control = runpy.run_path(str(CONTROL))
        child = self.start_child(expected_server=True)
        pidfd = os.pidfd_open(child.pid, 0)
        try:
            self.assertEqual(control["_pidfd_state"](pidfd), "running")
            child.terminate()
            child.wait(timeout=5)
            self.assertEqual(control["_pidfd_state"](pidfd), "stopped")
        finally:
            os.close(pidfd)

    def test_stop_signals_only_the_registered_sifo_server(self):
        self.start_child(expected_server=True)
        self.start_daemon()
        self.assertEqual(subprocess.call(
            [sys.executable, str(CONTROL), "status", "--socket", str(self.socket_path)]
        ), 0)
        self.assertEqual(subprocess.call(
            [sys.executable, str(CONTROL), "stop", "--socket", str(self.socket_path)]
        ), 0)
        self.child.wait(timeout=5)
        self.daemon.wait(timeout=5)
        self.assertFalse(self.socket_path.exists())

    def test_stop_treats_a_zombie_server_as_stopped(self):
        self.start_child(expected_server=True)
        self.start_daemon()
        self.child.terminate()
        deadline = time.monotonic() + 5
        zombie_seen = False
        while time.monotonic() < deadline:
            try:
                raw_stat = Path(f"/proc/{self.child.pid}/stat").read_text(encoding="ascii")
                fields = raw_stat[raw_stat.rfind(")") + 1 :].strip().split()
                zombie_seen = bool(fields and fields[0] == "Z")
            except FileNotFoundError:
                break
            if zombie_seen:
                break
            time.sleep(0.02)
        self.assertTrue(zombie_seen, "terminated child did not enter the expected zombie state")
        result = subprocess.run(
            [sys.executable, str(CONTROL), "stop", "--socket", str(self.socket_path)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.daemon.wait(timeout=5)
        self.assertFalse(self.socket_path.exists())

    def test_daemon_sigterm_cleans_socket_and_releases_lock(self):
        self.start_child(expected_server=True)
        self.start_daemon()
        first_daemon = self.daemon
        first_daemon.terminate()
        first_daemon.wait(timeout=5)
        self.assertFalse(self.socket_path.exists())

        self.daemon = None
        self.start_daemon()
        self.assertEqual(subprocess.call(
            [sys.executable, str(CONTROL), "status", "--socket", str(self.socket_path)]
        ), 0)
        stopped = subprocess.run(
            [sys.executable, str(CONTROL), "stop", "--socket", str(self.socket_path)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(stopped.returncode, 0, stopped.stdout + stopped.stderr)
        self.child.wait(timeout=5)
        self.daemon.wait(timeout=5)
        self.assertFalse(self.socket_path.exists())

    def test_refuses_to_replace_a_regular_file_at_socket_path(self):
        self.socket_path.write_text("preserve me", encoding="utf-8")
        self.start_child(expected_server=True)
        result = subprocess.run(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.socket_path.read_text(encoding="utf-8"), "preserve me")

    def test_second_daemon_cannot_replace_the_active_socket(self):
        self.start_child(expected_server=True)
        self.start_daemon()
        second = subprocess.run(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(second.returncode, 0)
        self.assertTrue(self.socket_path.exists())
        self.assertEqual(subprocess.call(
            [sys.executable, str(CONTROL), "status", "--socket", str(self.socket_path)]
        ), 0)

    def test_stop_fails_closed_when_control_socket_is_unavailable(self):
        result = subprocess.run(
            [sys.executable, str(CONTROL), "stop", "--socket", str(self.socket_path)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Cannot confirm that SIFO AI is stopped", result.stderr)

    def test_startup_reservation_prevents_duplicate_server_spawns(self):
        self.daemon = subprocess.Popen(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self.socket_path.exists():
            if self.daemon.poll() is not None:
                self.fail("reservation daemon exited before creating its socket")
            time.sleep(0.05)
        self.assertTrue(self.socket_path.exists())
        self.assertEqual(subprocess.call(
            [sys.executable, str(CONTROL), "status", "--socket", str(self.socket_path)]
        ), 0, "STARTING endpoint must count as an active reservation")

        second = subprocess.run(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(second.returncode, 0, "second launcher must not acquire the reservation")

        self.start_child(expected_server=True)
        attached = subprocess.run(
            [sys.executable, str(CONTROL), "attach", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(attached.returncode, 0, attached.stdout + attached.stderr)
        duplicate_attach = subprocess.run(
            [sys.executable, str(CONTROL), "attach", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(duplicate_attach.returncode, 0)

        stopped = subprocess.run(
            [sys.executable, str(CONTROL), "stop", "--socket", str(self.socket_path)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(stopped.returncode, 0, stopped.stdout + stopped.stderr)
        self.child.wait(timeout=5)
        self.daemon.wait(timeout=5)
        self.assertFalse(self.socket_path.exists())

    def test_control_daemon_refuses_to_attach_an_unrelated_process(self):
        self.start_child(expected_server=False)
        result = subprocess.run(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a running SIFO server", result.stderr)
        self.assertFalse(self.socket_path.exists())
        self.assertIsNone(self.child.poll())

    def test_attach_refuses_an_unrelated_process(self):
        self.daemon = subprocess.Popen(
            [sys.executable, str(CONTROL), "serve", "--socket", str(self.socket_path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self.socket_path.exists():
            if self.daemon.poll() is not None:
                self.fail("reservation daemon exited before creating its socket")
            time.sleep(0.05)
        self.start_child(expected_server=False)
        result = subprocess.run(
            [sys.executable, str(CONTROL), "attach", "--socket", str(self.socket_path),
             "--pid", str(self.child.pid)],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a running SIFO server", result.stderr)
        self.assertTrue(self.socket_path.exists())
        self.assertIsNone(self.child.poll())


class FlatpakCrossInstanceTests(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("SIFO_FLATPAK_CROSS_INSTANCE") == "1",
        "requires the workflow-installed SIFO Flatpak",
    )
    def test_stop_from_a_second_flatpak_pid_namespace(self):
        app_id = os.environ.get("APP_ID", "io.github.realsifocopypaste333.SifoAI")
        runtime_value = subprocess.check_output(
            ["flatpak", "run", "--command=sh", app_id, "-c", 'printf "%s" "$XDG_RUNTIME_DIR"'],
            text=True, timeout=20,
        ).strip()
        runtime_dir = Path(runtime_value)
        socket_path = runtime_dir / "app" / app_id / "flatpak-control-integration.sock"
        setup = subprocess.run(
            ["flatpak", "run", "--command=python3", app_id, "-c",
             "import os,pathlib; p=pathlib.Path(os.environ['XDG_DATA_HOME'])/'sifo-flatpak-control-test/sifo'; p.mkdir(parents=True,exist_ok=True); (p/'__init__.py').write_text(''); (p/'cli.py').write_text('import time\\nwhile True: time.sleep(1)\\n')"],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(setup.returncode, 0, setup.stderr)
        launch_script = (
            'export PYTHONPATH="$XDG_DATA_HOME/sifo-flatpak-control-test"; '
            'sock="$XDG_RUNTIME_DIR/app/$FLATPAK_ID/flatpak-control-integration.sock"; '
            'ctl=""; child=""; '
            'cleanup(){ [ -n "$child" ] && kill -TERM "$child" 2>/dev/null || true; '
            '[ -n "$ctl" ] && kill -TERM "$ctl" 2>/dev/null || true; '
            '[ -n "$child" ] && wait "$child" 2>/dev/null || true; '
            '[ -n "$ctl" ] && wait "$ctl" 2>/dev/null || true; child=""; ctl=""; }; '
            'trap "cleanup; exit 0" HUP INT TERM; trap cleanup EXIT; '
            'sifo-flatpak-control serve --socket "$sock" & ctl=$!; '
            'for i in $(seq 1 100); do [ -S "$sock" ] && break; sleep 0.05; done; '
            'python3 -u -m sifo.cli ollama-native-serve & child=$!; '
            'sifo-flatpak-control attach --socket "$sock" --pid "$child" || exit 1; '
            'wait "$child"; child=""; wait "$ctl"; ctl=""'
        )
        first_instance = subprocess.Popen(
            ["flatpak", "run", "--command=sh", app_id, "-c", launch_script],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and not socket_path.exists():
                if first_instance.poll() is not None:
                    self.fail("first Flatpak instance exited before exposing its control socket")
                time.sleep(0.1)
            self.assertTrue(socket_path.exists(), "first Flatpak instance did not create its control socket")
            stopped = subprocess.run(
                ["flatpak", "run", "--command=sifo-flatpak-control", app_id,
                 "stop", "--socket", str(socket_path)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(stopped.returncode, 0, stopped.stdout + stopped.stderr)
            first_instance.wait(timeout=15)
            self.assertFalse(socket_path.exists(), "control socket remained after server shutdown")
        finally:
            if first_instance.poll() is None:
                first_instance.terminate()
                try:
                    first_instance.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    first_instance.kill()
                    first_instance.wait(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
