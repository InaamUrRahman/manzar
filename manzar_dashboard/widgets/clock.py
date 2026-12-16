"""The big clock card: city time, date, current weather, forecast and Azan times."""
from __future__ import annotations

from datetime import datetime

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..services.prayer import PRAYER_NAMES, method_short, next_prayer, school_label
from ..services.weather import weather_text
from ..util import (
    clock_parts, format_hhmm, format_long_date, format_temp, now_in, utc_offset_label,
)
from .base import ManzarCard, make_label
from .common import WeatherIcon


class ClockCard(ManzarCard):
    def __init__(self, app):
        super().__init__(app, "clock")
        self._last = {}
        self._next_name = "__unset__"
        self._prayer_labels = {}
        self._asof_weather = None
        self._asof_prayer = None
        widgets = app.store.get("widgets", {})

        # --- city, time and date ---
        self.city_label = make_label("", "clock-city", xalign=0.5, halign=Gtk.Align.CENTER)
        self.city_label.set_margin_top(2)
        self.box.pack_start(self.city_label, False, False, 0)

        time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        time_row.set_halign(Gtk.Align.CENTER)
        time_row.set_margin_top(2)
        self.time_label = make_label("", "clock-time", xalign=1.0)
        self.ampm_label = make_label("", "clock-ampm", xalign=0.0)
        self.ampm_label.set_valign(Gtk.Align.END)
        self.ampm_label.set_margin_bottom(24)
        time_row.pack_start(self.time_label, False, False, 0)
        time_row.pack_start(self.ampm_label, False, False, 0)
        self.box.pack_start(time_row, False, False, 0)

        self.date_label = make_label("", "clock-date", xalign=0.5, halign=Gtk.Align.CENTER)
        self.date_label.set_margin_top(2)
        self.box.pack_start(self.date_label, False, False, 0)

        # --- current weather ---
        self.weather_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.weather_row.set_halign(Gtk.Align.CENTER)
        self.weather_row.set_margin_top(10)
        self.box.pack_start(self.weather_row, False, False, 0)

        spacer1 = Gtk.Box()
        spacer1.set_vexpand(True)
        self.box.pack_start(spacer1, True, True, 0)

        # --- forecast section ---
        self.forecast_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.box.pack_start(self.forecast_section, False, False, 0)
        self.forecast_section.pack_start(self._separator(), False, False, 0)
        forecast_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        forecast_header.set_margin_top(10)
        forecast_header.pack_start(make_label("7-DAY FORECAST", "t-section"), False, False, 0)
        self.asof_label = make_label("", "t-asof", xalign=1.0, ellipsize=3)
        forecast_header.pack_end(self.asof_label, False, False, 0)
        self.forecast_section.pack_start(forecast_header, False, False, 0)
        self.forecast_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, homogeneous=True, spacing=2)
        self.forecast_row.set_margin_top(10)
        self.forecast_section.pack_start(self.forecast_row, False, False, 0)

        spacer2 = Gtk.Box()
        spacer2.set_vexpand(True)
        self.box.pack_start(spacer2, True, True, 0)

        # --- prayer section ---
        self.prayer_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.box.pack_start(self.prayer_section, False, False, 0)
        self.prayer_section.pack_start(self._separator(), False, False, 0)
        prayer_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        prayer_header.set_margin_top(10)
        prayer_header.pack_start(make_label("AZAN TIMES", "t-section"), False, False, 0)
        self.prayer_context = make_label("", "t-context", xalign=1.0)
        prayer_header.pack_end(self.prayer_context, False, False, 0)
        self.prayer_section.pack_start(prayer_header, False, False, 0)
        self.prayer_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, homogeneous=True, spacing=2)
        self.prayer_row.set_margin_top(8)
        self.prayer_row.set_margin_bottom(2)
        self.prayer_section.pack_start(self.prayer_row, False, False, 0)

        self.bind(app.weather, "updated", self._on_weather)
        self.bind(app.prayer, "updated", self._on_prayer)
        self.bind(app.store, "changed", self._on_store_changed)
        self._apply_section_visibility(force=True)
        self._on_weather()
        self._on_prayer()
        self.tick()
        self._last = {}

    def after_show(self):
        """Re-apply visibility after the window's show_all pass."""
        self._apply_section_visibility(force=True)
        self.tick()

    def _on_store_changed(self, _store, key):
        if key == "time24":
            self._on_prayer()
            self.tick()

    @staticmethod
    def _separator():
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.get_style_context().add_class("manzar-sep")
        sep.set_margin_top(6)
        return sep

    def _apply_section_visibility(self, force=False):
        widgets = self.app.store.get("widgets", {})
        show_weather = bool(widgets.get("weather", True))
        show_prayer = bool(widgets.get("prayer", True))
        state = (show_weather, show_prayer)
        if not force and getattr(self, "_vis_state", None) == state:
            return
        self._vis_state = state
        self.weather_row.set_visible(show_weather)
        self.forecast_section.set_visible(show_weather)
        self.prayer_section.set_visible(show_prayer)

    # -- weather ------------------------------------------------------------
    def _on_weather(self, *_args):
        self._rebuild_weather()
        self._rebuild_forecast()
        self._update_asof()

    def _clear(self, container):
        for child in container.get_children():
            child.destroy()

    def _rebuild_weather(self):
        self._clear(self.weather_row)
        widgets = self.app.store.get("widgets", {})
        if not widgets.get("weather", True):
            return
        data = self.app.weather.data
        if not data or not data.get("current"):
            message = "Loading weather…" if self.app.weather.loading else "Weather unavailable"
            self.weather_row.pack_start(make_label(message, "t-weather"), False, False, 0)
            self.weather_row.show_all()
            return
        cur = data["current"]
        icon = WeatherIcon(self.app, 22, cur.get("code", 0), cur.get("is_day", 1))
        self.weather_row.pack_start(icon, False, False, 0)
        summary = "%s  %s" % (format_temp(cur.get("temp")), weather_text(cur.get("code")))
        self.weather_row.pack_start(make_label(summary, "t-weather-strong"), False, False, 0)
        self.weather_row.pack_start(make_label("·", "t-weather-dot"), False, False, 0)
        self.weather_row.pack_start(
            make_label("Feels like %s" % format_temp(cur.get("feels")), "t-weather"), False, False, 0
        )
        if cur.get("humidity") is not None:
            self.weather_row.pack_start(make_label("·", "t-weather-dot"), False, False, 0)
            self.weather_row.pack_start(
                make_label("Humidity %d%%" % int(round(float(cur["humidity"]))), "t-weather"), False, False, 0
            )
        self.weather_row.show_all()

    def _rebuild_forecast(self):
        self._clear(self.forecast_row)
        widgets = self.app.store.get("widgets", {})
        if not widgets.get("weather", True):
            return
        data = self.app.weather.data
        if not data or not data.get("daily"):
            self.forecast_row.pack_start(
                make_label("No forecast available yet", "t-weather", xalign=0.5), True, True, 0
            )
            self.forecast_row.show_all()
            return
        tz = self.app.store.get("location.timezone")
        today = now_in(tz).date()
        for day in data["daily"][:7]:
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            column.set_halign(Gtk.Align.CENTER)
            try:
                day_date = datetime.strptime(day["date"], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                continue
            is_today = day_date == today
            day_text = "Today" if is_today else day_date.strftime("%a %d").replace(" 0", " ")
            day_label = make_label(
                day_text, "t-forecast-day" + (" today" if is_today else ""), xalign=0.5, halign=Gtk.Align.CENTER
            )
            column.pack_start(day_label, False, False, 0)
            column.pack_start(WeatherIcon(self.app, 34, day.get("code", 0), 1), False, False, 0)
            temps = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            temps.set_halign(Gtk.Align.CENTER)
            temps.pack_start(make_label(self._temp_text(day.get("tmax")), "t-temp-high"), False, False, 0)
            temps.pack_start(make_label(self._temp_text(day.get("tmin")), "t-temp-low"), False, False, 0)
            column.pack_start(temps, False, False, 0)
            self.forecast_row.pack_start(column, True, True, 0)
        self.forecast_row.show_all()

    @staticmethod
    def _temp_text(value):
        if value is None:
            return "—"
        return "%d°" % int(round(float(value)))

    def _update_asof(self):
        data = self.app.weather.data
        text = ""
        if data and data.get("current"):
            api_time = data["current"].get("time") or ""
            clock_part = api_time[11:16] if len(api_time) >= 16 else ""
            if clock_part:
                text = "As of " + clock_part
            if self.app.weather.error:
                text = (text + " · cached") if text else "Cached reading"
            if self.app.weather.loading:
                text = (text + " · updating") if text else "Updating…"
        elif self.app.weather.error:
            text = "Offline"
        if text != self._asof_weather:
            self._asof_weather = text
            self.asof_label.set_text(text)
        tooltip = ""
        if self.app.weather.error and data:
            tooltip = "Last refresh failed: %s" % self.app.weather.error
        self.asof_label.set_tooltip_text(tooltip or None)

    # -- prayer times -------------------------------------------------------
    def _on_prayer(self, *_args):
        self._clear(self.prayer_row)
        self._prayer_labels = {}
        self._next_name = "__unset__"
        widgets = self.app.store.get("widgets", {})
        if not widgets.get("prayer", True):
            return
        method = self.app.store.get("prayer.method", 1)
        school = self.app.store.get("prayer.school", 1)
        self.prayer_context.set_text("%s · %s" % (method_short(method), school_label(school)))
        data = self.app.prayer.data
        self._update_asof_prayer()
        if not data or not data.get("timings"):
            message = "Loading prayer times…" if self.app.prayer.loading else "Prayer times unavailable"
            self.prayer_row.pack_start(
                make_label(message, "t-weather", xalign=0.5), True, True, 0
            )
            self.prayer_row.show_all()
            return
        next_info = self._safe_next()
        next_name = next_info["name"] if next_info else None
        time24 = bool(self.app.store.get("time24", False))
        for name in PRAYER_NAMES:
            value = data["timings"].get(name)
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            column.set_halign(Gtk.Align.CENTER)
            classes = "t-prayer-name" + (" next" if name == next_name else "")
            name_label = make_label(name, classes, xalign=0.5, halign=Gtk.Align.CENTER)
            time_classes = "t-prayer-time" + (" next" if name == next_name else "")
            time_label = make_label(format_hhmm(value, time24), time_classes, xalign=0.5, halign=Gtk.Align.CENTER)
            column.pack_start(name_label, False, False, 0)
            column.pack_start(time_label, False, False, 0)
            self.prayer_row.pack_start(column, True, True, 0)
            self._prayer_labels[name] = (name_label, time_label)
        self._next_name = next_name
        self.prayer_row.show_all()

    def _safe_next(self):
        try:
            return next_prayer(self.app.prayer.data, self.app.store.get("location.timezone"))
        except Exception:  # noqa: BLE001
            return None

    def _update_asof_prayer(self):
        text = ""
        data = self.app.prayer.data
        if data and data.get("timings"):
            tz = self.app.store.get("location.timezone")
            try:
                from datetime import datetime as _dt

                today = now_in(tz).strftime("%Y-%m-%d")
                if data.get("city_date") != today:
                    text = "Updating for today…"
                elif data.get("hijri"):
                    text = data["hijri"]
                if self.app.prayer.error:
                    text = (text + " · cached") if text else "Cached timetable"
            except Exception:  # noqa: BLE001
                pass
        elif self.app.prayer.error:
            text = "Unavailable"
        if text != self._asof_prayer:
            self._asof_prayer = text
            self.prayer_context.set_text(
                ("%s · %s" % (method_short(self.app.store.get("prayer.method", 1)),
                              school_label(self.app.store.get("prayer.school", 1))))
                + ((" · " + text) if text else "")
            )

    def _update_next_prayer(self):
        next_info = self._safe_next()
        next_name = next_info["name"] if next_info else None
        if next_name == self._next_name:
            return
        self._next_name = next_name
        for name, (name_label, time_label) in self._prayer_labels.items():
            is_next = name == next_name
            for label, base in ((name_label, "t-prayer-name"), (time_label, "t-prayer-time")):
                ctx = label.get_style_context()
                if is_next:
                    ctx.add_class("next")
                else:
                    ctx.remove_class("next")

    # -- once a second ------------------------------------------------------
    def tick(self, _now=None):
        app = self.app
        tz = app.store.get("location.timezone")
        now = now_in(tz)
        time24 = bool(app.store.get("time24", False))
        clock_text, suffix = clock_parts(now, time24)
        if self._last.get("time") != (clock_text, suffix):
            self._last["time"] = (clock_text, suffix)
            self.time_label.set_text(clock_text)
            self.ampm_label.set_text(suffix)
            self.ampm_label.set_visible(bool(suffix))
        date_text = format_long_date(now)
        if self._last.get("date") != date_text:
            self._last["date"] = date_text
            self.date_label.set_text(date_text)
            self._rebuild_forecast()  # "Today" moves at midnight
        city = str(app.store.get("location.name", "")).upper()
        city_text = "%s  /  %s" % (city, utc_offset_label(now))
        if self._last.get("city") != city_text:
            self._last["city"] = city_text
            self.city_label.set_text(city_text)
        # Weather section visibility can change when widgets are rebuilt; cheap check.
        self._update_next_prayer()
