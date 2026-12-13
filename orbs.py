"""Accessible compact provider buttons with poster-style circular meters."""

import math
from usage import quota_window

import cairo
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

WIDTH = HEIGHT = 88
COLORS = {'Claude Code': (1.0, 207 / 255, 181 / 255),
          'Codex': (196 / 255, 216 / 255, 1.0),
          'OpenCode': (193 / 255, 237 / 255, 211 / 255),
          'Antigravity': (255 / 255, 226 / 255, 170 / 255)}


def window_value(item, weekly=False):
    value = quota_window(item, weekly).get("used_percent")
    if isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0, min(100, value))
    return None


def shape_region(x=0, y=0):
    """Clip the floating window and its hit target to the disc."""
    region = cairo.Region()
    radius = WIDTH / 2
    for row in range(HEIGHT):
        half = math.sqrt(radius ** 2 - (row + 0.5 - radius) ** 2)
        left = math.ceil(radius - half - 0.5)
        region.union(cairo.RectangleInt(x + left, y + row, WIDTH - 2 * left, 1))
    return region


def make_orb(item, toggle):
    name = item.get('name', 'Assistant')
    used = window_value(item)
    weekly = window_value(item, weekly=True)
    if not item.get('running'):
        used = weekly = None
    text_color = (37 / 255, 55 / 255, 83 / 255) if name == 'Codex' else (52 / 255, 55 / 255, 72 / 255)
    color = COLORS.get(name, (0.72, 0.72, 0.72)) if item.get('running') else (0.7, 0.7, 0.7)
    name_short = {'Claude Code': 'CLAUDE', 'Codex': 'CODEX', 'OpenCode': 'OPENCODE', 'Antigravity': 'ANTIGRAVITY'}.get(name, name.upper())
    label = f'{name}: ' + (f'{used:.0f}% of 5-hour window used' if used is not None else '5-hour usage unavailable')
    label += ', ' + (f'{100 - weekly:.0f}% of weekly left' if weekly is not None else 'weekly usage unavailable')
    done = item.get('done')
    if done:
        color = (0.72, 0.96, 0.80)
        text_color = (0.04, 0.32, 0.20)
        label = f'{name}: Done. {label}'
    label += '. Click to open usage. Right-click to quit'

    button = Gtk.Button()
    button.set_size_request(WIDTH, HEIGHT)
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.get_style_context().add_class('orb-button')
    button.get_accessible().set_name(label)
    button.connect('clicked', lambda *_: toggle())

    def draw(widget, cr):
        cr.set_source_rgb(*color)
        cr.arc(WIDTH / 2, HEIGHT / 2, WIDTH / 2, 0, math.tau)
        cr.fill()
        cr.set_line_width(3)
        cr.set_source_rgba(*text_color, 0.28 if name == 'Codex' else 0.18)
        if name == 'Claude Code':
            cr.set_dash([4, 4.1])
        cr.arc(44, 44, 39, 0, 2 * math.pi)
        cr.stroke()
        cr.set_dash([])
        if used is not None and used > 0:
            cr.set_source_rgb(*text_color)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.arc(44, 44, 39, -math.pi / 2, -math.pi / 2 + 2 * math.pi * used / 100)
            cr.stroke()

        def centered(value, y, size, family, weight=cairo.FONT_WEIGHT_BOLD):
            cr.select_font_face(family, cairo.FONT_SLANT_NORMAL, weight)
            cr.set_font_size(size)
            extents = cr.text_extents(value)
            cr.move_to(44 - extents.width / 2 - extents.x_bearing, y)
            cr.show_text(value)

        cr.set_source_rgb(*text_color)
        centered(name_short, 32, 8, 'JetBrains Mono')
        if done:
            centered('Done', 53, 20, 'Space Grotesk')
        else:
            centered(f'{used:.0f}%' if used is not None else '—', 53, 23, 'Space Grotesk')
        centered(f'WK {100 - weekly:.0f}% LEFT' if weekly is not None else 'WK —', 65, 8, 'JetBrains Mono')
        if widget.has_focus():
            cr.set_source_rgb(0.05, 0.05, 0.05)
            cr.set_line_width(2)
            cr.new_path()
            cr.arc(44, 44, 42, 0, 2 * math.pi)
            cr.stroke()
        return True

    button.connect('draw', draw)
    return button
