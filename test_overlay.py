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


class PlacementTests(unittest.TestCase):
    def test_panel_is_placed_again_once_its_new_size_arrives(self):
        panel = overlay.Overlay()
        panel.window = Mock()
        monitor = panel.window.get_display.return_value.get_primary_monitor.return_value
        monitor.get_workarea.return_value = Mock(x=0, y=0, width=1280, height=900)
        panel.user_placed = False
        with patch.object(overlay.GLib, "idle_add", side_effect=lambda callback: callback()):
            panel.window.get_size.return_value = (88, 88)
            panel.track_move(panel.window, Mock(width=88, height=88))
            panel.window.move.assert_called_with(1172, 20)
            panel.window.get_size.return_value = (420, 667)
            panel.track_move(panel.window, Mock(width=420, height=667))
            panel.window.move.assert_called_with(840, 20)
            moves = panel.window.move.call_count
            panel.track_move(panel.window, Mock(width=420, height=667))
            self.assertEqual(panel.window.move.call_count, moves)
