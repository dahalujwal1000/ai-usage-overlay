"""Approvals need a hook in each tool's settings. Check detection and one-click setup."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import broker
import claude_hook
import connections
import overlay
import provider_hooks


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def write(self, name, value):
        path = self.home / connections.SETTINGS[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value))
        return path

    def commands(self, name):
        settings = json.loads((self.home / connections.SETTINGS[name]).read_text())
        return [hook["command"] for entry in settings["hooks"]["PermissionRequest"] for hook in entry["hooks"]]

    def test_fresh_install_reports_missing_approvals_until_connected(self):
        for name in connections.SETTINGS:
            with self.subTest(name):
                self.assertTrue(connections.approvals_missing(name))
                connections.connect(name)
                self.assertFalse(connections.approvals_missing(name))
                connections.connect(name)
                self.assertEqual(len(self.commands(name)), 1)

    def test_quota_status_line_alone_does_not_count_as_connected(self):
        self.write("Claude Code", {"statusLine": {"type": "command", "command": "python3 provider_hooks.py claude"}})
        self.assertTrue(connections.approvals_missing("Claude Code"))

    def test_connect_replaces_deleted_install_and_keeps_other_settings(self):
        other = {"type": "command", "command": "notify-send hi"}
        stale = {"type": "command", "command": "python3 /gone/broker.py hook"}
        self.write("Claude Code", {"model": "opus", "hooks": {"PermissionRequest": [{"matcher": "Bash", "hooks": [other, stale]}]}})
        self.assertTrue(connections.approvals_missing("Claude Code"))
        connections.connect("Claude Code")
        commands = self.commands("Claude Code")
        self.assertIn(other["command"], commands)
        self.assertNotIn(stale["command"], commands)
        self.assertEqual(json.loads((self.home / ".claude/settings.json").read_text())["model"], "opus")

    def test_connect_leaves_invalid_settings_untouched(self):
        path = self.write("Claude Code", "{broken")
        self.assertTrue(connections.approvals_missing("Claude Code"))
        with self.assertRaises(ValueError):
            connections.connect("Claude Code")
        self.assertEqual(path.read_text(), "{broken")

    def test_malformed_settings_are_reported_and_never_rewritten(self):
        for value in ([], {"hooks": None}, {"hooks": []}, {"hooks": {"PermissionRequest": None}},
                      {"hooks": {"PermissionRequest": ["text"]}}, {"hooks": {"PermissionRequest": [{"hooks": ["text"]}]}}):
            with self.subTest(value):
                path = self.write("Claude Code", value)
                self.assertTrue(connections.approvals_missing("Claude Code"))
                with self.assertRaises((ValueError, AttributeError, TypeError)):
                    connections.connect("Claude Code")
                self.assertEqual(json.loads(path.read_text()), value)

    def test_hooks_from_command_line_installers_are_recognised(self):
        for name, command in (("Claude Code", claude_hook.COMMAND), ("Codex", provider_hooks.hook_command("codex"))):
            self.write(name, {"hooks": {"PermissionRequest": [{"hooks": [{"type": "command", "command": command}]}]}})
            self.assertFalse(connections.approvals_missing(name))

    def test_script_paths_with_spaces_and_unreadable_commands(self):
        script = self.home / "my apps" / "broker.py"
        script.parent.mkdir()
        script.touch()
        self.assertEqual(connections.overlay_script("Claude Code", f'python3 "{script}" hook'), script)
        self.assertIsNone(connections.overlay_script("Claude Code", "echo 'unclosed"))
        self.assertIsNone(connections.overlay_script("Claude Code", None))

    @unittest.skipUnless(os.name == "posix", "uses symbolic links")
    def test_symlinked_settings_stay_linked(self):
        target = self.home / "dotfiles.json"
        target.write_text("{}")
        link = self.home / connections.SETTINGS["Claude Code"]
        link.parent.mkdir()
        link.symlink_to(target)
        connections.connect("Claude Code")
        self.assertTrue(link.is_symlink())
        self.assertIn("PermissionRequest", target.read_text())

    @unittest.skipUnless(os.name == "posix", "Windows covers this in smoke.py")
    def test_connected_hook_opens_panel_and_returns_decision(self):
        runtime = self.home / "run"
        with patch.object(broker, "DIRECTORY", runtime / "ai-usage-overlay"), \
                patch.object(broker, "SOCKET", runtime / "ai-usage-overlay/approvals.sock"):
            threading.Thread(target=broker.serve, daemon=True).start()
            for name in connections.SETTINGS:
                connections.connect(name)
                for decision in ("allow", "deny"):
                    with self.subTest(name=name, decision=decision):
                        self.check_decision(self.commands(name)[0], name, decision, runtime)

    def check_decision(self, command, name, decision, runtime):
        hook = subprocess.Popen(command, shell=True, env={**os.environ, "XDG_RUNTIME_DIR": str(runtime)},
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        hook.stdin.write(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
        hook.stdin.close()
        panel = overlay.Overlay()
        panel.window = Mock()
        panel.render = Mock()
        deadline = time.monotonic() + 10
        while not panel.expanded and time.monotonic() < deadline:
            panel.refresh()
            time.sleep(0.05)
        self.assertTrue(panel.expanded)
        self.assertEqual(panel.approvals[0]["provider"], name)
        panel.reply(None, panel.approvals[0]["id"], decision)
        self.assertEqual(hook.wait(timeout=10), 0)
        with hook.stdout:
            reply = json.load(hook.stdout)
        self.assertEqual(reply["hookSpecificOutput"]["decision"]["behavior"], decision)
        panel.refresh()
        self.assertFalse(panel.expanded)

    def test_tools_without_a_hook_installer_are_not_flagged(self):
        self.assertFalse(connections.approvals_missing("OpenCode"))


class ConnectButtonTests(unittest.TestCase):
    def test_button_reports_success_and_failure(self):
        panel = overlay.Overlay()
        panel.render = Mock()
        with patch.object(overlay.connections, "connect") as connect:
            panel.connect_approvals(None, "Codex")
            self.assertIn("/hooks", panel.connection_notes["Codex"])
            connect.side_effect = ValueError("bad json")
            panel.connect_approvals(None, "Claude Code")
            self.assertIn("settings.json", panel.connection_notes["Claude Code"])
        self.assertEqual(panel.render.call_count, 2)

    def test_usage_updates_do_not_rebuild_the_button(self):
        panel = overlay.Overlay()
        panel.connection_box = Mock()
        panel.connection_box.get_children.return_value = []
        panel.connection_state = None
        panel.connection_card = Mock()
        with patch.object(overlay.connections, "approvals_missing", return_value=True) as missing:
            panel.update_connections(["Claude Code"])
            panel.update_connections(["Claude Code"])
            self.assertEqual(panel.connection_card.call_count, 1)
            missing.return_value = False
            panel.update_connections(["Claude Code"])
            self.assertEqual(panel.connection_state, [])


if __name__ == "__main__":
    unittest.main()
