#!/usr/bin/env python3
"""Run one local dashboard and clean up its workers when it closes."""
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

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
            commands = [
                [sys.executable, DIRECTORY / "broker.py", "serve"],
                [sys.executable, DIRECTORY / "detect.py"],
                [sys.executable, DIRECTORY / "overlay.py"],
            ]
            for command in commands:
                children.append(subprocess.Popen(command))
            last_start = [time.monotonic(), time.monotonic()]
            while children[-1].poll() is None:
                for index, worker in enumerate(children[:-1]):
                    if worker.poll() is not None and time.monotonic() - last_start[index] >= 5:
                        children[index] = subprocess.Popen(commands[index])
                        last_start[index] = time.monotonic()
                time.sleep(0.5)
            return children[-1].returncode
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
