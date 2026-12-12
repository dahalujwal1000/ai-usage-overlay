"""Provider cards for the GTK usage panel."""
import math
import re
from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Gtk

LOW = 25
CRITICAL = 10
SEGMENTS = 24

CSS = """
.service-card { border-radius: 22px; padding: 18px; }
.service-card.claude { background: #ffcfb5; color: #343748; }
.service-card.codex { background: #c4d8ff; color: #253753; }
.service-card.other { background: #e2efe8; color: #343748; }
.service-card.offline { opacity: 0.6; }
.service-name { font-family: "Space Grotesk", sans-serif; font-size: 26px; font-weight: 700; }
.service-meta { font-family: "JetBrains Mono", monospace; font-size: 10px; font-weight: 700; }
.service-metric { font-family: "Space Grotesk", sans-serif; font-size: 48px; font-weight: 700; }
.service-percent { font-family: "Space Grotesk", sans-serif; font-size: 20px; font-weight: 600; }
.service-status { background: #343748; color: #fffdfa; border-radius: 20px; padding: 5px 9px; }
.codex .service-status { background: #fff; color: #343748; }
.service-dot { color: #b8f53b; }
.codex .service-dot { color: #1ba84a; }
.service-divider { min-height: 1px; background: currentColor; opacity: 0.85; }
.service-low { border-radius: 16px; padding: 12px; background: #343748; color: #fffdfa; }
.claude .service-low .service-metric { color: #ffcfb5; }
.codex .service-low .service-metric, .codex .service-low .service-percent { color: #c4d8ff; }
.claude .service-low .service-percent { color: #ffcfb5; }
.service-tag { background: #ffcfb5; color: #343748; border-radius: 4px; padding: 2px 5px; }
.codex .service-tag { background: #c4d8ff; color: #253753; }
.segment { min-height: 14px; border-radius: 3px; background: rgba(13,13,13,.18); }
.segment.filled { background: #343748; }
.codex .segment { background: rgba(255,255,255,.28); }
.codex .segment.filled { background: #fff; }
.service-low .segment { background: #2e2c29; }
.claude .service-low .segment.filled { background: #ffcfb5; }
.codex .service-low .segment.filled { background: #aab6ff; }
"""


def label(text, style, xalign=0):
    widget = Gtk.Label(label=text, xalign=xalign)
    widget.get_style_context().add_class(style)
    return widget


def percent(window):
    used = window.get("used_percent") if isinstance(window, dict) else None
    if isinstance(used, bool) or not isinstance(used, (float, int)) or not math.isfinite(used):
        return None
    return max(0, min(100, 100 - used))


