"""Check the packaged runtime on a Windows desktop using synthetic accounts."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import broker
import detect
import overlay
from gi.repository import Gtk


def wait_for(predicate):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            if predicate():
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    raise AssertionError("Windows application did not reach expected state")


def main():
    assert os.environ.get("GDK_BACKEND") == "win32"
    assert Path("runtime/bin/pythonw.exe").is_file()
    profile = Path(os.environ["WIDGET_TEST_PROFILE"]).resolve()
    assert profile == broker.DIRECTORY.parent.resolve(), "Use an isolated test account directory"
    assert "python" in detect.detect_processes()
    server = subprocess.Popen([sys.executable, "broker.py", "serve"])
    try:
        wait_for(lambda: broker.call({"action": "list"}) == [])
        providers = [
            dict(name=name, running=True, usage="1,350 tokens",
                 windows=[dict(label="5 hours", used_percent=35, reset=time.time()+900),
                          dict(label="Weekly", used_percent=82)])
            for name in ("Claude Code", "Codex")
        ]
        overlay.STATE_FILE.write_text(json.dumps({"providers": providers}))
        app = overlay.Overlay()
        app.register(None)
        app.do_activate()
        while Gtk.events_pending():
            Gtk.main_iteration()
        assert app.window.get_mapped()
        assert not app.expanded
        app.gauges[0].clicked()
        app.tick()
        assert app.expanded
        app.toggle()
        assert not app.expanded
        assert len(app.gauges) == 2
        for decision in ("allow", "deny"):
            proc = subprocess.Popen([sys.executable, "broker.py", "hook"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            proc.stdin.write(json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo sample"}}))
            proc.stdin.close()
            wait_for(lambda: broker.call({"action": "list"}))
            app.refresh()
            assert app.expanded
            app.reply(None, app.approvals[0]["id"], decision)
            assert proc.wait(timeout=10) == 0
            result = json.load(proc.stdout)
            assert result["hookSpecificOutput"]["decision"]["behavior"] == decision
        app.window.destroy()
    finally:
        server.terminate()
        server.wait(timeout=5)


if __name__ == "__main__":
    main()
