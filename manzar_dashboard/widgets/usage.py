"""AI usage cards (Codex, Claude, Grok Bot) driven by local reports."""
from __future__ import annotations

import subprocess
import time
from datetime import datetime

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..util import clamp, format_countdown, format_datetime, get_zone, now_in
from .base import ManzarCard, make_button, make_label
from .common import Meter

USAGE_CONFIG = {
    "codex": {
        "title": "Codex",
        "tag": "Plan usage",
        "tag_class": "tag-blue",
        "color_key": "blue",
        "button": "View usage ↗",
        "button_style": "btn-view",
        "url": "https://chatgpt.com/codex/settings/usage",
        "empty": "No local report yet",
        "hint": "Open Codex to sync plan limits",
        "empty_reported": "No report yet",
    },
    "claude": {
        "title": "Claude",
        "tag": "Plan usage",
        "tag_class": "tag-amber",
        "color_key": "amber",
        "button": "View usage ↗",
        "button_style": "btn-view",
        "url": "https://claude.ai/settings/usage",
        "empty": "No local report yet",
        "hint": "Open /usage in Claude Code or use the status-line helper",
        "empty_reported": "No report yet",
    },
    "grok": {
        "title": "Grok Bot",
        "tag": "Desktop",
        "tag_class": "tag-purple",
        "color_key": "purple",
        "button": "Refresh",
        "button_style": "btn-soft",
        "url": None,
        "empty": "Awaiting new report",
        "hint": "Open Grok Bot to refresh its data",
        "empty_reported": "No report yet",
    },
}

DISPLAY_LABELS = {
    "5h": "5-hour",
    "7d": "Weekly",
    "1d": "Daily",
    "30d": "Monthly",
    "Weekly": "Weekly",
    "weekly": "Weekly",
}


def display_window_label(label):
    return DISPLAY_LABELS.get(str(label), str(label))


def format_percent(value):
    value = float(value)
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return ("%.1f" % value).rstrip("0").rstrip(".")


class UsageCard(ManzarCard):
    def __init__(self, app, key):
        cfg = USAGE_CONFIG[key]
        super().__init__(app, key, title=cfg["title"], tag=cfg["tag"], tag_class=cfg["tag_class"])
        self.key = key
        self.cfg = cfg
        self._reset_rows = []
        self._reported_value = None

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.body.set_margin_top(12)
        self.box.pack_start(self.body, False, False, 0)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        self.box.pack_start(spacer, True, True, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_margin_top(8)
        self.reported_label = make_label(cfg["empty_reported"], "t-reported", ellipsize=3)
        footer.pack_start(self.reported_label, True, True, 0)
        if cfg["url"]:
            self.action_btn = make_button(cfg["button"], cfg["button_style"], self._open_usage)
        else:
            self.action_btn = make_button(cfg["button"], cfg["button_style"], self._refresh)
        self.action_btn.set_valign(Gtk.Align.CENTER)
        footer.pack_end(self.action_btn, False, False, 0)
        self.box.pack_start(footer, False, False, 0)

        self.bind(app.usage, "changed", self._on_usage_changed)
        self.rebuild()

    # -- actions ------------------------------------------------------------
    def _open_usage(self, *_args):
        url = self.cfg["url"]
        try:
            if Gtk.show_uri_on_window(self.app.window, url, 0):
                return
        except Exception:  # noqa: BLE001
            pass
        try:
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def _refresh(self, *_args):
        self.app.usage.refresh(force=True)

    def _on_usage_changed(self, *_args):
        self.rebuild()

    # -- helpers ------------------------------------------------------------
    def _active_report(self):
        report = self.app.usage.report(self.key)
        if not report:
            return None
        now = time.time()
        windows = []
        for window in report.get("windows") or []:
            percent = window.get("percent")
            if percent is None:
                continue
            reset = window.get("resets_at")
            expires = window.get("expires_at")
            if reset is not None and reset <= now:
                continue
            if expires is not None and expires <= now:
                continue
            windows.append(window)
        if not windows:
            return None
        active = dict(report)
        active["windows"] = windows
        return active

    def _reset_tooltip(self, resets_at):
        tz_name = self.app.store.get("location.timezone")
        try:
            dt = datetime.fromtimestamp(resets_at, get_zone(tz_name))
            return "Resets %s (%s)" % (dt.strftime("%a %d %b %Y, %H:%M:%S"), tz_name)
        except (OverflowError, OSError, ValueError):
            return "Reset time unavailable"

    def _clear_body(self):
        for child in self.body.get_children():
            child.destroy()
        self._reset_rows = []

    def rebuild(self):
        self._clear_body()
        cfg = self.cfg
        report = self._active_report()
        if report is None:
            title = make_label(cfg["empty"], "t-usage-empty", ellipsize=3)
            hint = make_label(cfg["hint"], "t-usage-hint", wrap=True)
            self.body.pack_start(title, False, False, 0)
            self.body.pack_start(hint, False, False, 0)
            if self._reported_value != cfg["empty_reported"]:
                self._reported_value = cfg["empty_reported"]
                self.reported_label.set_text(cfg["empty_reported"])
            self.reported_label.set_tooltip_text(None)
            self.body.show_all()
            return

        time24 = bool(self.app.store.get("time24", False))
        for window in report["windows"]:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            label = display_window_label(window.get("label"))
            left = make_label(label, "t-win-label")
            pct_text = format_percent(window.get("percent")) + "% used"
            pct = make_label(pct_text, "t-win-pct")
            resets_at = window.get("resets_at")
            reset_label = make_label("", "t-reset", xalign=1.0, ellipsize=3)
            top.pack_start(left, False, False, 0)
            top.pack_start(pct, False, False, 0)
            top.pack_end(reset_label, False, False, 0)
            meter = Meter(self.app, clamp(float(window.get("percent", 0)), 0.0, 100.0), color_key=cfg["color_key"])
            row.pack_start(top, False, False, 0)
            row.pack_start(meter, False, False, 0)
            self.body.pack_start(row, False, False, 0)
            if resets_at is not None:
                text = format_countdown(resets_at, time.time())
                tooltip = self._reset_tooltip(resets_at)
            else:
                text = "Reset not reported"
                tooltip = "Claude has not reported an active window with a reset time."
            reset_label.set_text(text)
            reset_label.set_tooltip_text(tooltip)
            self._reset_rows.append({"label": reset_label, "until": resets_at, "text": text, "tooltip": tooltip})

        reported_at = report.get("reported_at")
        if reported_at:
            tz = self.app.store.get("location.timezone")
            reported_text = "Reported " + format_datetime(datetime.fromtimestamp(float(reported_at), get_zone(tz)), time24)
            tooltip_parts = []
            if report.get("credit_balance"):
                tooltip_parts.append("Credit balance %s" % report["credit_balance"])
            if report.get("source"):
                tooltip_parts.append("Source: %s" % report["source"])
            tooltip = " · ".join(tooltip_parts) or None
        else:
            reported_text = cfg["empty_reported"]
            tooltip = None
        if self._reported_value != reported_text:
            self._reported_value = reported_text
            self.reported_label.set_text(reported_text)
        self.reported_label.set_tooltip_text(tooltip)
        self.body.show_all()

    # -- ticking countdowns -------------------------------------------------
    def tick(self, _now=None):
        if not self._reset_rows:
            return
        now = time.time()
        expired = False
        for row in self._reset_rows:
            until = row["until"]
            if until is not None and until <= now:
                expired = True
                continue
            text = format_countdown(until, now)
            if text != row["text"]:
                row["text"] = text
                row["label"].set_text(text)
        if expired:
            self.rebuild()
            self.app.usage.refresh()
