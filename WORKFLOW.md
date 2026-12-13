# Usage overlay workflow

## Goal

Provide a compact desktop companion for Claude Code, Codex, OpenCode and Antigravity. It detects running tools, shows available usage and reset information, alerts on low remaining quota, and surfaces supported permission requests with their exact details and decision controls.

## Everyday interaction

1. At login the watcher starts the panel when Claude Code or Codex is running and stops it when both have exited. The panel periodically updates the list of running processes. A running process establishes detection only. A separate integration establishes whether usage and approvals are connected.
2. The expanded panel lists detected tools and connection status. Each connected usage window shows its reported usage, remaining percentage, reset time, and session tokens or cost when available. Unknown values appear as unavailable. Multiple quota windows remain distinct.
3. Click a compact icon to open the panel and use the minus button to minimize it. A panel opened automatically for permissions collapses when the last request clears.
4. Only a new permission request automatically expands the panel. Session updates, tool launches and quota alerts appear in the expanded panel without opening it. Repeated readings within the same quota window do not generate repeated threshold alerts. A new reset window permits alerts again.
5. A permission card identifies the provider, session and project when available, and displays the full command or requested operation. Approve and decline reply to that specific pending request. The card reflects success, expiry, or an error. Approval requests remain visible until resolved and cannot silently become approvals.
6. When a process exits, update its running status. Keep pending requests visible until the associated connection confirms resolution or disconnection, and mark stale usage with its last update time.

## Integration workflow

Each provider adapter reports detection separately from connection, usage, messages and approvals. A capability can be unavailable even while the process is running. Preserve provider identifiers, session identifiers, request identifiers, timestamps and quota-window identifiers so the panel never routes a decision to the wrong request.

- Claude Code can supply status line data and permission hooks when configured. Hook responses must be returned to the waiting hook process.
- Codex app-server provides rate limits, session events and approval requests to its connected client. A separate app-server instance does not automatically own an existing editor session.
- OpenCode exposes server events and permission replies for a connected server. Provider account quota availability varies.
- Antigravity integration depends on the installed version and available interfaces. Detecting its process alone does not establish usage or permission access.

Use provider-documented interfaces where available. Avoid interpreting process presence as a successful connection, or deriving quota values from unrelated token counters. Show configuration and connection failures to the user.

## Desktop and data handling

The current machine uses GNOME on Wayland, with Python, Node and GJS available. Desktop window placement, always-on-top behavior and global overlays depend on compositor support. Verify the chosen toolkit on this desktop and degrade gracefully if a capability is unavailable.

Keep configuration and transient state local. Bind any local integration endpoint to the local machine with access limited to the current user. Do not log credentials or full command contents by default. Decisions must be tied to the original live connection and request, and duplicate or stale responses must be rejected.

## Delivery milestones

1. Create a runnable desktop panel with detection, explicit connection states, permission-driven expansion and collapse.
2. Add provider adapters using supported local interfaces. Verify real quota windows, reset times and session values independently for each provider.
3. Add quota threshold reminders with reset-aware deduplication and stale-data handling.
4. Add permission request routing and test allow, deny, duplicate response, timeout, disconnect and simultaneous sessions.
5. Add supported message notifications, threshold settings, and end-to-end verification on GNOME Wayland.

The application should clearly indicate which milestones and providers are operational as implementation progresses.
