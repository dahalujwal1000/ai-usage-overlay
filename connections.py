"""Detect and register the permission hooks that send approvals to the overlay."""
import json
import os
from pathlib import Path
import shlex

import claude_hook
import provider_hooks

SETTINGS = {"Claude Code": ".claude/settings.json", "Codex": ".codex/hooks.json"}
SCRIPTS = {"Claude Code": "broker.py", "Codex": "provider_hooks.py"}
NEXT_STEP = {
    "Claude Code": "Approvals connected. Restart Claude Code to finish.",
    "Codex": "Approvals connected. Restart Codex, then review the hook with /hooks.",
}


def settings_path(name):
    return Path.home() / SETTINGS[name]


def overlay_script(name, command):
    """Return the overlay script a hook command runs, or None for other hooks."""
    try:
        words = shlex.split(str(command), posix=os.name != "nt")
    except ValueError:
        return None
    for word in words:
        path = Path(word.strip('"'))
        if path.name == SCRIPTS[name]:
            return path
    return None


def load(name):
    path = settings_path(name)
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(settings, dict):
        raise ValueError("Settings must be a JSON object")
    return settings


def approvals_missing(name):
    """True when no installed hook points at an overlay script that still exists."""
    if name not in SETTINGS:
        return False
    try:
        entries = load(name).get("hooks", {}).get("PermissionRequest", [])
        scripts = [overlay_script(name, hook.get("command")) for entry in entries for hook in entry.get("hooks", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        return True
    return not any(script and script.is_file() for script in scripts)


def connect(name):
    """Register this installation's hook, replacing any earlier overlay hook."""
    settings = load(name)
    entries = settings.setdefault("hooks", {}).setdefault("PermissionRequest", [])
    for entry in entries:
        entry["hooks"] = [hook for hook in entry.get("hooks", []) if not overlay_script(name, hook.get("command"))]
    command = claude_hook.COMMAND if name == "Claude Code" else provider_hooks.hook_command("codex")
    entries[:] = [entry for entry in entries if entry["hooks"]]
    entries.append({"hooks": [{"type": "command", "command": command, "timeout": 120}]})
    provider_hooks.save(settings_path(name).resolve(), settings)
