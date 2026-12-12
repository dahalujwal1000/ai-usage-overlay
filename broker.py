#!/usr/bin/env python3
"""Local approval queue and Claude Code permission hook bridge."""

import argparse
import json
import os
from pathlib import Path
import select
import socket
import sys
import threading
import time
import uuid
import secrets
import hmac

WINDOWS = os.name == "nt"
if WINDOWS:
    DIRECTORY = Path(os.environ["LOCALAPPDATA"]) / "ai-usage-overlay"
else:
    RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/tmp/ai-usage-overlay-{os.getuid()}"))
    DIRECTORY = RUNTIME / "ai-usage-overlay"
SOCKET = DIRECTORY / "approvals.sock"
ENDPOINT = DIRECTORY / "approvals-endpoint.json"
secret = None
pending = {}
lock = threading.Lock()


def send(stream, value):
    stream.sendall((json.dumps(value) + "\n").encode())


def receive(stream):
    buffer = b""
    while not buffer.endswith(b"\n"):
        chunk = stream.recv(65536)
        if not chunk or len(buffer) + len(chunk) > 2_000_000:
            raise ValueError("Incomplete or oversized message")
        buffer += chunk
    return json.loads(buffer)


def handle(stream):
    request_id = None
    try:
        stream.settimeout(5)
        request = receive(stream)
        if not isinstance(request, dict):
            return
        if WINDOWS and not hmac.compare_digest(str(request.pop("token", "")), secret):
            return
        action = request.get("action")
        if action == "list":
            with lock:
                result = [item["details"] for item in pending.values() if item["decision"] is None]
            send(stream, result)
        elif action == "reply":
            with lock:
                item = pending.get(str(request.get("id")))
                if item and item["decision"] is None and request.get("decision") in ("allow", "deny"):
                    item["decision"] = request["decision"]
                    item["event"].set()
                    result = {"ok": True}
                else:
                    result = {"ok": False, "error": "Request expired, already answered, or invalid decision"}
            send(stream, result)
        elif action == "request":
            data = request.get("data", {})
            if not isinstance(data, dict):
                return
            request_id = uuid.uuid4().hex
            details = {"id": request_id, "provider": data.get("provider", "Claude Code"), "session_id": data.get("session_id"),
                       "cwd": data.get("cwd"), "tool_name": data.get("tool_name"),
                       "tool_input": data.get("tool_input", {}), "created_at": time.time()}
            item = {"details": details, "decision": None, "event": threading.Event()}
            with lock:
                pending[request_id] = item
            stream.settimeout(None)
            deadline = time.monotonic() + 110
            while not item["event"].wait(0.25):
                if time.monotonic() >= deadline:
                    return
                readable, _, _ = select.select([stream], [], [], 0)
                if readable and not stream.recv(1, socket.MSG_PEEK):
                    return
            send(stream, {"decision": item["decision"]})
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    finally:
        if request_id:
            with lock:
                pending.pop(request_id, None)
        stream.close()


def serve():
    global secret
    DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
    if WINDOWS:
        serve_windows()
        return
    os.chmod(DIRECTORY, 0o700)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(str(SOCKET))
    except OSError:
        # An existing active server owns the socket. Never unlink it while live.
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.connect(str(SOCKET))
        except ConnectionRefusedError:
            SOCKET.unlink()
            server.bind(str(SOCKET))
        else:
            raise RuntimeError("Approval broker is already running")
    os.chmod(SOCKET, 0o600)
    server.listen()
    try:
        while True:
            stream, _ = server.accept()
            threading.Thread(target=handle, args=(stream,), daemon=True).start()
    finally:
        server.close()
        SOCKET.unlink(missing_ok=True)


def serve_windows():
    import csv
    import msvcrt
    import subprocess
    global secret
    # Lock one broker per user and restrict its endpoint secret to that user.
    lock_file = open(DIRECTORY / "broker.lock", "a+b")
    try:
        lock_file.seek(0)
        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        lock_file.close()
        raise RuntimeError("Approval broker is already running") from error
    try:
        output = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], text=True,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
        sid = next(csv.reader(output.splitlines()))[1]
        subprocess.run(["icacls", str(DIRECTORY), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                       check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        secret = secrets.token_urlsafe(32)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            temporary = ENDPOINT.with_suffix(".tmp")
            temporary.write_text(json.dumps({"port": server.getsockname()[1], "token": secret}), encoding="utf-8")
            os.replace(temporary, ENDPOINT)
            try:
                while True:
                    stream, _ = server.accept()
                    threading.Thread(target=handle, args=(stream,), daemon=True).start()
            finally:
                ENDPOINT.unlink(missing_ok=True)
    finally:
        lock_file.close()


def connect(timeout=5):
    if WINDOWS:
        endpoint = json.loads(ENDPOINT.read_text(encoding="utf-8"))
        stream = socket.create_connection(("127.0.0.1", endpoint["port"]), timeout=timeout)
        return stream, endpoint["token"]
    stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stream.settimeout(timeout)
    stream.connect(str(SOCKET))
    return stream, None


def send_request(stream, message, token):
    if token is not None:
        message = {**message, "token": token}
    send(stream, message)


def call(message, timeout=5):
    stream, token = connect(timeout)
    with stream:
        send_request(stream, message, token)
        return receive(stream)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("serve")
    sub.add_parser("hook")
    sub.add_parser("list")
    reply = sub.add_parser("reply")
    reply.add_argument("id")
    reply.add_argument("decision", choices=["allow", "deny"])
    args = parser.parse_args()
    if args.action == "serve":
        serve()
        return
    try:
        if args.action == "hook":
            data = json.load(sys.stdin)
            result = call({"action": "request", "data": data}, timeout=115)
            if result.get("decision") in ("allow", "deny"):
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                    "decision": {"behavior": result["decision"]}}}))
        elif args.action == "reply":
            print(json.dumps(call({"action": "reply", "id": args.id, "decision": args.decision})))
        else:
            print(json.dumps(call({"action": "list"})))
    except (OSError, ValueError, json.JSONDecodeError):
        if args.action != "hook":
            print(json.dumps({"ok": False, "error": "Approval broker unavailable"}))
            sys.exit(1)


if __name__ == "__main__":
    main()
