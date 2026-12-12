"""Install the desktop launcher for this checkout or extracted release."""
import os
from pathlib import Path
import sys

def desktop_argument(value):
    escaped = str(value).replace("%", "%%")
    for char in ("\\", chr(34), chr(36), chr(96)):
        escaped = escaped.replace(char, "\\" + char)
    return chr(34) + escaped.replace("\\", "\\\\") + chr(34)

def main():
    import gi
    import cairo
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    script = Path(__file__).resolve().with_name("start.py")
    directory = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
    directory.mkdir(parents=True, exist_ok=True)
    entry = directory / "ai-usage-overlay.desktop"
    entry.write_text("[Desktop Entry]\nType=Application\nName=AI Usage Overlay\n"
                     "Comment=Monitor AI coding assistant usage, quotas and approval requests\n"
                     f"Exec={desktop_argument(sys.executable)} {desktop_argument(script)}\n"
                     "Icon=utilities-system-monitor\nTerminal=false\nCategories=Development;\n"
                     "Keywords=Claude;Codex;OpenCode;Antigravity;quota;usage;overlay;\n")
    print(f"Installed {entry}. Keep the application folder at {script.parent}.")

if __name__ == "__main__":
    main()
