"""Small custom-drawn GTK widgets shared by the dashboard cards."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gtk  # noqa: E402

from ..util import clamp  # noqa: E402
from .draw import draw_logo, draw_music_note, draw_weather_icon, rounded_rect  # noqa: E402


class Meter(Gtk.DrawingArea):
    """Rounded progress bar with an optional gradient fill."""

    def __init__(self, app, value=0.0, color_key="accent", color2_key=None, height=8):
        super().__init__()
        self.app = app
        self.value = clamp(float(value), 0.0, 100.0)
        self.color_key = color_key
        self.color2_key = color2_key
        self.bar_height = int(height)
        self.set_size_request(24, self.bar_height)
        self.set_hexpand(True)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._on_draw)

    def set_value(self, value):
        value = clamp(float(value), 0.0, 100.0)
        if abs(value - self.value) > 0.01:
            self.value = value
            self.queue_draw()

    def _on_draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        if width <= 1 or height <= 1:
            return False
        radius = height / 2.0
        rounded_rect(cr, 0, 0, width, height, radius)
        cr.set_source_rgba(*self.app.rgba("track"))
        cr.fill()
        fraction = clamp(self.value / 100.0, 0.0, 1.0)
        if fraction > 0:
            fill_width = max(height, width * fraction)
            rounded_rect(cr, 0, 0, fill_width, height, radius)
            if self.color2_key:
                grad = __import__("cairo").LinearGradient(0, 0, fill_width, 0)
                grad.add_color_stop_rgba(0.0, *self.app.rgba(self.color_key, fg=True))
                grad.add_color_stop_rgba(1.0, *self.app.rgba(self.color2_key, fg=True))
                cr.set_source(grad)
            else:
                cr.set_source_rgba(*self.app.rgba(self.color_key, fg=True))
            cr.fill()
        return False


class WeatherIcon(Gtk.DrawingArea):
    def __init__(self, app, size=24, code=0, is_day=1):
        super().__init__()
        self.app = app
        self.icon_size = int(size)
        self.code = code
        self.is_day = is_day
        self.set_size_request(self.icon_size, self.icon_size)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._on_draw)

    def set_weather(self, code, is_day=1):
        self.code = code
        self.is_day = is_day
        self.queue_draw()

    def _on_draw(self, widget, cr):
        draw_weather_icon(cr, 0, 0, self.icon_size, self.code, self.is_day, self.app.rgba("weather", fg=True))
        return False


class Logo(Gtk.DrawingArea):
    def __init__(self, app, size=34):
        super().__init__()
        self.app = app
        self.icon_size = int(size)
        self.set_size_request(self.icon_size, self.icon_size)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._on_draw)

    def _on_draw(self, widget, cr):
        draw_logo(cr, self.icon_size, self.icon_size, self.app.fg_alpha())
        return False


class Artwork(Gtk.DrawingArea):
    """Rounded album art with a music-note placeholder."""

    def __init__(self, app, size=56):
        super().__init__()
        self.app = app
        self.icon_size = int(size)
        self.pixbuf = None
        self.set_size_request(self.icon_size, self.icon_size)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._on_draw)

    def set_pixbuf(self, pixbuf):
        self.pixbuf = pixbuf
        self.queue_draw()

    def _on_draw(self, widget, cr):
        size = self.icon_size
        cr.save()
        rounded_rect(cr, 0, 0, size, size, 13)
        cr.clip()
        if self.pixbuf is not None:
            pw, ph = self.pixbuf.get_width(), self.pixbuf.get_height()
            if pw > 0 and ph > 0:
                scale = max(size / float(pw), size / float(ph))
                dw, dh = pw * scale, ph * scale
                cr.translate((size - dw) / 2.0, (size - dh) / 2.0)
                cr.scale(scale, scale)
                Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
                cr.paint()
        else:
            rounded_rect(cr, 0, 0, size, size, 13)
            cr.set_source_rgba(*self.app.rgba("btn"))
            cr.fill()
            draw_music_note(cr, size / 2.0, size / 2.0, size * 0.52, self.app.rgba("accent_strong", fg=True))
        cr.restore()
        return False


def rounded_pixbuf(path, size):
    """Load a square pixbuf from a local file; returns None when unreadable."""
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size * 2, size * 2, False)
    except Exception:  # noqa: BLE001
        return None
