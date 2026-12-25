#!/usr/bin/env python3
"""Desktop companion for locally connected coding assistants."""

import json
import os
import sys
from pathlib import Path
import time
import broker
from fonts import register_fonts

def configure_display():
    if sys.platform != "win32":
        os.environ["GDK_BACKEND"] = "x11"
        return
    os.environ["GDK_BACKEND"] = "win32"
    runtime = Path(sys.executable).parent.parent
    os.environ["GI_TYPELIB_PATH"] = str(runtime / "lib/girepository-1.0")
    os.environ["GSETTINGS_SCHEMA_DIR"] = str(runtime / "share/glib-2.0/schemas")
    os.environ["XDG_DATA_DIRS"] = str(runtime / "share")


configure_display()
import cairo
import cards
import connections
import orbs
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

STATE_FILE = broker.DIRECTORY / "state.json"


class Overlay(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="local.ai.usage.overlay", flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.expanded = False
        self.opened_manually = False
        self.manual_position = None
        self.placed_size = None
        self.drag_start = None
        self.last_pending = set()
        self.sync_time = None
        self.clock_slot = None
        self.state = {}
        self.approvals = []
        self.approval_error = None
        self.connection_notes = {}

    def do_activate(self):
        register_fonts()
        self.window = Gtk.ApplicationWindow(application=self, title="AI usage")
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        self.window.set_app_paintable(True)
        self.window.connect("draw", self.clear_orb_background)
        self.gauges = []
        self.window.connect("size-allocate", self.shape_window)
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_keep_above(True)
        self.window.stick()
        self.window.set_skip_taskbar_hint(True)
        self.window.set_focus_on_map(False)
        self.window.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.window.connect("map-event", self.mapped)
        self.window.connect("configure-event", self.track_move)
        self.user_placed = False
        css = Gtk.CssProvider()
        css.load_from_data((cards.CSS + """
            window.orb-surface, window.orb-surface decoration { background: transparent; border: none; box-shadow: none; }
            button.orb-button { padding: 0; border: 0; background: transparent; box-shadow: none; }
            window { background: #f4f1ed; color: #343748; font-family: "Space Grotesk", Inter, sans-serif; }
            .panel { background: #fffdfa; border: 2px solid #aaa9b6; border-radius: 28px; padding: 18px; box-shadow: 6px 6px 0 #c7c5ce; }
            .title { font-size: 32px; font-weight: 700; letter-spacing: -1.3px; }
            .sync, .live-count { font-family: "JetBrains Mono", monospace; font-weight: 700; font-size: 11px; }
            .stale, .muted { color: #55524b; }
            .card { padding: 12px; background: #f4f1ed; border-radius: 16px; }
            .notice { color: #343748; font-weight: bold; }
            button.control, button.approve, button.decline { background: #fffdfa; color: #343748; border: 2px solid #aaa9b6; border-radius: 12px; padding: 0; min-height: 36px; min-width: 36px; box-shadow: none; }
            button.close-control, button.approve { background: #343748; color: #fffdfa; }
            button:focus { outline: 2px solid #343748; outline-offset: 2px; }
            button.close-control:focus { outline: 2px solid #fffdfa; outline-offset: -5px; }
            textview text { background: #fffdfa; color: #343748; font-family: monospace; }
        """).encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.get_style_context().add_class("frame")
        self.window.add(self.box)
        self.refresh()
        self.window.show_all()
        self.place()
        GLib.timeout_add(500, self.tick)

    def mapped(self, window, _event):
        window.set_keep_above(True)
        window.stick()
        return False

    def track_move(self, window, event):
        if self.user_placed:
            self.manual_position = tuple(window.get_position())
        # The new size arrives after render(). Place again or the panel can sit off screen.
        size = (event.width, event.height)
        if size != self.placed_size:
            self.placed_size = size
            GLib.idle_add(self.place)
        return False

    def place(self):
        display = self.window.get_display()
        if self.drag_start:
            return False
        if self.manual_position:
            x, y = self.manual_position
            monitor = display.get_monitor_at_point(x, y) or display.get_primary_monitor() or display.get_monitor(0)
            if not monitor:
                return False
            area = monitor.get_workarea()
            width, height = self.window.get_size()
            self.window.move(max(area.x, min(x, area.x + area.width - width)), max(area.y, min(y, area.y + area.height - height)))
            return False
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor:
            area = monitor.get_workarea()
            width, _height = self.window.get_size()
            self.window.move(area.x + area.width - width - 20, area.y + 20)
        return False

    def drag_handle(self, child, clickable=False):
        handle = Gtk.EventBox()
        handle.set_visible_window(True)
        handle.set_app_paintable(True)
        handle.set_above_child(True)
        handle.add(child)
        handle.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)

        def press(widget, event):
            if clickable and event.button == 3:
                menu = Gtk.Menu()
                close = Gtk.MenuItem(label="Quit AI Usage Overlay")
                close.connect("activate", lambda _: self.quit())
                menu.append(close)
                menu.attach_to_widget(widget, None)
                menu.connect("selection-done", lambda popup: popup.destroy())
                menu.show_all()
                menu.popup_at_pointer(event)
                return True
            if event.button != 1:
                return False
            self.drag_start = (event.x_root, event.y_root, *self.window.get_position())
            self.dragged = False
            return True

        def motion(widget, event):
            if self.drag_start:
                px, py, x, y = self.drag_start
                dx, dy = round(event.x_root - px), round(event.y_root - py)
                if max(abs(dx), abs(dy)) >= 5:
                    self.dragged = True
                    self.user_placed = True
                    self.manual_position = (x + dx, y + dy)
                    self.window.move(*self.manual_position)
            return True

        def release(widget, event):
            if event.button == 1 and self.drag_start:
                self.drag_start = None
                if clickable and not self.dragged:
                    self.toggle(child)
                else:
                    self.place()
            return True

        handle.connect("button-press-event", press)
        handle.connect("motion-notify-event", motion)
        handle.connect("button-release-event", release)
        return handle

    def label(self, text, css=None):
        label = Gtk.Label(label=str(text), xalign=0)
        label.set_line_wrap(True)
        label.set_selectable(False)
        if css:
            label.get_style_context().add_class(css)
        return label

    def toggle(self, _button=None):
        self.expanded = not self.expanded
        self.opened_manually = self.expanded and not self.last_pending
        self.render()

    def refresh(self):
        try:
            with STATE_FILE.open(encoding="utf-8") as stream:
                data = json.load(stream)
                if isinstance(data, dict) and "providers" in data:
                    self.sync_time = os.fstat(stream.fileno()).st_mtime
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        if self.sync_time and time.time() - self.sync_time > 35:
            data = {"providers": [], "notice": "Live updates paused. Reconnecting…"}
        try:
            pending = broker.call({"action": "list"}, timeout=0.2)
            if not isinstance(pending, list):
                pending = []
        except (OSError, ValueError):
            pending = []
        ids = {str(item.get("id")) for item in pending if isinstance(item, dict) and item.get("id")} if isinstance(pending, list) else set()
        wake = bool(ids - self.last_pending)
        self.last_pending = ids
        was_expanded = self.expanded
        if wake:
            self.expanded = True
            self.window.show()
        elif not ids and not self.opened_manually:
            self.expanded = False
        slot = int(time.time() // 30)
        if self.clock_slot is None or data != self.state or pending != self.approvals or wake or (self.expanded and slot != self.clock_slot):
            update_only = (self.expanded and was_expanded and getattr(self, "summary", None) is not None
                           and pending == self.approvals and self.summary.get_mapped())
            self.clock_slot = slot
            self.state = data
            self.approvals = pending
            if update_only:
                self.update_summary()
            else:
                self.render()

    def reply(self, _button, request_id, decision):
        try:
            result = broker.call({"action": "reply", "id": request_id, "decision": decision}, timeout=0.5)
            self.approval_error = None if result.get("ok") else result.get("error", "Request expired")
        except (OSError, ValueError):
            self.approval_error = "Approval connection unavailable"
        self.refresh()
        self.render()

    def connect_approvals(self, _button, name):
        try:
            connections.connect(name)
            self.connection_notes[name] = connections.NEXT_STEP[name]
        except (OSError, ValueError, AttributeError, TypeError) as error:
            print(f"Could not connect {name} approvals: {error}", file=sys.stderr)
            self.connection_notes[name] = f"Could not update ~/{connections.SETTINGS[name]}. Check that it is valid JSON and writable."
        self.render()

    def connection_card(self, name, missing, note):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("card")
        if missing:
            card.pack_start(self.label(f"{name} approvals are not connected", "notice"), False, False, 0)
            note = note or "Permission requests cannot open this panel yet."
        card.pack_start(self.label(note, "muted"), False, False, 0)
        if missing:
            button = Gtk.Button(label="Connect approvals")
            button.set_tooltip_text(f"Adds a permission hook to ~/{connections.SETTINGS[name]}")
            button.get_style_context().add_class("approve")
            button.connect("clicked", self.connect_approvals, name)
            card.pack_start(button, False, False, 0)
        return card

    def update_connections(self, names):
        """Rebuild only on change, so a usage update cannot interrupt a click."""
        state = [(name, connections.approvals_missing(name), self.connection_notes.get(name)) for name in names]
        state = [entry for entry in state if entry[1] or entry[2]]
        if state == self.connection_state:
            return
        self.connection_state = state
        for child in self.connection_box.get_children():
            child.destroy()
        for entry in state:
            self.connection_box.pack_start(self.connection_card(*entry), False, False, 0)
        self.connection_box.set_no_show_all(not state)
        self.connection_box.set_visible(bool(state))
        self.connection_box.show_all()

    def tick(self):
        if self.drag_start:
            return True
        self.refresh()
        return True

    def clear_orb_background(self, window, cr):
        if not self.expanded:
            cr.save()
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.paint()
            cr.restore()
        return False

    def shape_window(self, *_args):
        surface = self.window.get_window()
        if not surface:
            return False
        region = None
        if not self.expanded and self.gauges:
            region = cairo.Region()
            for gauge in self.gauges:
                origin = gauge.translate_coordinates(self.window, 0, 0)
                if origin is None:
                    continue
                region.union(orbs.shape_region(*origin))
        try:
            surface.shape_combine_region(region, 0, 0)
        except (AttributeError, NotImplementedError):
            pass
        if region is None:
            region = cairo.Region(cairo.RectangleInt(0, 0, surface.get_width(), surface.get_height()))
        try:
            surface.input_shape_combine_region(region, 0, 0)
        except (AttributeError, NotImplementedError):
            pass
        return False

    def render(self):
        for child in self.box.get_children():
            self.box.remove(child)
        self.window.resize(1, 1)
        self.summary = None
        if not self.expanded:
            self.window.get_style_context().add_class("orb-surface")
            self.box.get_style_context().add_class("compact")
            self.box.set_size_request(-1, -1)
            active = [item for item in self.state.get("providers", []) if item.get("running")]
            row = Gtk.Box(spacing=8)
            self.gauges = []
            for item in active or [{"name": "Idle"}]:
                gauge = orbs.make_orb(item, self.toggle)
                handle = self.drag_handle(gauge, clickable=True)
                handle.set_tooltip_text(gauge.get_accessible().get_name())
                row.pack_start(handle, False, False, 0)
                self.gauges.append(gauge)
            self.box.pack_start(row, False, False, 0)
        else:
            self.window.get_style_context().remove_class("orb-surface")
            self.box.get_style_context().remove_class("compact")
            self.build_expanded()
        self.window.show_all()
        GLib.idle_add(self.place)
        GLib.idle_add(self.shape_window)

    def build_expanded(self):
        self.box.set_size_request(420, -1)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        panel.set_margin_start(16)
        panel.set_margin_end(16)
        panel.set_margin_top(16)
        panel.set_margin_bottom(16)
        panel.get_style_context().add_class("panel")
        self.box.pack_start(panel, True, True, 0)
        header = Gtk.Box(spacing=8)
        title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        title.pack_start(self.label("AI usage", "title"), False, False, 0)
        self.clock = self.label("", "sync")
        title.pack_start(self.clock, False, False, 0)
        header.pack_start(self.drag_handle(title), True, True, 0)
        for name in ("Minimise", "Close"):
            button = Gtk.Button()
            icon = cairo.ImageSurface(cairo.FORMAT_ARGB32, 20, 20)
            pen = cairo.Context(icon)
            pen.set_line_cap(cairo.LINE_CAP_ROUND)
            pen.set_line_width(2.5)
            if name == "Close":
                pen.set_source_rgb(1, 0.99, 0.98)
                pen.move_to(5, 5)
                pen.line_to(15, 15)
                pen.move_to(15, 5)
                pen.line_to(5, 15)
            else:
                pen.set_source_rgb(0.20, 0.22, 0.28)
                pen.move_to(4, 10)
                pen.line_to(16, 10)
            pen.stroke()
            button.set_image(Gtk.Image.new_from_surface(icon))
            button.set_valign(Gtk.Align.START)
            button.get_style_context().add_class("control")
            button.set_tooltip_text(name)
            button.get_accessible().set_name(name)
            if name == "Close":
                button.get_style_context().add_class("close-control")
                button.connect("clicked", lambda _: self.quit())
            else:
                button.connect("clicked", self.toggle)
            header.pack_start(button, False, False, 0)
        panel.pack_start(header, False, False, 0)
        scroll_view = Gtk.ScrolledWindow()
        scroll_view.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        display = self.window.get_display()
        monitor = display.get_monitor_at_window(self.window.get_window()) if self.window.get_realized() else display.get_monitor(0)
        scroll_view.set_max_content_height(min(600, max(160, monitor.get_workarea().height - 215)))
        scroll_view.set_propagate_natural_height(True)
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        scroll_view.add(content_box)
        panel.pack_start(scroll_view, True, True, 0)
        if self.approval_error:
            content_box.pack_start(self.label(self.approval_error, "notice"), False, False, 0)
        for approval in self.approvals:
            if not isinstance(approval, dict) or not approval.get("id"):
                continue
            # A request proves the hook works, so the setup note is done.
            self.connection_notes.pop(str(approval.get("provider")), None)
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("card")
            card.pack_start(self.label(f"{approval.get('provider', 'Assistant')} requests approval", "notice"), False, False, 0)
            card.pack_start(self.label(approval.get("cwd") or "Project unavailable", "muted"), False, False, 0)
            if approval.get("session_id"):
                card.pack_start(self.label(f"Session: {approval['session_id']}", "muted"), False, False, 0)
            card.pack_start(self.label("Decision applies to this request", "muted"), False, False, 0)
            tool_input = approval.get("tool_input") or {}
            command = tool_input.get("command") if isinstance(tool_input, dict) else None
            content = command if isinstance(command, str) else json.dumps(tool_input, indent=2, ensure_ascii=False)
            if isinstance(command, str) and len(tool_input) > 1:
                extra = {key: value for key, value in tool_input.items() if key != "command"}
                content += "\n\n" + json.dumps(extra, indent=2, ensure_ascii=False)
            card.pack_start(self.label(approval.get("tool_name") or "Tool request", "provider-name"), False, False, 0)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(70)
            scroll.set_max_content_height(150)
            scroll.set_propagate_natural_height(True)
            text = Gtk.TextView()
            text.set_editable(False)
            text.set_cursor_visible(False)
            text.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            text.get_buffer().set_text(str(content))
            scroll.add(text)
            card.pack_start(scroll, False, True, 0)
            actions = Gtk.Box(spacing=6)
            for title, decision in (("Approve once", "allow"), ("Decline", "deny")):
                button = Gtk.Button(label=title)
                button.get_style_context().add_class("approve" if decision == "allow" else "decline")
                button.connect("clicked", self.reply, approval["id"], decision)
                actions.pack_start(button, True, True, 0)
            card.pack_start(actions, False, False, 0)
            content_box.pack_start(card, False, False, 0)
        self.connection_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.connection_state = None
        content_box.pack_start(self.connection_box, False, False, 0)
        self.summary = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content_box.pack_start(self.summary, False, False, 0)
        self.footer = self.label("", "live-count")
        panel.pack_start(self.footer, False, False, 0)
        self.update_summary()

    def update_summary(self):
        for child in self.summary.get_children():
            child.destroy()
        active = [item for item in self.state.get("providers", []) if item.get("running")]
        self.update_connections([item["name"] for item in active])
        stamp = self.sync_time
        self.clock.set_text(time.strftime("%a %d %b · %H:%M", time.localtime(stamp)).upper()
                            if stamp else "WAITING FOR SYNC")
        notice = self.state.get("notice")
        if notice:
            self.summary.pack_start(self.label(notice, "notice"), False, False, 0)
        if not active and not notice:
            message = "No supported coding tool is running." if self.state else "Waiting for tool detection…"
            self.summary.pack_start(self.label(message, "muted"), False, False, 0)
        for item in active:
            if item.get("done"):
                self.summary.pack_start(self.label(f"{item['name']} · Done", "notice"), False, False, 0)
            self.summary.pack_start(cards.build_card(item), False, False, 0)
        count = len(active)
        self.footer.set_markup(f'<span foreground="#1ba84a">●</span>  {count} AGENT{"S" if count != 1 else ""} LIVE')
        self.summary.show_all()


if __name__ == "__main__":
    Overlay().run(None)
