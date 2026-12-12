#!/usr/bin/env python3
"""Publish the locally visible coding assistant processes for the overlay."""

import json
import os
import shutil
import selectors
import subprocess
import threading
from pathlib import Path
import time

DIRECTORY = Path(__file__).resolve().parent
import usage

STATE = DIRECTORY / "state.json"
codex_limits = None
PROVIDERS = {
    "Claude Code": {"claude", "claude-code"},
    "Codex": {"codex", "codex-tui"},
    "OpenCode": {"opencode"},
    "Antigravity": {"antigravity", "antigravity-ide", "agy"},
}


def detect_processes():
    names = set()
    for process in Path("/proc").iterdir():
        if not process.name.isdigit():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            comm = (process / "comm").read_text().strip().lower()
            arguments = (process / "cmdline").read_bytes().split(b"\0")
            if arguments and arguments[0]:
                exe = Path(os.fsdecode(arguments[0])).name.lower()
                if exe.startswith("codex-linux-sandbox"):
                    continue
                names.update((exe, comm))
        except (OSError, UnicodeError):
            continue
    return names


def refresh_codex():
    global codex_limits
    while True:
        process = None
        try:
            process = subprocess.Popen([shutil.which("codex") or str(Path.home() / ".local/bin/codex"), "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
            requests = [
                {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "usage-overlay", "version": "0.1"}, "capabilities": {}}},
                {"id": 2, "method": "account/rateLimits/read", "params": {}},
            ]
            def send(request):
                process.stdin.write((json.dumps(request) + "\n").encode())
            send(requests[0])
            selector = selectors.DefaultSelector()
            selector.register(process.stdout, selectors.EVENT_READ)
            buffer = b""
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if not selector.select(timeout=1):
                    continue
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    message = json.loads(line)
                    if message.get("id") == 1:
                        send({"method": "initialized"})
                        send(requests[1])
                    if message.get("id") == 2:
                        codex_limits = message.get("result", {}).get("rateLimits")
                        break
                else:
                    continue
                break
        except (OSError, ValueError):
            codex_limits = None
        finally:
            if process:
                if "selector" in locals():
                    selector.close()
                process.terminate()
                process.wait()
        time.sleep(300)


class Monitor:
    def __init__(self):
        self.events = {}
        self.active = None
        self.alerted = set()
        self.notice = None
        self.sequence = 0

    def notify(self, message):
        self.sequence += 1
        self.notice = message

    def publish(self):
        names = detect_processes()
        snapshots = usage.collect()
        current = set()
        providers = []
        for name, executables in PROVIDERS.items():
            running = bool(names & executables)
            item = dict(snapshots.get(name, {}), name=name, running=running)
            if name == "Claude Code":
                try:
                    snapshot = json.loads((DIRECTORY / "claude-quota.json").read_text())
                    if time.time() - snapshot["updated"] < 900:
                        item["windows"] = [w for w in snapshot["windows"] if not w.get("reset") or w["reset"] > time.time()]
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            providers.append(item)
            if running:
                current.add(name)
            if name == "Codex" and codex_limits:
                windows = []
                for key in ("primary", "secondary"):
                    window = codex_limits.get(key)
                    if window and window.get("usedPercent") is not None:
                        minutes = window.get("windowDurationMins")
                        label = {300: "5 hours", 10080: "Weekly"}.get(minutes, f"{minutes} min" if minutes else key.title())
                        windows.append(dict(label=label, used_percent=window["usedPercent"], reset=window.get("resetsAt")))
                if windows:
                    item["windows"] = windows
            event = item.get("event_id")
            if running and event and self.events.get(name) and event != self.events[name]:
                self.notify(f"{name} session updated")
            self.events[name] = event
            for window in item.get("windows", []):
                remaining = 100 - window["used_percent"]
                threshold = 5 if remaining <= 5 else 20 if remaining <= 20 else None
                key = (name, window["label"], window.get("reset"), threshold)
                if running and threshold is not None and key not in self.alerted:
                    self.alerted.add(key)
                    self.notify(f"{name} · {remaining:g}% remaining ({window['label']})")
        if self.active is not None and current - self.active:
            self.notify(", ".join(sorted(current - self.active)) + " opened")
        self.active = current
        state = dict(providers=providers, notice=self.notice, notice_id=str(self.sequence))
        temporary = STATE.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(state))
        temporary.replace(STATE)


if __name__ == "__main__":
    threading.Thread(target=refresh_codex, daemon=True).start()
    monitor = Monitor()
    while True:
        monitor.publish()
        time.sleep(2)
