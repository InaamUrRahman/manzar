"""Focus timer card (25 minute focus, 5 minute breaks)."""
from __future__ import annotations

import subprocess
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..util import format_clock_hm
from .base import ManzarCard, make_button, make_label

FOCUS_SECONDS = 25 * 60
BREAK_SECONDS = 5 * 60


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
        self.mode = "focus"
        self.duration = float(FOCUS_SECONDS)
        self.remaining = float(FOCUS_SECONDS)
        self.running = False
        self.end_mono = None
        self._last_time_text = None
        self._last_caption = None

        header = make_label("FOCUS TIMER", "t-section")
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
        self.break_btn = make_button("5 min break", "btn-soft", self._toggle_mode,
                                     tooltip="Switch between a 25 minute focus and a five minute break")
        buttons.pack_start(self.start_btn, False, False, 0)
        buttons.pack_start(self.reset_btn, False, False, 0)
        buttons.pack_start(self.break_btn, False, False, 0)
        body.pack_start(left, True, True, 0)
        body.pack_end(buttons, False, False, 0)
        self.box.pack_start(body, True, True, 0)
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
        if self.mode == "focus":
            self.mode = "break"
            self.duration = float(BREAK_SECONDS)
            self.break_btn.set_label("25 min focus")
        else:
            self.mode = "focus"
            self.duration = float(FOCUS_SECONDS)
            self.break_btn.set_label("5 min break")
        self.remaining = self.duration
        self.start_btn.set_label("Start")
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
            _notify("Focus session complete", "Take a five-minute break.")
        else:
            _notify("Break finished", "Ready for another focus session?")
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
