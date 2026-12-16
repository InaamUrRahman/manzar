"""Compact clock layouts: Panorama, Portrait and Compact."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..services.weather import weather_text
from ..util import (
    clock_parts, format_long_date, format_short_date, format_temp, now_in, utc_offset_label,
)
from .base import make_label
from .common import WeatherIcon

MINI_SIZES = {
    "panorama": (570, 232),
    "portrait": (348, 420),
    "compact": (320, 150),
}


class MiniView(Gtk.EventBox):
    def __init__(self, app, layout):
        super().__init__(visible_window=True)
        self.app = app
        self.layout = layout
        self._bindings = []
        self._last = {}
        self.get_style_context().add_class("mini-wrap")
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.root = Gtk.Box()
        self.root.get_style_context().add_class("mini-root")
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)
        self.add(self.root)

        self.icon = None
        self.temp_lbl = None
        self.cond_lbl = None
        self.detail_lbl = None
        self.asof_lbl = None
        if layout == "panorama":
            self._build_panorama()
        elif layout == "portrait":
            self._build_portrait()
        else:
            self._build_compact()

        self._weather_handler = app.weather.connect("updated", self._on_weather_changed)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK)
        self.connect("button-press-event", self._on_press)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("button-release-event", self._on_release)
        self._update_weather()
        self.tick()

    def after_show(self):
        """Re-apply visibility after the window's show_all pass."""
        self._update_weather()
        self.tick_clock()

    def cleanup(self):
        if getattr(self, "_weather_handler", None) is not None:
            try:
                self.app.weather.disconnect(self._weather_handler)
            except Exception:  # noqa: BLE001
                pass
            self._weather_handler = None

    def _on_weather_changed(self, *_args):
        self._update_weather()

    # -- dragging -----------------------------------------------------------
    def _on_press(self, _widget, event):
        if event.button == 3 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.app.window.popup_main_menu(event)
            return True
        if event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.app.window.begin_drag(event.x_root, event.y_root)
            return True
        return False

    def _on_motion(self, _widget, event):
        if self.app.window.is_dragging:
            self.app.window.drag_to(event.x_root, event.y_root)
            return True
        return False

    def _on_release(self, _widget, _event):
        if self.app.window.is_dragging:
            self.app.window.end_drag()
            return True
        return False

    # -- layouts ------------------------------------------------------------
    def _build_panorama(self):
        self.root.set_orientation(Gtk.Orientation.HORIZONTAL)
        self.root.set_spacing(18)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        left.set_hexpand(True)
        left.set_valign(Gtk.Align.CENTER)
        self.city_lbl = make_label("", "mini-city-pano")
        time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.time_lbl = make_label("", "mini-time-pano")
        self.ampm_lbl = make_label("", "mini-ampm-pano")
        self.ampm_lbl.set_valign(Gtk.Align.END)
        self.ampm_lbl.set_margin_bottom(16)
        time_row.pack_start(self.time_lbl, False, False, 0)
        time_row.pack_start(self.ampm_lbl, False, False, 0)
        self.date_lbl = make_label("", "mini-date-pano")
        self.date_lbl.set_margin_top(2)
        left.pack_start(self.city_lbl, False, False, 0)
        left.pack_start(time_row, False, False, 0)
        left.pack_start(self.date_lbl, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.get_style_context().add_class("manzar-sep-v")
        sep.set_margin_top(10)
        sep.set_margin_bottom(10)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        right.set_size_request(176, -1)
        right.set_valign(Gtk.Align.CENTER)
        self.icon = WeatherIcon(self.app, 44)
        self.icon.set_halign(Gtk.Align.CENTER)
        self.temp_lbl = make_label("", "mini-temp-pano", xalign=0.5, halign=Gtk.Align.CENTER)
        self.cond_lbl = make_label("", "mini-cond-pano", xalign=0.5, halign=Gtk.Align.CENTER)
        self.asof_lbl = make_label("", "mini-asof", xalign=0.5, halign=Gtk.Align.CENTER)
        self.asof_lbl.set_margin_top(6)
        right.pack_start(self.icon, False, False, 0)
        right.pack_start(self.temp_lbl, False, False, 0)
        right.pack_start(self.cond_lbl, False, False, 0)
        right.pack_start(self.asof_lbl, False, False, 0)

        self.root.pack_start(left, True, True, 0)
        self.root.pack_start(sep, False, False, 0)
        self.root.pack_start(right, False, False, 0)

    def _build_portrait(self):
        self.root.set_orientation(Gtk.Orientation.VERTICAL)
        self.root.set_spacing(0)
        self.city_lbl = make_label("", "mini-city", xalign=0.5, halign=Gtk.Align.CENTER)
        self.root.pack_start(self.city_lbl, False, False, 0)
        top_space = Gtk.Box()
        top_space.set_vexpand(True)
        self.root.pack_start(top_space, True, True, 0)

        time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        time_row.set_halign(Gtk.Align.CENTER)
        self.time_lbl = make_label("", "mini-time-port")
        self.ampm_lbl = make_label("", "mini-ampm-port")
        self.ampm_lbl.set_valign(Gtk.Align.END)
        self.ampm_lbl.set_margin_bottom(16)
        time_row.pack_start(self.time_lbl, False, False, 0)
        time_row.pack_start(self.ampm_lbl, False, False, 0)
        self.root.pack_start(time_row, False, False, 0)

        self.date_lbl = make_label("", "mini-date-port", xalign=0.5, halign=Gtk.Align.CENTER)
        self.date_lbl.set_margin_top(2)
        self.root.pack_start(self.date_lbl, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.get_style_context().add_class("manzar-sep")
        sep.set_margin_top(12)
        sep.set_margin_bottom(10)
        sep.set_margin_start(4)
        sep.set_margin_end(4)
        self.root.pack_start(sep, False, False, 0)

        middle_space = Gtk.Box()
        middle_space.set_vexpand(True)
        self.root.pack_start(middle_space, True, True, 0)

        weather_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        weather_row.set_halign(Gtk.Align.CENTER)
        self.icon = WeatherIcon(self.app, 44)
        self.temp_lbl = make_label("", "mini-temp-port")
        weather_row.pack_start(self.icon, False, False, 0)
        weather_row.pack_start(self.temp_lbl, False, False, 0)
        self.root.pack_start(weather_row, False, False, 0)

        self.cond_lbl = make_label("", "mini-cond-port", xalign=0.5, halign=Gtk.Align.CENTER)
        self.cond_lbl.set_margin_top(2)
        self.root.pack_start(self.cond_lbl, False, False, 0)

        self.detail_lbl = make_label("", "mini-detail", xalign=0.5, halign=Gtk.Align.CENTER)
        self.detail_lbl.set_margin_top(6)
        self.root.pack_start(self.detail_lbl, False, False, 0)

        bottom_space = Gtk.Box()
        bottom_space.set_vexpand(True)
        self.root.pack_start(bottom_space, True, True, 0)

        self.asof_lbl = make_label("", "mini-asof", xalign=0.5, halign=Gtk.Align.CENTER)
        self.root.pack_start(self.asof_lbl, False, False, 0)

    def _build_compact(self):
        self.root.set_orientation(Gtk.Orientation.HORIZONTAL)
        self.root.set_spacing(10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        left.set_hexpand(True)
        left.set_valign(Gtk.Align.CENTER)
        self.city_lbl = make_label("", "mini-city")
        time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.time_lbl = make_label("", "mini-time-comp")
        self.ampm_lbl = make_label("", "mini-ampm-comp")
        self.ampm_lbl.set_valign(Gtk.Align.END)
        self.ampm_lbl.set_margin_bottom(7)
        time_row.pack_start(self.time_lbl, False, False, 0)
        time_row.pack_start(self.ampm_lbl, False, False, 0)
        self.date_lbl = make_label("", "mini-date-comp")
        left.pack_start(self.city_lbl, False, False, 0)
        left.pack_start(time_row, False, False, 0)
        left.pack_start(self.date_lbl, False, False, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        right.set_valign(Gtk.Align.CENTER)
        self.icon = WeatherIcon(self.app, 30)
        self.icon.set_halign(Gtk.Align.END)
        self.temp_lbl = make_label("", "mini-temp-comp", xalign=1.0, halign=Gtk.Align.END)
        self.cond_lbl = make_label("", "mini-cond-comp", xalign=1.0, halign=Gtk.Align.END, ellipsize=3, max_width_chars=14)
        right.pack_start(self.icon, False, False, 0)
        right.pack_start(self.temp_lbl, False, False, 0)
        right.pack_start(self.cond_lbl, False, False, 0)
        self.root.pack_start(left, True, True, 0)
        self.root.pack_start(right, False, False, 0)
        self.asof_lbl = None

    # -- data ---------------------------------------------------------------
    def _update_weather(self):
        service = self.app.weather
        data = service.data
        if not data or not data.get("current"):
            if self.icon is not None:
                self.icon.set_visible(False)
            self.temp_lbl.set_text("—")
            self.cond_lbl.set_text("Loading weather…" if service.loading else "No weather data")
            if self.detail_lbl is not None:
                self.detail_lbl.set_text("")
            if self.asof_lbl is not None:
                self.asof_lbl.set_text("")
            return
        cur = data["current"]
        if self.icon is not None:
            self.icon.set_visible(True)
            self.icon.set_weather(cur.get("code", 0), cur.get("is_day", 1))
        self.temp_lbl.set_text(format_temp(cur.get("temp")))
        self.cond_lbl.set_text(weather_text(cur.get("code")))
        if self.detail_lbl is not None:
            parts = ["Feels like %s" % format_temp(cur.get("feels"))]
            if cur.get("humidity") is not None:
                parts.append("Humidity %d%%" % int(round(float(cur["humidity"]))))
            self.detail_lbl.set_text("  ·  ".join(parts))
        if self.asof_lbl is not None:
            api_time = cur.get("time") or ""
            clock_part = api_time[11:16] if len(api_time) >= 16 else ""
            text = ("As of " + clock_part) if clock_part else ""
            if service.error:
                text = (text + " · cached") if text else "Cached reading"
            self.asof_lbl.set_text(text)

    def tick(self, _now=None):
        self.tick_clock()

    def tick_clock(self):
        app = self.app
        tz = app.store.get("location.timezone")
        now = now_in(tz)
        time24 = bool(app.store.get("time24", False))
        clock_text, suffix = clock_parts(now, time24)
        if self._last.get("time") != (clock_text, suffix):
            self._last["time"] = (clock_text, suffix)
            self.time_lbl.set_text(clock_text)
            self.ampm_lbl.set_text(suffix)
            self.ampm_lbl.set_visible(bool(suffix))
        if self.layout == "compact":
            date_text = format_short_date(now)
        else:
            date_text = format_long_date(now)
        if self._last.get("date") != date_text:
            self._last["date"] = date_text
            self.date_lbl.set_text(date_text)
        city = str(app.store.get("location.name", "")).upper()
        if self.layout == "panorama":
            city_text = "%s  /  %s" % (city, utc_offset_label(now))
        else:
            city_text = city
        if self._last.get("city") != city_text:
            self._last["city"] = city_text
            self.city_lbl.set_text(city_text)
