#!/usr/bin/env python3
"""Publish the locally visible coding assistant processes for the overlay."""

import json
import csv
import io
import math
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path
import time

import usage
import broker

STATE = broker.DIRECTORY / "state.json"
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
    if os.name == "nt":
        try:
            result = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                                    text=True, errors="replace", timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:
                return names
            for row in csv.reader(io.StringIO(result.stdout)):
                if len(row) >= 2 and row[1] != probe_pid:
                    names.add(Path(row[0].lower()).stem)
        except (OSError, subprocess.SubprocessError):
            pass
        return names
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
                # The managed daemon and its PID updater outlive the terminal.
                if (len(arguments) > 1 and arguments[1] == b"app-server"
                        and (exe in PROVIDERS["Codex"] or comm in PROVIDERS["Codex"])):
                    continue
                names.update((exe, comm))
        except (OSError, UnicodeError):
            continue
    return names


def refresh_codex():
    global codex_limits, probe_pid
    while True:
        codex_active.wait()
        process = None
        try:
            command = shutil.which("codex") or str(Path.home() / ".local/bin/codex")
            arguments = [command, "app-server"]
            if os.name == "nt" and command.lower().endswith((".cmd", ".bat")):
                arguments = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", subprocess.list2cmdline(arguments)]
            process = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            requests = [
                {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "usage-overlay", "version": "0.1"}, "capabilities": {}}},
                {"id": 2, "method": "account/rateLimits/read", "params": {}},
            ]
            def send(request):
                process.stdin.write((json.dumps(request) + "\n").encode())
            send(requests[0])
            probe_pid = str(process.pid)
            lines = queue.Queue()
            def read_lines(stream, output):
                for line in iter(stream.readline, b""):
                    output.put(line)
            threading.Thread(target=read_lines, args=(process.stdout, lines), daemon=True).start()
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                try:
                    line = lines.get(timeout=min(1, max(0.01, deadline - time.monotonic())))
                except queue.Empty:
                    if process.poll() is not None:
                        break
                    continue
                message = json.loads(line)
                if message.get("id") == 1:
                    send({"method": "initialized"})
                    send(requests[1])
                if message.get("id") == 2:
                    limits = (message.get("result") or {}).get("rateLimits")
                    if isinstance(limits, dict) and (limits.get("primary") or limits.get("secondary")):
                        codex_limits = (time.time(), limits)
                    break
        except (OSError, ValueError, AttributeError):
            pass
        finally:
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
        if isinstance(used, bool) or not isinstance(used, (float, int)) or not math.isfinite(used):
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


def merge_codex_quota(item, sources, now):
    # The API and session event can report different subsets of the windows.
    readings = {}
    for stamp, limits in sorted(sources, key=lambda entry: entry[0]):
        if now - stamp >= 600:
            continue
        for window in codex_windows(limits):
            label = window["label"]
            valid = valid_windows([window], now)
            if valid:
                readings[label] = (stamp, valid[0])
            elif isinstance(window["reset"], (int, float)) and 0 < window["reset"] <= now:
                readings.pop(label, None)
    if readings:
        item["windows"] = [value[1] for value in readings.values()]
        item["quota_updated"] = min(value[0] for value in readings.values())
    elif sources:
        apply_quota(item, max(stamp for stamp, _ in sources), [], now)


class Monitor:
    def __init__(self):
        self.started = time.time()
        self.done_until = {}
        self.events = {}
        self.active = None
        self.alerted = {}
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
        snapshots = usage.collect()
        latest = snapshots.get("Codex", {}).get("limits")
        fresh = latest and 0 <= now - latest[0] < 60
        if names & PROVIDERS["Codex"] and not fresh:
            codex_active.set()
        else:
            codex_active.clear()
        alerts = []
        current = set()
        providers = []
        for name, executables in PROVIDERS.items():
            running = bool(names & executables)
            item = dict(snapshots.get(name, {}), name=name, running=running)
            completed = item.pop("completed_at", None)
            if running and completed and self.started <= completed <= now:
                self.done_until[name] = max(self.done_until.get(name, 0), completed + 6)
            if running and now < self.done_until.get(name, 0):
                item["done"] = True
            local_limits = item.pop("limits", None)
            if name == "Claude Code":
                try:
                    snapshot = json.loads((broker.DIRECTORY / "claude-quota.json").read_text())
                    apply_quota(item, snapshot["updated"], snapshot["windows"], now)
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            if name == "Codex":
                sources = [source for source in (codex_limits, local_limits) if source and source[0] <= now]
                merge_codex_quota(item, sources, now)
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
                key = (name, window["label"])
                reset = window.get("reset")
                previous_reset, warned = self.alerted.get(key, (None, None))
                if reset != previous_reset or (reset is None and remaining > 20):
                    warned = None
                if running and threshold is not None and (warned is None or threshold < warned):
                    warned = threshold
                    alerts.append(f"{name} · {remaining:g}% remaining ({window['label']})")
                self.alerted[key] = (reset, warned)
        if alerts:
            self.notify("\n".join(alerts))
        elif self.active is not None and current - self.active:
            self.notify(", ".join(sorted(current - self.active)) + " opened")
        self.active = current
        state = dict(providers=providers, notice=self.notice, notice_id=str(self.sequence))
        if state == getattr(self, "previous", None) and time.monotonic() - self.last_write < 15:
            return
        temporary = STATE.with_suffix(f".{os.getpid()}.tmp")
        STATE.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(state))
        try:
            temporary.replace(STATE)
        except PermissionError:
            # Windows can deny replacement briefly while the panel reads the file.
            if os.name != "nt":
                raise
            return
        self.previous = state
        self.last_write = time.monotonic()


def monitor_sessions():
    monitor = Monitor()
    while True:
        monitor.publish()
        time.sleep(1)


if __name__ == "__main__":
    threading.Thread(target=refresh_codex, daemon=True).start()
    monitor_sessions()
