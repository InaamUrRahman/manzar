"""Day progress card for the selected city."""
from __future__ import annotations

from datetime import timedelta

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..util import clamp, days_in_year, format_left_time, now_in  # noqa: E402
from .base import ManzarCard, make_label
from .common import Meter


class DayProgressCard(ManzarCard):
    def __init__(self, app):
        super().__init__(app, "dayprogress", title="Day progress", tag="", tag_class="tag-accent")
        self._last = {}
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.set_margin_top(12)
        self.percent_label = make_label("0%", "t-stat")
        self.left_label = make_label("", "t-day-left", xalign=1.0)
        self.left_label.set_valign(Gtk.Align.END)
        self.left_label.set_margin_bottom(4)
        row.pack_start(self.percent_label, False, False, 0)
        row.pack_end(self.left_label, False, False, 0)
        self.box.pack_start(row, False, False, 0)

        self.meter = Meter(app, 0.0, color_key="accent", color2_key="accent_strong", height=9)
        self.meter.set_margin_top(12)
        self.box.pack_start(self.meter, False, False, 0)

        self.footer = make_label("", "t-note")
        self.footer.set_margin_top(10)
        self.box.pack_start(self.footer, False, False, 0)
        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        self.box.pack_start(spacer, True, True, 0)
        self.tick()

    def tick(self, _now=None):
        tz = self.app.store.get("location.timezone")
        now = now_in(tz)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        total = (end - start).total_seconds()
        elapsed = clamp((now - start).total_seconds(), 0.0, total)
        fraction = elapsed / total
        percent = int(fraction * 100)
        left_seconds = max(0.0, total - elapsed)
        percent_text = "%d%%" % percent
        left_text = format_left_time(left_seconds)
        footer_text = "Day %d of %d" % (now.timetuple().tm_yday, days_in_year(now.year))
        city = str(self.app.store.get("location.name", "")).upper()
        if self._last.get("percent") != percent_text:
            self._last["percent"] = percent_text
            self.percent_label.set_text(percent_text)
        if self._last.get("left") != left_text:
            self._last["left"] = left_text
            self.left_label.set_text(left_text)
        if self._last.get("footer") != footer_text:
            self._last["footer"] = footer_text
            self.footer.set_text(footer_text)
        if self._last.get("city") != city:
            self._last["city"] = city
            if self.tag_label is not None:
                self.tag_label.set_text(city)
        self.meter.set_value(percent)
