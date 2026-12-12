#!/usr/bin/env python3
"""Publish the locally visible coding assistant processes for the overlay."""

import json
import math
import os
import shutil
import selectors
import subprocess
import threading
from pathlib import Path
import time

import usage

DIRECTORY = Path(__file__).resolve().parent

STATE = DIRECTORY / "state.json"
codex_limits = None
codex_active = threading.Event()
probe_pid = None
PROVIDERS = {
    "Claude Code": {"claude", "claude-code"},
    "Codex": {"codex", "codex-tui"},
    "OpenCode": {"opencode"},
    "Antigravity": {"antigravity", "antigravity-ide", "agy"},
}


def detect_processes():
    names = set()
    for process in Path("/proc").iterdir():
        if not process.name.isdigit() or process.name == probe_pid:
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
    global codex_limits, probe_pid
    while True:
        codex_active.wait()
        selector = selectors.DefaultSelector()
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
            probe_pid = str(process.pid)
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
                        limits = (message.get("result") or {}).get("rateLimits")
                        if isinstance(limits, dict) and limits.get("primary"):
                            codex_limits = (time.time(), limits)
                        break
                else:
                    continue
                break
        except (OSError, ValueError, AttributeError):
            pass
        finally:
            selector.close()
            if process:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                process.stdin.close()
                process.stdout.close()
            probe_pid = None
        time.sleep(60)


def valid_windows(windows, now):
    valid = []
    for window in windows or []:
        if not isinstance(window, dict):
            continue
        used = window.get("used_percent")
        reset = window.get("reset")
        if not isinstance(used, (float, int)) or not math.isfinite(used):
            continue
        if reset and (not isinstance(reset, (int, float)) or not math.isfinite(reset) or reset <= now):
            continue
        valid.append(dict(label=window.get("label") or "Quota", used_percent=max(0, min(100, used)), reset=reset or None))
    return valid


def apply_quota(item, stamp, windows, now):
    if not isinstance(stamp, (float, int)) or not 0 <= now - stamp < 600:
        item["quota_status"] = "Quota reading is stale. Waiting for an update."
        return
    item["windows"] = valid_windows(windows, now)
    if item["windows"]:
        item["quota_updated"] = stamp
    else:
        item["quota_status"] = "Waiting for the next quota reading."


def codex_windows(limits):
    for key in ("primary", "secondary"):
        window = limits.get(key)
        if not isinstance(window, dict):
            continue
        minutes = window.get("windowDurationMins", window.get("window_minutes"))
        label = {300: "5 hours", 10080: "Weekly"}.get(minutes, f"{minutes} min" if minutes else key.title())
        yield dict(label=label, used_percent=window.get("usedPercent", window.get("used_percent")),
                   reset=window.get("resetsAt", window.get("resets_at")))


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
        self.notice_until = time.monotonic() + 15

    def publish(self):
        names = detect_processes()
        now = time.time()
        if self.notice and time.monotonic() >= self.notice_until:
            self.notice = None
        if names & PROVIDERS["Codex"]:
            codex_active.set()
        else:
            codex_active.clear()
        snapshots = usage.collect()
        current = set()
        providers = []
        for name, executables in PROVIDERS.items():
            running = bool(names & executables)
            item = dict(snapshots.get(name, {}), name=name, running=running)
            local_limits = item.pop("limits", None)
            if name == "Claude Code":
                try:
                    snapshot = json.loads((DIRECTORY / "claude-quota.json").read_text())
                    apply_quota(item, snapshot["updated"], snapshot["windows"], now)
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            if name == "Codex":
                sources = [source for source in (codex_limits, local_limits) if source and source[0] <= now]
                if sources:
                    stamp, limits = max(sources, key=lambda source: source[0])
                    apply_quota(item, stamp, codex_windows(limits), now)
            providers.append(item)
            if running:
                current.add(name)
            event = item.get("event_id")
            if running and event and name in self.events and event != self.events[name]:
                self.notify(f"{name} session updated")
            if event or name not in self.events:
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
        if state == getattr(self, "previous", None) and time.monotonic() - self.last_write < 15:
            return
        temporary = STATE.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(state))
        temporary.replace(STATE)
        self.previous = state
        self.last_write = time.monotonic()


if __name__ == "__main__":
    threading.Thread(target=refresh_codex, daemon=True).start()
    monitor = Monitor()
    while True:
        monitor.publish()
        time.sleep(1)
