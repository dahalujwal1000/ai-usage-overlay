# AI Usage Overlay

A floating Linux desktop widget for **Claude Code, Codex, OpenCode and Antigravity**. See quota, reset times and session token totals while you code, and approve supported tool requests from the same panel.

## Install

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

## Connect your tools

Process detection works when the app starts. Enable the integrations you use from the same folder:

- **Claude Code:** Run `python3 claude_hook.py install` for approvals and `python3 provider_hooks.py install claude` for the quota status line. Restart Claude Code. If you already have a custom status line, the installer reports that manual integration is needed.
- **Codex:** Session usage and supported rate limits are read automatically. For approvals run `python3 provider_hooks.py install codex`, then review the new hook in Codex with `/hooks`.
- **OpenCode:** To enable approvals, create `~/.config/opencode/plugins/` and link `opencode-plugin.js` into it. Restart OpenCode.
- **Antigravity:** Configure your ACP editor as described below.

## Desktop behavior

Open **AI Usage Overlay** from the applications menu. On GNOME it uses GTK 3 and XWayland to stay above ordinary windows across workspaces. Click the compact icon to expand it. After 15 seconds away from the panel it collapses. A pending approval keeps it open. Launching the app again expands the existing panel.

The panel lists running tools and explains when a tool has no usage data. A session total includes token consumption reported by the provider and can grow beyond the context window. Account percentages describe separate quota windows. Reminders trigger at 20% and 5% remaining for each reported window during the monitor run.

| Tool | Usage and permissions |
|---|---|
| Claude Code | Latest local session tokens, including cache tokens. The installed status line supplies available quota windows. Its PermissionRequest hook sends requests to the overlay. Restart Claude Code to load changed settings. |
| Codex | Latest local session tokens plus account quota and reset times from the app server. Review the installed PermissionRequest hook in the Codex /hooks screen to activate overlay decisions. |
| OpenCode | Latest session tokens and recorded cost from its local database. A user plugin routes permissions for sessions started after installation. Account quota depends on the model provider. |
| Antigravity | For an ACP editor, configure the agent executable as /usr/bin/python3 with the single argument the absolute path to agy_bridge.py in your installation. The wrapper starts agy acp and forwards its permission requests, completed turns and available context usage. Set AGY_EXECUTABLE if agy is outside the editor search path. Standalone sessions support process detection only. |

Approval buttons apply to the displayed request. If the overlay is unavailable, the provider retains its own prompt. The × button closes the overlay and its workers. To run it from the project directory, use python3 start.py.


## How fresh are the readings?

The monitor checks local session records about once a second. Claude Code and Codex totals refer to the most recently written session for each tool. Each tool may buffer events before writing them. The Codex reader uses the newest available session quota event or account response, checking the app server once a minute while Codex runs. Claude Code quota depends on its status line. Readings expire at their reset time or after ten minutes without an update.

Approval requests are checked every half second. If the detector stops publishing, the panel reports a pause. The launcher restarts failed workers while the panel is running.

## License

The application code is available under the [MIT License](LICENSE). Bundled Space Grotesk and JetBrains Mono fonts have their own SIL Open Font Licenses, included in [fonts/](fonts/).
