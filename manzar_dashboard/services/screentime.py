"""Local screen-time tracking, per-app usage and focus-session persistence.

Tracks active seconds while Manzar runs (idle after 60 seconds is skipped) and
attributes foreground time to the active application using its X11 WM_CLASS.
Counters reset at midnight in the selected city and are stored in
``today.json`` inside the data directory. Everything stays on this computer.
"""
from __future__ import annotations

import json
import re
import subprocess
import time

import gi
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib, GObject  # noqa: E402

from ..config import data_dir  # noqa: E402
from ..util import now_in  # noqa: E402
from . import apps as app_registry  # noqa: E402

IDLE_AFTER_SECONDS = 60
FOREGROUND_INTERVAL = 1.0

# Windows that belong to the desktop shell or Manzar itself never count as an app.
IGNORED_CLASSES = {
    "", "manzar", "nemo-desktop", "desktop", "cinnamon", "csd-background",
    "csd-xsettings", "csd-media-keys", "csd-power", "csd-automount",
    "csd-printer", "csd-housekeeping", "csd-wacom", "csd-keyboard",
    "csd-color", "csd-screensaver-proxy", "xmessage",
}

IDLE_METHODS = [
    ("org.cinnamon.ScreenSaver", "/org/cinnamon/ScreenSaver", "org.cinnamon.ScreenSaver", "GetActiveTime"),
    ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "GetActiveTime"),
    ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "GetActiveTime"),
    ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "GetSessionIdleTime"),
]


def is_tracked_class(class_name):
    """True when a foreground window class should count as app usage."""
    key = app_registry.normalize_class(class_name)
    if not key or key in IGNORED_CLASSES:
        return False
    if key.startswith("csd-"):
        return False
    return True


def parse_xprop_output(text):
    """Extract (wm_class, title) from xprop output."""
    cls = ""
    title = ""
    for line in text.splitlines():
        if line.startswith("WM_CLASS"):
            values = re.findall(r'"([^"]*)"', line)
            if values:
                cls = values[-1]
        elif line.startswith("_NET_WM_NAME"):
            values = re.findall(r'"([^"]*)"', line)
            if values:
                title = values[0]
        elif line.startswith("WM_NAME") and not title:
            values = re.findall(r'"([^"]*)"', line)
            if values:
                title = values[0]
    return cls, title


def clean_apps(raw):
    """Validate the persisted apps mapping and return a fresh clean dict."""
    apps = {}
    if not isinstance(raw, dict):
        return apps
    for key, value in raw.items():
        if not isinstance(value, dict):
            continue
        key = str(key).strip().lower()
        if not is_tracked_class(key):
            continue
        try:
            seconds = float(value.get("seconds", 0) or 0)
        except (TypeError, ValueError):
            seconds = 0.0
        if seconds <= 0:
            continue
        argv = value.get("exec_argv")
        entry = {
            "name": str(value.get("name") or app_registry.display_name_fallback(key)),
            "wm_class": str(value.get("wm_class") or key),
            "seconds": seconds,
            "icon": str(value.get("icon") or ""),
            "desktop_id": str(value.get("desktop_id") or ""),
            "desktop_path": str(value.get("desktop_path") or ""),
            "exec_argv": list(argv) if isinstance(argv, list) else [],
        }
        try:
            if value.get("last_seen") is not None:
                entry["last_seen"] = float(value["last_seen"])
        except (TypeError, ValueError):
            pass
        apps[key] = entry
    return apps


