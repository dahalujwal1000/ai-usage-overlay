#!/usr/bin/env python3
"""Run one local dashboard and clean up its workers when it closes."""
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys

DIRECTORY = Path(__file__).resolve().parent


def main():
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", DIRECTORY))
    with (runtime / "ai-usage-overlay.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            (runtime / "ai-usage-overlay.show").touch()
            return 0
        children = []
        def stop(signum, frame):
            raise SystemExit(128 + signum)
        signal.signal(signal.SIGTERM, stop)
        try:
            for script, *args in [("broker.py", "serve"), ("detect.py",), ("overlay.py",)]:
                children.append(subprocess.Popen([sys.executable, DIRECTORY / script, *args]))
            return children[-1].wait()
        finally:
            for child in children:
                child.terminate()
            for child in children:
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    sys.exit(main())
