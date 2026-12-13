"""Check panel expansion without creating a desktop window."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import overlay


class ExpansionTests(unittest.TestCase):
    def test_manual_open_survives_refresh_and_permission_cycle(self):
        panel = overlay.Overlay()
        panel.window = Mock()
        panel.render = Mock()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(overlay, "STATE_FILE", Path(folder) / "state.json"),
            patch.object(overlay.broker, "call", return_value=[]) as pending,
        ):
            panel.toggle()
            panel.tick()
            self.assertTrue(panel.expanded)
            pending.return_value = [{"id": "first"}]
            panel.tick()
            pending.return_value = []
            panel.tick()
            self.assertTrue(panel.expanded)
            panel.toggle()
            panel.tick()
            self.assertFalse(panel.expanded)

    def test_only_new_permission_requests_auto_expand_panel(self):
        panel = overlay.Overlay()
        panel.window = Mock()
        panel.render = Mock()
        self.assertFalse(panel.expanded)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(overlay, "STATE_FILE", Path(folder) / "state.json"),
            patch.object(overlay.broker, "call", return_value=[]) as pending,
        ):
            for notice in ("Codex session updated", "Claude Code opened", "Codex · 4% remaining"):
                overlay.STATE_FILE.write_text(json.dumps({"providers": [], "notice": notice}))
                panel.refresh()
                self.assertFalse(panel.expanded)
                self.assertEqual(panel.state["notice"], notice)
            panel.window.show.assert_not_called()

            pending.return_value = [{"id": "first"}]
            panel.refresh()
            self.assertTrue(panel.expanded)
            panel.toggle()
            panel.refresh()
            self.assertFalse(panel.expanded)
            pending.return_value = [{"id": "first"}, {"id": "second"}]
            panel.refresh()
            self.assertTrue(panel.expanded)
            pending.return_value = []
            panel.tick()
            self.assertFalse(panel.expanded)
