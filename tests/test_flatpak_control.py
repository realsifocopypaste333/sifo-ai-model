#!/usr/bin/env python3
"""Regression tests for the SIFO Flatpak cross-instance control channel."""
from __future__ import annotations

import os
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

    def test_stop_refuses_to_signal_an_unrelated_process(self):
        self.start_child(expected_server=False)
        self.start_daemon()
        result = subprocess.run(
            [sys.executable, str(CONTROL), "stop", "--socket", str(self.socket_path)],
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(self.child.poll())


if __name__ == "__main__":
    unittest.main(verbosity=2)
