#!/usr/bin/env python3
"""Run one local dashboard and clean up its workers when it closes."""
import errno
import broker
import os
import subprocess
from pathlib import Path
import threading
import traceback
import sys
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl

DIRECTORY = Path(__file__).resolve().parent


def watch():
    import detect

    triggers = detect.PROVIDERS["Claude Code"] | detect.PROVIDERS["Codex"]
    panel = None
    missed = 0
    paused = False
    try:
        while True:
            if panel is not None and panel.poll() is not None:
                # Respect Quit until the current group of sessions has ended.
                paused = panel.returncode == 0
                panel = None
            if triggers.intersection(detect.detect_processes()):
                missed = 0
                if panel is None and not paused:
                    panel = subprocess.Popen([sys.executable, str(DIRECTORY / "start.py"), "--panel"])
            else:
                missed += 1
                if missed >= 2:
                    paused = False
                    if panel is not None:
                        panel.terminate()
                        panel.wait()
                        panel = None
            time.sleep(2)
    finally:
        if panel is not None and panel.poll() is None:
            panel.terminate()
            panel.wait()


def main():
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    runtime = broker.DIRECTORY if os.name == "nt" else Path(os.environ.get("XDG_RUNTIME_DIR", broker.DIRECTORY))
    runtime.mkdir(parents=True, exist_ok=True)
    is_panel = "--panel" in sys.argv
    filename = "ai-usage-overlay.lock" if is_panel else "ai-usage-overlay-watch.lock"
    with (runtime / filename).open("a") as lock:
        try:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EAGAIN):
                raise
            return 0
        if not is_panel:
            return watch()
        import detect
        import overlay

        for worker in (broker.serve, detect.monitor_sessions, detect.refresh_codex):
            threading.Thread(target=supervise, args=(worker,), daemon=True).start()
        return overlay.Overlay().run(None)


def supervise(worker):
    while True:
        try:
            worker()
        except Exception:
            traceback.print_exc()
        time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
