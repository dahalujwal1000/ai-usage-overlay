"""Installation and input handlers for Claude quota and Codex permission hooks."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time

import broker

SCRIPT = Path(__file__).resolve()
SNAPSHOT = broker.DIRECTORY / "claude-quota.json" if os.name == "nt" else SCRIPT.with_name("claude-quota.json")


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as temp:
        json.dump(value, temp, indent=2)
        temp.write("\n")
    os.replace(temp.name, path)


def install(provider):
    if provider == "codex":
        path = Path.home() / ".codex/hooks.json"
    else:
        path = Path.home() / ".claude/settings.json"
    settings = json.loads(path.read_text()) if path.exists() else {}
    command = subprocess.list2cmdline([sys.executable, str(SCRIPT), provider]) if os.name == "nt" else shlex.join([sys.executable, str(SCRIPT), provider])
    if provider == "codex":
        entries = settings.setdefault("hooks", {}).setdefault("PermissionRequest", [])
        entry = {"hooks": [{"type": "command", "command": command, "timeout": 120}]}
        if entry not in entries:
            entries.append(entry)
    else:
        line = settings.get("statusLine")
        if line and line.get("command") != command:
            raise SystemExit("Existing Claude status line needs manual integration")
        settings["statusLine"] = {"type": "command", "command": command}
    save(path, settings)


def run(provider):
    data = json.load(sys.stdin)
    if provider == "claude":
        windows = []
        for key, label in (("five_hour", "5 hours"), ("seven_day", "Weekly")):
            window = (data.get("rate_limits") or {}).get(key) or {}
            if isinstance(window.get("used_percentage"), (int, float)):
                windows.append(dict(label=label, used_percent=window["used_percentage"], reset=window.get("resets_at")))
        save(SNAPSHOT, dict(windows=windows, updated=time.time()))
        print((data.get("model") or {}).get("display_name") or "Claude Code")
    elif provider == "codex":
        data["provider"] = "Codex"
        try:
            result = broker.call({"action": "request", "data": data}, timeout=115)
        except (OSError, ValueError):
            return
        if result.get("decision") in ("allow", "deny"):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                  "decision": {"behavior": result["decision"]}}}))


if __name__ == "__main__":
    if sys.argv[1] == "install":
        install(sys.argv[2])
    else:
        run(sys.argv[1])
