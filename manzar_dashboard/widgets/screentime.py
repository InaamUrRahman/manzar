"""Local screen-time statistics card."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..util import format_duration_short
from .base import ManzarCard, make_label


def _stat(seconds):
    if seconds <= 0:
        return "0m"
    return format_duration_short(seconds)


class ScreenTimeCard(ManzarCard):
    def __init__(self, app):
        super().__init__(app, "screentime", title="Screen time", tag="Today", tag_class="tag-accent")
        self._last = {}

        numbers = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, homogeneous=True, spacing=12)
        numbers.set_margin_top(14)
        active_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.active_value = make_label("0m", "t-stat")
        active_col.pack_start(self.active_value, False, False, 0)
        active_col.pack_start(make_label("Active use", "t-stat-label"), False, False, 0)
        apps_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.apps_value = make_label("0m", "t-stat accent")
        apps_col.pack_start(self.apps_value, False, False, 0)
        apps_col.pack_start(make_label("Foreground apps", "t-stat-label"), False, False, 0)
        numbers.pack_start(active_col, True, True, 0)
        numbers.pack_start(apps_col, True, True, 0)
        self.box.pack_start(numbers, False, False, 0)

        self.breakdown = make_label("", "t-breakdown", ellipsize=3)
        self.breakdown.set_margin_top(14)
        self.breakdown.set_tooltip_text(
            "Foreground application windows are timed while Manzar runs. "
            "Idle time after 60 seconds is skipped and counters reset at midnight."
        )
        self.box.pack_start(self.breakdown, False, False, 0)

        self.breakdown_note = make_label("", "t-note", ellipsize=3)
        self.breakdown_note.set_margin_top(2)
        self.box.pack_start(self.breakdown_note, False, False, 0)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        self.box.pack_start(spacer, True, True, 0)

        note = make_label("Local tracking · Idle after 60 seconds", "t-note", wrap=True)
        note.set_margin_top(8)
        self.box.pack_start(note, False, False, 0)
        self.tick()

    def tick(self, _now=None):
        service = self.app.screentime
        active_text = _stat(service.active)
        apps_text = _stat(service.app_seconds)
        if self._last.get("active") != active_text:
            self._last["active"] = active_text
            self.active_value.set_text(active_text)
        if self._last.get("apps") != apps_text:
            self._last["apps"] = apps_text
            self.apps_value.set_text(apps_text)

        top = service.top_apps(3)
        if top:
            breakdown = " · ".join(
                "%s %s" % (str(entry.get("name") or entry.get("key")), _stat(entry.get("seconds", 0)))
                for entry in top
            )
            note = "%d app%s timed today" % (
                len(service.apps), "" if len(service.apps) == 1 else "s"
            )
        else:
            breakdown = "No foreground app time yet"
            note = "Switch between windows to see them here"
        if self._last.get("breakdown") != breakdown:
            self._last["breakdown"] = breakdown
            self.breakdown.set_text(breakdown)
        if self._last.get("note") != note:
            self._last["note"] = note
            self.breakdown_note.set_text(note)
