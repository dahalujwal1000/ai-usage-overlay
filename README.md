<div align="center">

<img src="docs/screenshots/hero.png" alt="AI Usage Overlay: a floating desktop widget showing Claude Code and Codex quota" width="100%">

# AI Usage Overlay

**Stop getting surprised by "usage limit reached."**<br>
A tiny always-on-top widget that shows your **Claude Code**, **Codex**, **OpenCode** and **Antigravity** quota, reset timers and token usage while you code. It also lets you approve agent tool requests without switching windows.

[![Latest release](https://img.shields.io/github/v/release/dahalujwal1000/ai-usage-overlay?style=for-the-badge&color=343748)](https://github.com/dahalujwal1000/ai-usage-overlay/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/dahalujwal1000/ai-usage-overlay/total?style=for-the-badge&color=ffcfb5&labelColor=343748)](https://github.com/dahalujwal1000/ai-usage-overlay/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-c4d8ff?style=for-the-badge&labelColor=343748)](LICENSE)
[![Platforms](https://img.shields.io/badge/Windows%20%7C%20Linux-x64-c1edd3?style=for-the-badge&labelColor=343748)](#-install)
[![GitHub stars](https://img.shields.io/github/stars/dahalujwal1000/ai-usage-overlay?style=for-the-badge&color=ffe2aa&labelColor=343748)](https://github.com/dahalujwal1000/ai-usage-overlay/stargazers)

[**Download**](https://github.com/dahalujwal1000/ai-usage-overlay/releases/latest) · [Features](#-features) · [Screenshots](#-screenshots) · [Install](#-install) · [Connect your tools](#-connect-your-tools) · [FAQ](#-faq)

</div>

---

## 🤔 Why?

If you use AI coding agents every day, you know the feeling: you are deep in a task, the agent is mid-refactor, and then **you hit the 5-hour limit**. You had no warning and no idea how close you were.

The quota is buried in a `/status` command, a web dashboard or a status line you never look at. **AI Usage Overlay puts it in the corner of your screen**, visible above every window and on every workspace, so you can pace your work and know exactly when your limits reset.

<div align="center">
<img src="docs/screenshots/demo.gif" alt="Demo: compact orbs, expanded panel, low quota warning, approval request, done indicator" width="420">
</div>

## ✨ Features

| | |
|---|---|
| 🟠 **Live quota at a glance** | Compact circular gauges show 5-hour window usage and weekly quota for each running agent. |
| ⏱️ **Reset countdowns** | Shows the time each window resets and how long until then, for example `RESETS 20:10 · IN 2H 13M`. |
| 🚨 **Low-quota warnings** | Cards switch to a high-contrast **RUNNING LOW** / **CRITICAL** / **LIMIT HIT** style. Reminders fire at 20% and 5% remaining. |
| ✅ **Approve from the overlay** | Claude Code, Codex and OpenCode permission requests appear in the panel with **Approve once** and **Decline** buttons. |
| 🟢 **"Done" indicator** | The gauge turns green and shows **Done** when an agent finishes its turn, so you can work in another window while it runs. |
| 🔢 **Token totals** | Session token counts, including cache tokens for Claude Code and recorded cost for OpenCode. |
| 🪶 **Lightweight** | Runs as one process with an optional Rust helper for reading large session logs. Starts when an agent runs and exits when none are running. |
| 🔒 **100% local** | No account, no API keys, no telemetry. It reads your local session files and talks to your agents over loopback only. |
| 🖥️ **Cross-platform** | Windows 10/11 (portable ZIP, no admin) and Linux (Fedora RPM or any distro with GTK 3). |

## 📸 Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/orbs-compact.png" alt="Compact orbs" width="320"><br>
      <b>Compact mode</b><br><sub>Floats above all windows. Click to expand, drag to move.</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/orbs-done.png" alt="Done indicator" width="320"><br>
      <b>Done indicator</b><br><sub>Turns green when the agent finishes a turn.</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/screenshots/panel-claude.png" alt="Claude Code quota panel" width="340"><br>
      <b>Claude Code</b><br><sub>5-hour and weekly windows with reset countdowns.</sub>
    </td>
    <td align="center">
      <img src="docs/screenshots/panel-codex-low.png" alt="Codex running low warning" width="340"><br>
      <b>Low-quota warning</b><br><sub>High-contrast card when a window drops below 25%.</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/screenshots/approval.png" alt="Approval request" width="340"><br>
      <b>Approve tool requests</b><br><sub>Review the command and decide without leaving your editor.</sub>
    </td>
    <td align="center">
      <img src="docs/screenshots/panel-both.png" alt="Multiple agents" width="340"><br>
      <b>Multiple agents</b><br><sub>Every running agent appears in one panel.</sub>
    </td>
  </tr>
</table>

## 🚀 Quick start

| Platform | Download | Then |
|---|---|---|
| **Windows 10/11 x64** | [`AI-Usage-Overlay-Windows-x64-0.3.2.zip`](https://github.com/dahalujwal1000/ai-usage-overlay/releases/latest) | Extract, double-click **AI Usage Overlay.cmd** |
| **Fedora x86_64** | [`ai-usage-overlay-0.3.2-1.x86_64.rpm`](https://github.com/dahalujwal1000/ai-usage-overlay/releases/latest) | `sudo dnf install ./ai-usage-overlay-0.3.2-1.x86_64.rpm` |
| **Any Linux x64** | [`AI-Usage-Overlay-Linux-x64-0.3.2.tar.gz`](https://github.com/dahalujwal1000/ai-usage-overlay/releases/latest) | Extract, run `/usr/bin/python3 install.py` |

Then [connect your tools](#-connect-your-tools) to enable approvals and the Claude Code quota feed. Checksums are in `SHA256SUMS` on each release.

## 📦 Install

<details open>
<summary><b>Windows 10 and 11 (x64)</b></summary>

<br>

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

</details>

<details>
<summary><b>Fedora RPM (x86_64)</b></summary>

<br>

Download the RPM from [Releases](https://github.com/dahalujwal1000/ai-usage-overlay/releases). In the download folder run:

```sh
sudo dnf install ./ai-usage-overlay-0.3.2-1.x86_64.rpm
```

Launch **AI Usage Overlay** from the applications menu. For optional login startup and provider setup, run the commands below from `/usr/libexec/ai-usage-overlay` as your regular user. The RPM already includes the desktop launcher. Linux stores temporary state under the user runtime directory.

</details>

<details>
<summary><b>Linux archive or source checkout (any distro)</b></summary>

<br>

Download and extract a release archive into a permanent folder, or clone this repository. The app uses the Linux system Python with GTK 3, PyGObject, Pycairo, the GI Cairo bindings, Fontconfig and an X11 display or XWayland. The desktop integration has been tested on Fedora GNOME with XWayland.

On Fedora, install the runtime dependencies:

```sh
sudo dnf install python3-gobject python3-cairo gtk3 gobject-introspection fontconfig xorg-x11-server-Xwayland
```

On Debian or Ubuntu, the corresponding packages are:

```sh
sudo apt install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 fontconfig xwayland
```

Then install the launcher from the extracted folder, or clone and install:

```sh
git clone https://github.com/dahalujwal1000/ai-usage-overlay.git
cd ai-usage-overlay
/usr/bin/python3 install.py
```

Search the applications menu for **AI Usage Overlay**. Keep the folder in place because the launcher runs its local copy. To try it without installing the launcher, run `/usr/bin/python3 start.py`.

</details>

### Start at login

On Linux run `/usr/bin/python3 install.py --autostart`. On Windows run `.\runtime\bin\python.exe install.py --autostart` from the extracted folder. To disable login startup, remove the AI Usage Overlay entry from your desktop's startup applications.

The launcher runs a background watcher. It checks every two seconds for Claude Code or Codex. The panel starts compact when either runs and exits after two consecutive checks find neither. The watcher stays available for the next session. Quitting the panel manually suppresses it until both tools have exited. OpenCode and Antigravity still appear alongside these tools. To run the panel independently, launch `start.py --panel` with the same Python interpreter.

## 🔌 Connect your tools

Process detection works when the app starts. **The panel opens on permission requests only after a hook is added to each tool.** If a running Claude Code or Codex is not connected, click its icon and choose **Connect approvals**, then restart the tool. You can also enable the integrations from the app folder (`/usr/libexec/ai-usage-overlay` for the RPM):

- **Claude Code:** Run `python3 claude_hook.py install` for approvals and `python3 provider_hooks.py install claude` for the quota status line. Restart Claude Code. If you already have a custom status line, the installer reports that manual integration is needed.
- **Codex:** Session usage and supported rate limits are read automatically. For approvals run `python3 provider_hooks.py install codex`, then review the new hook in Codex with `/hooks`.
- **OpenCode:** To enable approvals, create `~/.config/opencode/plugins/` and link `opencode-plugin.js` into it. Restart OpenCode.
- **Antigravity:** Configure your ACP editor as described in the table below.

| Tool | Usage and permissions |
|---|---|
| **Claude Code** | Latest local session tokens, including cache tokens. The installed status line supplies available quota windows. Its PermissionRequest hook sends requests to the overlay. Restart Claude Code to load changed settings. |
| **Codex** | Latest local session tokens plus account quota and reset times from the app server. Review the installed PermissionRequest hook in the Codex `/hooks` screen to activate overlay decisions. |
| **OpenCode** | Latest session tokens and recorded cost from its local database. A user plugin routes permissions for sessions started after installation. Account quota depends on the model provider. |
| **Antigravity** | For an ACP editor on Linux, configure the agent executable as `/usr/bin/python3` with the single argument the absolute path to `agy_bridge.py` in your installation. The wrapper starts `agy acp` and forwards its permission requests, completed turns and available context usage. Set `AGY_EXECUTABLE` if `agy` is outside the editor search path. Standalone sessions support process detection only. |

## 🖱️ Using the overlay

- **Click** a gauge to open the full panel. Use the **−** button to minimize it.
- **Drag** a gauge or the panel title to move it anywhere. It stays above ordinary windows across workspaces.
- **Right-click** a gauge to quit.
- A panel that opened automatically for a permission request collapses when the last request clears.
- When the latest local Codex or Claude Code session finishes a turn, its gauge turns green and shows **Done** for six seconds. Done means the assistant finished responding, regardless of whether the task succeeded.

The panel lists running tools and explains when a tool has no usage data. A session total includes token consumption reported by the provider and can grow beyond the context window. Account percentages describe separate quota windows. Reminders trigger at 20% and 5% remaining for each reported window during the monitor run.

Approval buttons apply to the displayed request. If the overlay is unavailable, the provider keeps its own prompt, so nothing is ever blocked. The × button closes the overlay and its workers.

## ⚙️ How it works

```
 Claude Code ─┐  session logs + status line + PermissionRequest hook
 Codex ───────┤  session logs + local app server + PermissionRequest hook
 OpenCode ────┤  local database + user plugin              ┌──────────────┐
 Antigravity ─┘  ACP bridge (agy_bridge.py)        ──────▶ │   Overlay    │
                                                          │ monitor+UI+  │
                 approvals over authenticated loopback ◀──│ broker (GTK) │
                                                          └──────────────┘
```

### How fresh are the readings?

The monitor checks local session records about once a second. Claude Code and Codex totals refer to the most recently written session for each tool. Each tool may buffer events before writing them. The Codex reader uses the newest available session quota event or account response, checking the app server when a running session has no recent quota update. Claude Code quota depends on its status line. Readings expire at their reset time or after ten minutes without an update.

Approval requests are checked every half second. If the detector stops publishing, the panel reports a pause. The launcher restarts failed workers while the panel is running.

### Low-memory mode

The launcher runs the UI, monitor and approval broker in one process. The optional Rust helper reads appended session records and exits after each batch. The packaged builds include it. Source checkouts use Python until you build the helper.

On Linux run `cargo build --release --locked --manifest-path native/Cargo.toml` and copy `native/target/release/overlay-reader` next to `start.py`. On Windows the build workflow places `overlay-reader.exe` in `runtime/bin`. Memory use varies with the desktop and active tools. An external Codex account query can briefly increase total usage.

## ❓ FAQ

<details>
<summary><b>Does it send my data anywhere?</b></summary>

No. Everything is read from local files and local processes. Approval requests travel over an authenticated loopback socket on your own machine. There is no account, no API key and no telemetry.
</details>

<details>
<summary><b>Do I need a Claude or OpenAI API key?</b></summary>

No. It works with your existing Claude Code and Codex logins by reading what those tools already record locally.
</details>

<details>
<summary><b>Why doesn't Claude Code show a quota percentage?</b></summary>

Claude Code exposes quota through its status line. Run `python3 provider_hooks.py install claude` and restart Claude Code. If you already have a custom status line, the installer tells you that you need to integrate it manually.
</details>

<details>
<summary><b>What happens if the overlay is closed while an agent asks for approval?</b></summary>

The agent falls back to its normal in-terminal prompt. The overlay never blocks your workflow.
</details>

<details>
<summary><b>Does it work on Wayland? macOS?</b></summary>

On Linux it runs through XWayland and has been tested on Fedora GNOME. macOS is not supported yet. Contributions are welcome.
</details>

## 🤝 Contributing

Issues and pull requests are welcome, especially for **macOS support**, **more agents** (Gemini CLI, Cursor, Aider and others) and **more Linux desktops** (KDE, Sway, Hyprland).

```sh
git clone https://github.com/dahalujwal1000/ai-usage-overlay.git
cd ai-usage-overlay
python3 -m unittest discover -p "test_*.py"
python3 start.py
```

## ⭐ Support the project

If this saved you from a surprise rate limit, **[give it a star](https://github.com/dahalujwal1000/ai-usage-overlay/stargazers)**. It helps other developers find it.

[![Star History Chart](https://api.star-history.com/svg?repos=dahalujwal1000/ai-usage-overlay&type=Date)](https://star-history.com/#dahalujwal1000/ai-usage-overlay&Date)

## 📄 License

The application code is available under the [MIT License](LICENSE). Bundled Space Grotesk and JetBrains Mono fonts have their own SIL Open Font Licenses, included in [fonts/](fonts/).

Windows runtime dependencies retain their own licenses. See `runtime/share/licenses` and the package list in the Windows archive.

<sub>Not affiliated with Anthropic, OpenAI, OpenCode or Google. Claude, Codex and other product names are trademarks of their respective owners.</sub>
