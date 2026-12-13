# AI Usage Overlay

A floating Windows and Linux desktop widget for **Claude Code, Codex, OpenCode and Antigravity**. See quota, reset times and session token totals while you code, and approve supported tool requests from the same panel.

## Windows 10 and 11 (x64)

Extract **AI-Usage-Overlay-Windows-x64.zip** into a permanent folder under your user account. Double-click **AI Usage Overlay.cmd** to start. The Windows ZIP includes its own Python and GTK runtime. **Add to Start.cmd** creates an optional Start menu shortcut. Keep the runtime directory and application files together.

For optional integrations, open PowerShell in the extracted folder. Run only the commands for the tools you use.

```powershell
# Claude Code approvals and status line
.\runtime\bin\python.exe claude_hook.py install
.\runtime\bin\python.exe provider_hooks.py install claude

# Codex approvals
.\runtime\bin\python.exe provider_hooks.py install codex

# OpenCode permissions
New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\opencode\plugins"
Copy-Item .\opencode-plugin.js "$env:USERPROFILE\.config\opencode\plugins\usage-overlay.js"
```

Restart Claude Code and OpenCode after installing their hooks. Review the Codex permission hook with `/hooks`. For Antigravity ACP, select the full path to `runtime\bin\python.exe` as the agent executable and the full path to `agy_bridge.py` as its argument. Make sure the tools you use are on the Windows PATH. Processes running exclusively inside WSL have separate files and settings.

Windows stores runtime data in `%LOCALAPPDATA%\ai-usage-overlay`. Approval connections use an authenticated loopback socket. The app uses the current Windows account and requires no administrator installation.

## Fedora RPM (x86_64)

Download the RPM from [Releases](https://github.com/dahalujwal1000/ai-usage-overlay/releases). In the download folder run:

```sh
sudo dnf install ./ai-usage-overlay-0.3.0-1.x86_64.rpm
```

Launch **AI Usage Overlay** from the applications menu. For optional login startup and provider setup, run the commands below from `/usr/libexec/ai-usage-overlay` as your regular user. The RPM already includes the desktop launcher. Linux stores temporary state under the user runtime directory.

## Linux archive installation

Download and extract a release archive into a permanent folder, or clone this repository. The app uses the Linux system Python with GTK 3, PyGObject, Pycairo, the GI Cairo bindings, Fontconfig and an X11 display or XWayland. The desktop integration has been tested on Fedora GNOME with XWayland.

On Fedora, install the runtime dependencies:

```sh
sudo dnf install python3-gobject python3-cairo gtk3 fontconfig xorg-x11-server-Xwayland
```

On Debian or Ubuntu, the corresponding packages are:

```sh
sudo apt install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 fontconfig xwayland
```

From inside the extracted or cloned folder:

```sh
/usr/bin/python3 install.py
```

Search the applications menu for **AI Usage Overlay**. Keep the folder in place because the launcher runs its local copy. To try it without installing the launcher, run `/usr/bin/python3 start.py`.

## Start at login

On Linux run `/usr/bin/python3 install.py --autostart`. On Windows run `.\runtime\bin\python.exe install.py --autostart` from the extracted folder. To disable login startup, remove the AI Usage Overlay entry from your desktop's startup applications.

The launcher runs a background watcher. It checks every two seconds for Claude Code or Codex. The panel starts compact when either runs and exits after two consecutive checks find neither. The watcher stays available for the next session. Quitting the panel manually suppresses it until both tools have exited. OpenCode and Antigravity still appear alongside these tools. To run the panel independently, launch `start.py --panel` with the same Python interpreter.

## Connect your tools

Process detection works when the app starts. Enable the integrations you use from the same folder:

- **Claude Code:** Run `python3 claude_hook.py install` for approvals and `python3 provider_hooks.py install claude` for the quota status line. Restart Claude Code. If you already have a custom status line, the installer reports that manual integration is needed.
- **Codex:** Session usage and supported rate limits are read automatically. For approvals run `python3 provider_hooks.py install codex`, then review the new hook in Codex with `/hooks`.
- **OpenCode:** To enable approvals, create `~/.config/opencode/plugins/` and link `opencode-plugin.js` into it. Restart OpenCode.
- **Antigravity:** Configure your ACP editor as described below.

## Desktop behavior

Open **AI Usage Overlay** from the applications menu. On GNOME it uses GTK 3 and XWayland to stay above ordinary windows across workspaces. Click a compact icon to open the panel and use the minus button to minimize it. A panel opened automatically for permissions collapses when the last request clears. Right-click the icon to quit.

When the latest local Codex or Claude Code session finishes a turn, its icon turns green and shows **Done** for six seconds. This leaves the panel compact. Done means the assistant finished responding, regardless of whether the task succeeded.

The panel lists running tools and explains when a tool has no usage data. A session total includes token consumption reported by the provider and can grow beyond the context window. Account percentages describe separate quota windows. Reminders trigger at 20% and 5% remaining for each reported window during the monitor run.

| Tool | Usage and permissions |
|---|---|
| Claude Code | Latest local session tokens, including cache tokens. The installed status line supplies available quota windows. Its PermissionRequest hook sends requests to the overlay. Restart Claude Code to load changed settings. |
| Codex | Latest local session tokens plus account quota and reset times from the app server. Review the installed PermissionRequest hook in the Codex /hooks screen to activate overlay decisions. |
| OpenCode | Latest session tokens and recorded cost from its local database. A user plugin routes permissions for sessions started after installation. Account quota depends on the model provider. |
| Antigravity | For an ACP editor on Linux, configure the agent executable as /usr/bin/python3 with the single argument the absolute path to agy_bridge.py in your installation. The wrapper starts agy acp and forwards its permission requests, completed turns and available context usage. Set AGY_EXECUTABLE if agy is outside the editor search path. Standalone sessions support process detection only. |

Approval buttons apply to the displayed request. If the overlay is unavailable, the provider retains its own prompt. The × button closes the overlay and its workers. To run it from the project directory, use python3 start.py.


## How fresh are the readings?

The monitor checks local session records about once a second. Claude Code and Codex totals refer to the most recently written session for each tool. Each tool may buffer events before writing them. The Codex reader uses the newest available session quota event or account response, checking the app server when a running session has no recent quota update. Claude Code quota depends on its status line. Readings expire at their reset time or after ten minutes without an update.

Approval requests are checked every half second. If the detector stops publishing, the panel reports a pause. The launcher restarts failed workers while the panel is running.

## Low-memory mode

The launcher runs the UI, monitor and approval broker in one process. The optional Rust helper reads appended session records and exits after each batch. The packaged builds include it. Source checkouts use Python until you build the helper.

On Linux run `cargo build --release --locked --manifest-path native/Cargo.toml` and copy `native/target/release/overlay-reader` next to `start.py`. On Windows the build workflow places `overlay-reader.exe` in `runtime/bin`. Memory use varies with the desktop and active tools. An external Codex account query can briefly increase total usage.

## License

Windows runtime dependencies retain their own licenses. See `runtime/share/licenses` and the package list in the Windows archive.

The application code is available under the [MIT License](LICENSE). Bundled Space Grotesk and JetBrains Mono fonts have their own SIL Open Font Licenses, included in [fonts/](fonts/).
