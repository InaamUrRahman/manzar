"""Focus timer card with adjustable focus and break lengths."""
from __future__ import annotations

import subprocess
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..config import FOCUS_LIMITS, FOCUS_STEPS, focus_minutes, set_focus_minutes
from ..util import format_clock_hm
from .base import ManzarCard, make_button, make_label


def _notify(title, body):
    try:
        gi.require_version("Notify", "0.7")
        from gi.repository import Notify

        if not Notify.is_initted():
            Notify.init("Manzar")
        note = Notify.Notification.new(title, body, "manzar")
        note.show()
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        subprocess.Popen(["notify-send", title, body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


class FocusCard(ManzarCard):
    def __init__(self, app):
        super().__init__(app, "focus")
        self.focus_minutes = focus_minutes(app.store, "focus_minutes")
        self.break_minutes = focus_minutes(app.store, "break_minutes")
        self.mode = "focus"
        self.duration = float(self.focus_minutes * 60)
        self.remaining = self.duration
        self.running = False
        self.end_mono = None
        self._last_time_text = None
        self._last_caption = None

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.pack_start(make_label("FOCUS TIMER", "t-section"), True, True, 0)
        self.minus_btn = make_button("−", "btn-step", click=lambda: self._nudge(-1))
        self.duration_label = make_label("", "t-focus-duration", xalign=1.0)
        self.plus_btn = make_button("+", "btn-step", click=lambda: self._nudge(1))
        header.pack_end(self.plus_btn, False, False, 0)
        header.pack_end(self.duration_label, False, False, 0)
        header.pack_end(self.minus_btn, False, False, 0)
        self.box.pack_start(header, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        body.set_margin_top(4)
        body.set_vexpand(True)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        left.set_valign(Gtk.Align.CENTER)
        left.set_hexpand(True)
        self.time_label = make_label("25:00", "t-focus-time")
        self.caption = make_label("No focus sessions today", "t-focus-caption", ellipsize=3)
        left.pack_start(self.time_label, False, False, 0)
        left.pack_start(self.caption, False, False, 0)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_valign(Gtk.Align.CENTER)
        self.start_btn = make_button("Start", "btn-focus", self._toggle, tooltip="Start or pause the timer")
        self.reset_btn = make_button("Reset", "btn-dark", self._reset, tooltip="Reset the current timer")
        self.break_btn = make_button("", "btn-soft", self._toggle_mode)
        buttons.pack_start(self.start_btn, False, False, 0)
        buttons.pack_start(self.reset_btn, False, False, 0)
        buttons.pack_start(self.break_btn, False, False, 0)
        body.pack_start(left, True, True, 0)
        body.pack_end(buttons, False, False, 0)
        self.box.pack_start(body, True, True, 0)
        self.bind(app.store, "changed", self._on_store_changed)
        self._update_duration_controls()
        self._render()

    # -- duration controls --------------------------------------------------
    def _active_key(self):
        return "focus_minutes" if self.mode == "focus" else "break_minutes"

    def _active_minutes(self):
        return self.focus_minutes if self.mode == "focus" else self.break_minutes

    def _nudge(self, direction):
        key = self._active_key()
        low, high = FOCUS_LIMITS[key]
        step = FOCUS_STEPS[key]
        current = self._active_minutes()
        new = max(low, min(high, current + direction * step))
        if new == current:
            self._update_duration_controls()
            return
        set_focus_minutes(self.app.store, key, new)

    def _update_duration_controls(self):
        key = self._active_key()
        low, high = FOCUS_LIMITS[key]
        step = FOCUS_STEPS[key]
        minutes = self._active_minutes()
        name = "focus" if self.mode == "focus" else "break"
        self.duration_label.set_text("%d min" % minutes)
        self.minus_btn.set_sensitive(minutes > low)
        self.plus_btn.set_sensitive(minutes < high)
        self.minus_btn.set_tooltip_text("Decrease %s length by %d min" % (name, step))
        self.plus_btn.set_tooltip_text("Increase %s length by %d min" % (name, step))
        if self.mode == "focus":
            self.break_btn.set_label("%d min break" % self.break_minutes)
            self.break_btn.set_tooltip_text("Switch to a %d minute break" % self.break_minutes)
        else:
            self.break_btn.set_label("%d min focus" % self.focus_minutes)
            self.break_btn.set_tooltip_text("Switch to a %d minute focus session" % self.focus_minutes)

    def _on_store_changed(self, _store, key):
        if key != "focus":
            return
        new_focus = focus_minutes(self.app.store, "focus_minutes")
        new_break = focus_minutes(self.app.store, "break_minutes")
        if new_focus == self.focus_minutes and new_break == self.break_minutes:
            self._update_duration_controls()
            return
        self._apply_durations(new_focus, new_break)

    def _apply_durations(self, new_focus, new_break):
        old_duration = self.duration
        now = time.monotonic()
        if self.running and self.end_mono is not None:
            current_remaining = max(0.0, self.end_mono - now)
        else:
            current_remaining = max(0.0, self.remaining)
        self.focus_minutes = new_focus
        self.break_minutes = new_break
        new_duration = float((new_focus if self.mode == "focus" else new_break) * 60)
        if abs(new_duration - old_duration) > 1e-6:
            elapsed = max(0.0, old_duration - current_remaining)
            new_remaining = max(0.0, new_duration - elapsed)
            self.duration = new_duration
            if self.running:
                self.remaining = new_remaining
                self.end_mono = now + new_remaining
            elif new_remaining > 0.0:
                self.remaining = new_remaining
            else:
                self.remaining = new_duration
        self._update_duration_controls()
        self._render()

    # -- controls -----------------------------------------------------------
    def _toggle(self, *_args):
        if self.running:
            self._pause()
        else:
            self._start()

    def _start(self):
        if self.remaining <= 0:
            self.remaining = self.duration
        self.end_mono = time.monotonic() + self.remaining
        self.running = True
        self.start_btn.set_label("Pause")
        self._render()

    def _pause(self):
        if self.running and self.end_mono is not None:
            self.remaining = max(0.0, self.end_mono - time.monotonic())
        self.running = False
        self.end_mono = None
        self.start_btn.set_label("Start")
        self._render()

    def _reset(self):
        self.running = False
        self.end_mono = None
        self.remaining = self.duration
        self.start_btn.set_label("Start")
        self._render()

    def _toggle_mode(self):
        self.running = False
        self.end_mono = None
        self.mode = "break" if self.mode == "focus" else "focus"
        self.duration = float((self.break_minutes if self.mode == "break" else self.focus_minutes) * 60)
        self.remaining = self.duration
        self.start_btn.set_label("Start")
        self._update_duration_controls()
        self._render()

    # -- rendering and ticking ---------------------------------------------
    def _render(self):
        text = format_clock_hm(self.remaining)
        if text != self._last_time_text:
            self._last_time_text = text
            self.time_label.set_text(text)
        count = self.app.screentime.focus_sessions
        if count == 0:
            caption = "No focus sessions today"
        elif count == 1:
            caption = "1 focus session today"
        else:
            caption = "%d focus sessions today" % count
        if self.running:
            caption = ("Break · " if self.mode == "break" else "Focusing · ") + caption
        if caption != self._last_caption:
            self._last_caption = caption
            self.caption.set_text(caption)

    def _finish(self):
        finished_mode = self.mode
        self.running = False
        self.end_mono = None
        self.remaining = self.duration
        self.start_btn.set_label("Start")
        if finished_mode == "focus":
            self.app.screentime.add_focus_session()
            _notify("Focus session complete", "Take a %d-minute break." % self.break_minutes)
        else:
            _notify("Break finished", "Ready for another %d-minute focus session?" % self.focus_minutes)
        self._render()

    def tick(self, _now=None):
        if self.running and self.end_mono is not None:
            remaining = max(0.0, self.end_mono - time.monotonic())
            if remaining <= 0.0:
                self._finish()
                return
            self.remaining = remaining
            self._render()
        else:
            # Keeps the session count fresh after a day rollover.
            self._render()
