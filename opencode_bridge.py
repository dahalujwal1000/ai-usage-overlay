#!/usr/bin/env python3
"""Bridge a local OpenCode server's pending permission requests to the overlay."""

import argparse
import json
import socket
import threading
import time
from urllib.error import URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

import broker


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url", help="Local OpenCode server URL, for example http://127.0.0.1:4096")
    args = parser.parse_args()
    parsed = urlparse(args.url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1") or parsed.username:
        parser.error("Server URL must be a loopback HTTP address")
    base = args.url.rstrip("/")
    active = {}
    guard = threading.Lock()

    def handle(item, cancelled):
        request_id = item["id"]
        data = {"provider": "OpenCode", "session_id": item.get("sessionID"),
                "tool_name": item.get("permission"),
                "tool_input": {"patterns": item.get("patterns"), "metadata": item.get("metadata")}}
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
                stream.settimeout(2)
                stream.connect(str(broker.SOCKET))
                broker.send(stream, {"action": "request", "data": data})
                while not cancelled.is_set():
                    try:
                        result = broker.receive(stream)
                        break
                    except socket.timeout:
                        continue
                else:
                    return
            decision = result.get("decision")
            if decision not in ("allow", "deny"):
                return
            reply = "once" if decision == "allow" else "reject"
            body = json.dumps({"reply": reply}).encode()
            req = Request(f"{base}/permission/{quote(request_id, safe='')}/reply", data=body,
                          headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=3) as response:
                response.read()
        except (OSError, ValueError, URLError) as error:
            print(f"OpenCode approval {request_id} failed: {error}", flush=True)
        finally:
            with guard:
                active.pop(request_id, None)

    while True:
        try:
            with urlopen(f"{base}/permission", timeout=3) as response:
                requests = json.load(response)
            current = {item["id"] for item in requests}
            with guard:
                for request_id, cancelled in active.items():
                    if request_id not in current:
                        cancelled.set()
                for item in requests:
                    if item["id"] not in active:
                        cancelled = threading.Event()
                        active[item["id"]] = cancelled
                        threading.Thread(target=handle, args=(item, cancelled), daemon=True).start()
        except (OSError, ValueError, URLError) as error:
            with guard:
                for cancelled in active.values():
                    cancelled.set()
            print(f"OpenCode connection unavailable: {error}", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
