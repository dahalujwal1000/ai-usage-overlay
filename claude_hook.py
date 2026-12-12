#!/usr/bin/env python3
"""Add or remove the overlay's Claude Code permission hook."""

import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

SETTINGS = Path.home() / ".claude" / "settings.json"
BROKER = Path(__file__).resolve().with_name("broker.py")
COMMAND = subprocess.list2cmdline([sys.executable, str(BROKER), "hook"]) if os.name == "nt" else f"python3 {shlex.quote(str(BROKER))} hook"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "remove"])
    args = parser.parse_args()
    SETTINGS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if SETTINGS.exists():
        settings = json.loads(SETTINGS.read_text())
    else:
        settings = {}
    hooks = settings.setdefault("hooks", {})
    entries = hooks.setdefault("PermissionRequest", [])
    for entry in entries:
        entry["hooks"] = [hook for hook in entry.get("hooks", []) if hook.get("command") != COMMAND]
    entries[:] = [entry for entry in entries if entry.get("hooks")]
    if args.action == "install":
        entries.append({"hooks": [{"type": "command", "command": COMMAND, "timeout": 120}]})
    if not entries:
        hooks.pop("PermissionRequest", None)
    if not hooks:
        settings.pop("hooks", None)
    with tempfile.NamedTemporaryFile("w", dir=SETTINGS.parent, delete=False) as output:
        json.dump(settings, output, indent=2, ensure_ascii=False)
        output.write("\n")
        temp = output.name
    os.chmod(temp, 0o600)
    os.replace(temp, SETTINGS)
    print(f"Claude Code hook {args.action} complete. Restart Claude Code to load settings.")


if __name__ == "__main__":
    main()