def reset_text(value, now=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return "LEFT", ""
    try:
        now = now or datetime.now().astimezone()
        reset = datetime.fromtimestamp(value).astimezone()
        formatted = reset.strftime("%H:%M") if reset.date() == now.date() else f"{reset.strftime('%b').upper()} {reset.day}, {reset.strftime('%H:%M')}"
        seconds = max(0, int((reset - now).total_seconds()))
        minutes = seconds // 60
        if minutes < 60:
            countdown = f"IN {minutes}M"
        elif minutes < 1440:
            countdown = f"IN {minutes // 60}H {minutes % 60}M"
        else:
            countdown = f"IN {minutes // 1440}D {(minutes % 1440) // 60}H"
        return f"LEFT · RESETS {formatted}", countdown
    except (ValueError, OverflowError, OSError):
        return "LEFT", ""


class SegmentedMeter(Gtk.LevelBar):
    def __init__(self, provider, title, remaining):
        super().__init__()
        self.remaining = remaining
        self.provider = provider
        self.low = remaining is not None and remaining <= LOW
        self.set_min_value(0)
        self.set_max_value(100)
        self.set_value(remaining if remaining is not None else 0)
        self.set_size_request(-1, 14)
        value_text = f"{remaining:g}% remaining" if remaining is not None else "usage unavailable"
        self.get_accessible().set_name(f"{provider} {title}: {value_text}")

    def do_draw(self, cr):
        width = self.get_allocated_width()
        segment_width = max(0, (width - 3 * (SEGMENTS - 1)) / SEGMENTS)
        if self.low:
            filled = (1, 0.812, 0.71, 1) if self.provider == "Claude Code" else (0.769, 0.847, 1, 1)
            empty = (0.18, 0.173, 0.161, 1)
        elif self.provider == "Codex":
            filled, empty = (0.145, 0.216, 0.325, 1), (0.145, 0.216, 0.325, 0.16)
        else:
            filled, empty = (0.051, 0.051, 0.051, 1), (0.051, 0.051, 0.051, 0.18)
        for index in range(SEGMENTS):
            is_filled = self.remaining is not None and (index + 0.5) / SEGMENTS * 100 <= self.remaining
            cr.set_source_rgba(*(filled if is_filled else empty))
            x = index * (segment_width + 3)
            radius = min(3, segment_width / 2, 7)
            cr.new_sub_path()
            cr.arc(x + segment_width - radius, radius, radius, -math.pi / 2, 0)
            cr.arc(x + segment_width - radius, 14 - radius, radius, 0, math.pi / 2)
            cr.arc(x + radius, 14 - radius, radius, math.pi / 2, math.pi)
            cr.arc(x + radius, radius, radius, math.pi, 3 * math.pi / 2)
            cr.close_path()
            cr.fill()
        return False


def metric(provider, title, window):
    remaining = percent(window)
    low = remaining is not None and remaining <= LOW
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    if low:
        box.get_style_context().add_class("service-low")
    row = Gtk.Box(spacing=8)
    row.pack_start(label(title, "service-meta"), True, True, 0)
    number = Gtk.Box(spacing=1)
    number.set_valign(Gtk.Align.BASELINE)
    number.pack_start(label(str(round(remaining)) if remaining is not None else "—", "service-metric", 1), False, False, 0)
    if remaining is not None:
        number.pack_start(label("%", "service-percent"), False, False, 0)
    row.pack_end(number, False, False, 0)
    box.pack_start(row, False, False, 0)
    if low:
        tag = "LIMIT HIT" if remaining == 0 else "CRITICAL" if remaining <= CRITICAL else "RUNNING LOW"
        tag_row = Gtk.Box()
        tag_row.pack_start(label(tag, "service-meta"), False, False, 0)
        tag_row.get_children()[0].get_style_context().add_class("service-tag")
        box.pack_start(tag_row, False, False, 0)
    box.pack_start(SegmentedMeter(provider, title, remaining), False, False, 0)
    left, countdown = reset_text(window.get("reset") if isinstance(window, dict) else None)
    footer = Gtk.Box(spacing=4)
    footer.pack_start(label(left, "service-meta"), True, True, 0)
    if countdown:
        footer.pack_end(label(countdown, "service-meta", 1), False, False, 0)
    box.pack_start(footer, False, False, 0)
    return box


def token_text(item, compact=False):
    usage = item.get("usage")
    if item.get("name") == "Antigravity" and "context" in str(usage):
        return str(usage).upper()
    match = re.search(r"[\d,]+", str(usage)) if usage is not None else None
    if not match:
        return "— TOKENS"
    count = int(match.group().replace(",", ""))
    full = f"{count:,}"
    if compact:
        for limit, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M"), (10**3, "K")):
            if count >= limit:
                full = f"{count / limit:.1f}{suffix}"
                break
    note = "INCL. CACHE" if item.get("name") == "Claude Code" else "SESSION TOTAL"
    return f"{full} TOKENS · {note}"


def fit_tokens(widget, allocation, item):
    full = token_text(item)
    layout = widget.create_pango_layout(full)
    width, _height = layout.get_pixel_size()
    value = token_text(item, compact=width > allocation.width)
    if widget.get_text() != value:
        widget.set_text(value)


def build_card(item):
    name = str(item.get("name") or "Unknown")
    windows = item.get("windows") if isinstance(item.get("windows"), list) else []
    active = bool(item.get("running"))
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    style = card.get_style_context()
    style.add_class("service-card")
    style.add_class("claude" if name == "Claude Code" else "codex" if name == "Codex" else "other")
    if not active and not item.get("usage") and not windows:
        style.add_class("offline")
    row = Gtk.Box(spacing=8)
    row.pack_start(label(name, "service-name"), True, True, 0)
    status = "RUNNING" if active else "IDLE" if item.get("usage") or windows else "OFFLINE"
    pill = Gtk.Box(spacing=5)
    pill.get_style_context().add_class("service-status")
    dot = label("●", "service-dot")
    dot.get_accessible().set_name("")
    pill.pack_start(dot, False, False, 0)
    pill.pack_start(label(status, "service-meta"), False, False, 0)
    row.pack_end(pill, False, False, 0)
    card.pack_start(row, False, False, 0)
    tokens = label(token_text(item), "service-meta")
    tokens.set_ellipsize(3)
    tokens.set_single_line_mode(True)
    tokens.connect("size-allocate", fit_tokens, item)
    card.pack_start(tokens, False, False, 0)
    info = item.get("detail") if name not in ("Claude Code", "Codex") else None
    if item.get("quota_status"):
        info = item["quota_status"]
    elif item.get("quota_updated"):
        info = "QUOTA UPDATED " + datetime.fromtimestamp(item["quota_updated"]).strftime("%H:%M")
    if active and not windows and not info:
        info = "Waiting for a quota update"
    if info:
        detail = label(str(info), "service-meta")
        detail.set_line_wrap(True)
        card.pack_start(detail, False, False, 0)
    divider = Gtk.Box()
    divider.get_style_context().add_class("service-divider")
    card.pack_start(divider, False, False, 0)
    if name in ("Claude Code", "Codex"):
        primary = next((w for w in windows if isinstance(w, dict) and ("5" in str(w.get("label", "")) or "hour" in str(w.get("label", "")).lower())), {})
        weekly = next((w for w in windows if isinstance(w, dict) and ("week" in str(w.get("label", "")).lower() or "7" in str(w.get("label", "")))), {})
        card.pack_start(metric(name, "5H WINDOW", primary), False, False, 0)
        card.pack_start(metric(name, "WEEKLY", weekly), False, False, 0)
    else:
        for window in windows:
            if isinstance(window, dict):
                card.pack_start(metric(name, str(window.get("label", "LIMIT")).upper(), window), False, False, 0)
    return card
