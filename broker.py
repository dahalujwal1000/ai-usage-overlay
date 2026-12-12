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

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/tmp/ai-usage-overlay-{os.getuid()}"))
DIRECTORY = RUNTIME / "ai-usage-overlay"
SOCKET = DIRECTORY / "approvals.sock"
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
        action = request.get("action")
        if action == "list":
            with lock:
                result = [item["details"] for item in pending.values()]
            send(stream, result)
        elif action == "reply":
            with lock:
                item = pending.get(request.get("id"))
                if item and item["decision"] is None and request.get("decision") in ("allow", "deny"):
                    item["decision"] = request["decision"]
                    item["event"].set()
                    result = {"ok": True}
                else:
                    result = {"ok": False, "error": "Request expired, already answered, or invalid decision"}
            send(stream, result)
        elif action == "request":
            data = request.get("data", {})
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
    DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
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


def call(message, timeout=5):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
        stream.settimeout(timeout)
        stream.connect(str(SOCKET))
        send(stream, message)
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
