"""Regression checks for streamed provider records and quota rollover."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import detect
import usage


class SyncTests(unittest.TestCase):
    def test_split_message_and_updated_counts(self):
        def record(tokens):
            return json.dumps({"type": "assistant", "message": {
                "id": "one", "usage": {"output_tokens": tokens},
            }})

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            log = usage.SessionLog()
            path.write_text(record(5) + "\n" + record(10)[:18])
            log.read(path, log.claude)
            self.assertEqual(log.total, 5)
            with path.open("a") as stream:
                stream.write(record(10)[18:] + "\n")
            log.read(path, log.claude)
            self.assertEqual(log.total, 10)
            path.write_text(record(2) + "\n")
            log.read(path, log.claude)
            self.assertEqual(log.total, 2)

    def test_newest_quota_expires_and_window_resets(self):
        limits = {"primary": {"window_minutes": 300, "used_percent": 85, "resets_at": 1200}}
        account = {"primary": {"windowDurationMins": 300, "usedPercent": 30, "resetsAt": 1200}}
        snapshot = {"Codex": {"limits": (990, limits)}}
        monitor = detect.Monitor()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(detect, "STATE", Path(folder) / "state.json"),
            patch.object(detect, "codex_limits", (980, account)),
            patch.object(detect, "detect_processes", return_value={"codex"}),
            patch.object(usage, "collect", return_value=snapshot),
            patch.object(detect.time, "time", return_value=1000) as clock,
        ):
            def read():
                monitor.publish()
                state = json.loads(detect.STATE.read_text())
                return next(item for item in state["providers"] if item["name"] == "Codex")

            self.assertEqual(read()["windows"][0]["used_percent"], 85)
            read()
            self.assertEqual(monitor.sequence, 1)
            clock.return_value = 1201
            self.assertFalse(read()["windows"])
            limits["primary"]["resets_at"] = 2600
            snapshot["Codex"]["limits"] = (1201, limits)
            self.assertTrue(read()["windows"])
            self.assertEqual(monitor.sequence, 2)
            clock.return_value = 1802
            self.assertIn("stale", read()["quota_status"])

    def test_first_message_wakes_once_after_idle(self):
        monitor = detect.Monitor()
        snapshot = {"Codex": {}}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(detect, "STATE", Path(folder) / "state.json"),
            patch.object(detect, "detect_processes", return_value={"codex"}),
            patch.object(usage, "collect", return_value=snapshot),
        ):
            monitor.publish()
            self.assertEqual(monitor.sequence, 0)
            snapshot["Codex"]["event_id"] = "first"
            monitor.publish()
            self.assertEqual(monitor.sequence, 1)
            snapshot["Codex"].clear()
            monitor.publish()
            snapshot["Codex"]["event_id"] = "first"
            monitor.publish()
            self.assertEqual(monitor.sequence, 1)
