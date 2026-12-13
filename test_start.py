"""Exercise the watcher without starting a desktop app."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import detect
import start


class WatchTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "uses Linux process records")
    def test_codex_servers_do_not_keep_panel_open(self):
        with tempfile.TemporaryDirectory() as directory:
            def process(pid, *args):
                path = Path(directory) / str(pid)
                path.mkdir()
                (path / "comm").write_text("codex\n")
                (path / "cmdline").write_bytes(b"\0".join((b"/bin/codex", *args, b"")))
                return path

            server = process(1, b"app-server", b"--listen", b"unix://", b"--managed-daemon")
            updater = process(2, b"app-server", b"daemon", b"pid-update-loop")
            terminal = process(3)
            with patch.object(Path, "iterdir", side_effect=[
                [server, updater, terminal], [server, updater]
            ]):
                self.assertEqual(detect.detect_processes(), {"codex"})
                self.assertEqual(detect.detect_processes(), set())

    def test_shared_panel_stops_and_restarts(self):
        sessions = [set(), {"opencode"}, {"claude"}, {"claude", "codex"},
                    {"codex"}, set(), {"codex"}, set(), set(), {"claude-code"}]
        first, second = Mock(), Mock()
        first.poll.return_value = second.poll.return_value = None
        with (
            patch("detect.detect_processes", side_effect=sessions),
            patch("start.subprocess.Popen", side_effect=[first, second]) as launch,
            patch("start.time.sleep") as sleep,
        ):
            counts = []
            sleep.side_effect = lambda _: counts.append((launch.call_count, first.terminate.call_count))
            with self.assertRaises(StopIteration):
                start.watch()
            self.assertEqual(counts, [(0, 0)] * 2 + [(1, 0)] * 6 + [(1, 1), (2, 1)])
            first.wait.assert_called_once()
            second.wait.assert_called_once()
