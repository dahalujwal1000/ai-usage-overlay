"""Exercise the watcher without starting a desktop app."""
import unittest
from unittest.mock import Mock, patch

import start


class WatchTests(unittest.TestCase):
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
