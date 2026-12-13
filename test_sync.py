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

    def test_first_message_creates_one_notice_after_idle(self):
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

    def test_partial_quota_merge_and_expiry(self):
        account = {"primary": {"windowDurationMins": 300, "usedPercent": 10},
                   "secondary": {"windowDurationMins": 10080, "usedPercent": 50}}
        log = {"primary": {"window_minutes": 300, "used_percent": 90}}
        item = {}
        detect.merge_codex_quota(item, [(990, log), (900, account)], 1000)
        self.assertEqual([w["used_percent"] for w in item["windows"]], [90, 50])
        detect.merge_codex_quota(item, [(990, log), (900, account)], 1501)
        self.assertEqual([w["used_percent"] for w in item["windows"]], [90])

    def test_open_does_not_hide_alert_and_recovery_rearms(self):
        monitor = detect.Monitor()
        primary = {"window_minutes": 300, "used_percent": 96}
        data = {"Codex": {"limits": (990, {"primary": primary})}}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(detect, "STATE", Path(folder) / "state.json"),
            patch.object(detect, "detect_processes", return_value=set()) as processes,
            patch.object(detect, "codex_limits", None),
            patch.object(usage, "collect", return_value=data),
            patch.object(detect.time, "time", return_value=1000),
        ):
            monitor.publish()
            processes.return_value = {"codex"}
            monitor.publish()
            self.assertIn("4% remaining", monitor.notice)
            primary["used_percent"] = 93
            monitor.publish()
            self.assertEqual(monitor.sequence, 1)
            primary["used_percent"] = 1
            monitor.publish()
            primary["used_percent"] = 81
            monitor.publish()
            self.assertEqual(monitor.sequence, 2)

    def test_unrelated_durations_do_not_populate_standard_windows(self):
        item = {"windows": [{"label": "75 min", "used_percent": 80}]}
        self.assertFalse(usage.quota_window(item))
        self.assertFalse(usage.quota_window(item, weekly=True))

    def test_rust_and_python_agree_across_large_log_boundary(self):
        if not usage.READER.is_file():
            self.skipTest("Build overlay-reader to exercise native parity")
        record = {"type": "event_msg", "timestamp": "2026-01-01T00:00:00Z",
                  "payload": {"type": "token_count",
                              "info": {"total_token_usage": {"total_tokens": 1024}},
                              "rate_limits": {"limit_id": "codex", "secondary": {"used_percent": 25}}}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            data = json.dumps({"payload": {"type": "message", "content": "a" * 200000}})
            path.write_bytes((data + "\n" + json.dumps(record) + "\n{").encode())
            native = usage.SessionLog()
            with path.open("rb") as stream:
                native.read_native(stream, native.codex)
            fallback = usage.SessionLog()
            with patch.object(usage, "READER", Path(folder) / "missing"):
                fallback.read(path, fallback.codex)
            self.assertEqual(native.total, 1024)
            self.assertEqual(native.offset, path.stat().st_size - 1)
            self.assertEqual(native.limits, fallback.limits)