class ScreenTimeService(GObject.GObject):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.path = data_dir() / "today.json"
        self.active_seconds = 0.0
        self.apps = {}
        self.focus_sessions = 0
        self.date = ""
        self.idle_available = False
        self._idle_proxy = None
        self._idle_call = None
        self._idle_iface = ""
        self._last_tick = time.monotonic()
        self._last_foreground = 0.0
        self._foreground = ("", "")
        self._tick_count = 0
        self._timer_id = None
        self._ensure_day()
        self._setup_idle()
        self._timer_id = GLib.timeout_add(1000, self._tick)

    # -- persistence --------------------------------------------------------
    def _today(self):
        return now_in(self.store.get("location.timezone")).strftime("%Y-%m-%d")

    def _ensure_day(self):
        today = self._today()
        loaded = None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("date") == today:
                loaded = raw
        except (OSError, ValueError):
            loaded = None
        if loaded is not None:
            self.date = today
            try:
                self.active_seconds = float(loaded.get("active_seconds", 0) or 0)
            except (TypeError, ValueError):
                self.active_seconds = 0.0
            self.apps = clean_apps(loaded.get("apps"))
            try:
                self.focus_sessions = int(loaded.get("focus_sessions", 0) or 0)
            except (TypeError, ValueError):
                self.focus_sessions = 0
            return False
        self.date = today
        self.active_seconds = 0.0
        self.apps = {}
        self.focus_sessions = 0
        self.save()
        return True

    def _apps_for_save(self):
        payload = {}
        for key, entry in self.apps.items():
            row = dict(entry)
            row["seconds"] = round(float(row.get("seconds", 0.0)), 2)
            payload[key] = row
        return payload

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "date": self.date,
                "timezone": self.store.get("location.timezone"),
                "active_seconds": round(self.active_seconds, 2),
                "apps": self._apps_for_save(),
                "focus_sessions": self.focus_sessions,
            }
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def add_focus_session(self):
        self._ensure_day()
        self.focus_sessions += 1
        self.save()

    # -- idle detection -----------------------------------------------------
    def _setup_idle(self):
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        if connection is None:
            return
        for name, path, iface, method in IDLE_METHODS:
            try:
                proxy = Gio.DBusProxy.new_sync(
                    connection, Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES | Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                    None, name, path, iface, None,
                )
                reply = proxy.call_sync(method, None, Gio.DBusCallFlags.NONE, 400, None)
                value = reply.unpack()
                if value and isinstance(value[0], (int, float)):
                    self._idle_proxy = proxy
                    self._idle_call = method
                    self._idle_iface = iface
                    self.idle_available = True
                    return
            except Exception:  # noqa: BLE001
                continue

    def idle_seconds(self):
        if not self.idle_available or self._idle_proxy is None:
            return 0
        try:
            reply = self._idle_proxy.call_sync(self._idle_call, None, Gio.DBusCallFlags.NONE, 400, None)
            value = reply.unpack()
            if value and isinstance(value[0], (int, float)):
                return float(value[0])
        except Exception:  # noqa: BLE001
            pass
        return 0

    # -- foreground window --------------------------------------------------
    def _read_foreground(self):
        try:
            active = subprocess.run(
                ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                capture_output=True, text=True, timeout=0.6,
            ).stdout
            match = re.search(r"0x[0-9a-fA-F]+", active)
            if not match or match.group(0) in ("0x0", "0x00"):
                return ("", "")
            wid = match.group(0)
            info = subprocess.run(
                ["xprop", "-id", wid, "WM_CLASS", "_NET_WM_NAME", "WM_NAME"],
                capture_output=True, text=True, timeout=0.6,
            ).stdout
            return parse_xprop_output(info)
        except (OSError, subprocess.SubprocessError):
            return ("", "")

    def record_usage(self, wm_class, delta):
        """Attribute active seconds to a foreground window class."""
        if not is_tracked_class(wm_class) or delta <= 0:
            return None
        key = app_registry.normalize_class(wm_class)
        entry = self.apps.get(key)
        if entry is None:
            info = app_registry.resolve(wm_class)
            entry = {
                "name": info["name"],
                "wm_class": info["wm_class"],
                "seconds": 0.0,
                "icon": info["icon"],
                "desktop_id": info["desktop_id"],
                "desktop_path": info["desktop_path"],
                "exec_argv": info["exec_argv"],
            }
            self.apps[key] = entry
        entry["seconds"] = float(entry.get("seconds", 0.0)) + float(delta)
        entry["last_seen"] = time.time()
        return entry

    # -- tick ---------------------------------------------------------------
    def _tick(self):
        now_mono = time.monotonic()
        delta = max(0.0, min(3.0, now_mono - self._last_tick))
        self._last_tick = now_mono
        if self._ensure_day():
            # Day rolled over; nothing from yesterday should be counted.
            return True
        idle = self.idle_seconds()
        if idle < IDLE_AFTER_SECONDS:
            self.active_seconds += delta
            if now_mono - self._last_foreground >= FOREGROUND_INTERVAL or not self._foreground[0]:
                self._foreground = self._read_foreground()
                self._last_foreground = now_mono
            self.record_usage(self._foreground[0], delta)
        self._tick_count += 1
        if self._tick_count % 30 == 0:
            self.save()
        return True

    def shutdown(self):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        self.save()

    # -- read-only snapshots ------------------------------------------------
    @property
    def active(self):
        return int(self.active_seconds)

    @property
    def app_seconds(self):
        """Total foreground-app seconds recorded today."""
        total = 0.0
        for entry in self.apps.values():
            try:
                total += float(entry.get("seconds", 0.0) or 0.0)
            except (TypeError, ValueError):
                pass
        return int(total)

    def top_apps(self, limit=5):
        """Return the most used tracked applications today, longest first."""
        rows = []
        for key, entry in self.apps.items():
            try:
                seconds = float(entry.get("seconds", 0.0) or 0.0)
            except (TypeError, ValueError):
                seconds = 0.0
            if seconds <= 0:
                continue
            row = dict(entry)
            row["key"] = key
            row["seconds"] = seconds
            rows.append(row)
        rows.sort(key=lambda item: (-item["seconds"], str(item.get("name", ""))))
        return rows[: max(0, int(limit))]

    def top_app(self):
        rows = self.top_apps(1)
        return rows[0] if rows else None
