"""Install the desktop launcher for this checkout or extracted release."""
import os
from pathlib import Path
import sys
import subprocess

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
    autostart = "--autostart" in sys.argv
    script = Path(__file__).resolve().with_name("start.py")
    if os.name == "nt":
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if not pythonw.is_file():
            raise SystemExit("Missing pythonw.exe. Extract the full Windows ZIP first.")
        command = """
        $ErrorActionPreference = "Stop"
        $shell = New-Object -ComObject WScript.Shell
        $programs = [Environment]::GetFolderPath($env:WIDGET_FOLDER)
        $shortcut = $shell.CreateShortcut((Join-Path $programs "AI Usage Overlay.lnk"))
        $shortcut.TargetPath = $env:WIDGET_PYTHON
        $shortcut.WorkingDirectory = $env:WIDGET_ROOT
        $shortcut.Arguments = "start.py"
        $shortcut.Save()
        """
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env={**os.environ, "WIDGET_FOLDER": "Startup" if autostart else "Programs",
                            "WIDGET_ROOT": str(script.parent), "WIDGET_PYTHON": str(pythonw)},
                       check=True)
        print("AI Usage Overlay added to Startup." if autostart else "AI Usage Overlay added to Start.")
        return
    directory = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
    if autostart:
        directory = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart"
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
