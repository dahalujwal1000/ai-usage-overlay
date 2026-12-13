import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import detect
import usage


class CompletionTests(unittest.TestCase):
    def test_only_final_turns_count(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "session.jsonl"
            def check(provider, record):
                record["timestamp"] = "1970-01-01T00:16:40Z"
                data = (json.dumps(record) + "\n").encode()
                path.write_bytes(data)
                return usage.completion_time(path, len(data), provider)

            codex = {"type": "event_msg", "payload": {"type": "item_completed"}}
            self.assertIsNone(check("Codex", codex))
            codex["payload"]["type"] = "task_complete"
            self.assertEqual(check("Codex", codex), 1000)
            codex["payload"].update(root_turn_id="a", turn_id="b")
            self.assertIsNone(check("Codex", codex))
            claude = {"type": "assistant", "message": {"stop_reason": "tool_use"}}
            self.assertIsNone(check("Claude Code", claude))
            claude["message"]["stop_reason"] = "end_turn"
            self.assertEqual(check("Claude Code", claude), 1000)
            claude["isSidechain"] = True
            self.assertIsNone(check("Claude Code", claude))

    def test_done_expires_without_replaying_history(self):
        snapshot = {"Codex": {"completed_at": 999}}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(detect, "STATE", Path(folder) / "state.json"),
            patch.object(detect, "detect_processes", return_value={"codex"}),
            patch.object(usage, "collect", return_value=snapshot),
            patch.object(detect.time, "time", return_value=1000) as clock,
        ):
            monitor = detect.Monitor()
            def done():
                monitor.publish()
                return [item["name"] for item in monitor.previous["providers"] if item.get("done")]

            self.assertEqual(done(), [])
            snapshot["Codex"]["completed_at"] = 1001
            clock.return_value = 1002
            self.assertEqual(done(), ["Codex"])
            clock.return_value = 1007
            self.assertEqual(done(), [])
