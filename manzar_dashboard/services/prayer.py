"""AlAdhan prayer times with local caching."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from datetime import datetime

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib, GObject  # noqa: E402

from ..config import cache_dir  # noqa: E402
from ..util import (  # noqa: E402
    ServiceError, clean_timing, get_zone, http_json, now_in,
    seconds_until_next_midnight,
)

RETRY_SECONDS = 5 * 60
PRAYER_NAMES = ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]

METHODS = [
    (1, "University of Islamic Sciences, Karachi", "Karachi"),
    (2, "Islamic Society of North America", "ISNA"),
    (3, "Muslim World League", "MWL"),
    (4, "Umm Al-Qura University, Makkah", "Makkah"),
    (5, "Egyptian General Authority of Survey", "Egypt"),
    (7, "Institute of Geophysics, University of Tehran", "Tehran"),
    (8, "Gulf Region", "Gulf"),
    (9, "Kuwait", "Kuwait"),
    (10, "Qatar", "Qatar"),
    (11, "Majlis Ugama Islam Singapura", "Singapore"),
    (12, "Union Organization Islamic de France", "France"),
    (13, "Diyanet İşleri Başkanlığı, Turkey", "Turkey"),
    (14, "Spiritual Administration of Muslims of Russia", "Russia"),
    (15, "Moonsighting Committee Worldwide", "Moonsighting"),
    (16, "Dubai", "Dubai"),
    (17, "JAKIM, Malaysia", "JAKIM"),
    (18, "Tunisia", "Tunisia"),
    (19, "Algeria", "Algeria"),
    (20, "KEMENAG, Indonesia", "Indonesia"),
    (21, "Morocco", "Morocco"),
    (22, "Comunidade Islamica de Lisboa", "Lisbon"),
    (23, "Jordan", "Jordan"),
]

SCHOOLS = [(0, "Standard (Shafi, Maliki, Hanbali)"), (1, "Hanafi")]


def method_short(method):
    for value, _label, short in METHODS:
        if value == int(method):
            return short
    return "Method %s" % method


def school_label(school):
    return "Hanafi" if int(school) == 1 else "Standard"


def location_key(location):
    return "%.4f_%.4f" % (float(location["latitude"]), float(location["longitude"]))


def _strip_zone_suffix(value):
    if isinstance(value, str):
        return re.sub(r"\s*\([^)]*\)\s*$", "", value).strip()
    return value


def parse_prayer(payload, city_date, fetched_at=None, method=1, school=1, timezone_name=None):
    """Parse an AlAdhan /timings response into the compact UI structure."""
    if not isinstance(payload, dict) or payload.get("code") not in (200, "200", None):
        raise ServiceError("Unexpected prayer response")
    data = payload.get("data") or {}
    timings = data.get("timings") or {}
    parsed = {}
    for name in ["Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha"]:
        value = clean_timing(_strip_zone_suffix(timings.get(name)))
        if value:
            parsed[name] = value
    if not all(name in parsed for name in PRAYER_NAMES):
        raise ServiceError("Incomplete prayer timetable")
    hijri = ""
    date_info = data.get("date") or {}
    hijri_info = date_info.get("hijri") or {}
    if hijri_info:
        day = hijri_info.get("day")
        month = (hijri_info.get("month") or {}).get("en")
        year = hijri_info.get("year")
        if day and month and year:
            hijri = "%s %s %s" % (day, month, year)
    meta = data.get("meta") or {}
    return {
        "timings": parsed,
        "city_date": city_date,
        "hijri": hijri,
        "timezone": meta.get("timezone") or timezone_name or "",
        "method": int(method),
        "school": int(school),
        "fetched_at": float(fetched_at if fetched_at is not None else time.time()),
    }


def next_prayer(data, tz_name, now=None):
    """Return the next prayer after ``now`` in the city's timezone, or None."""
    if not data or not isinstance(data.get("timings"), dict):
        return None
    if now is None:
        now = now_in(tz_name)
    today = now.date()
    timings = data["timings"]
    for name in PRAYER_NAMES:
        value = timings.get(name)
        if not value:
            continue
        try:
            hour, minute = (int(p) for p in value.split(":")[:2])
        except ValueError:
            continue
        try:
            at = datetime(today.year, today.month, today.day, hour, minute, tzinfo=now.tzinfo)
        except ValueError:
            continue
        if at > now:
            return {"name": name, "at": at, "remaining": (at - now).total_seconds()}
    return None


class PrayerService(GObject.GObject):
    __gsignals__ = {
        "updated": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.data = None
        self.error = None
        self.loading = False
        self._key = self._current_key()
        self._fetching = False
        self._retry_id = None
        self._midnight_id = None
        self._load_cache()
        store.connect("changed", self._on_setting_changed)
        self._schedule_midnight()
        if not self._is_current():
            self.refresh(force=True)

    # -- keys and caching ---------------------------------------------------
    def _current_key(self):
        location = self.store.get("location")
        method = self.store.get("prayer.method", 1)
        school = self.store.get("prayer.school", 1)
        return "%s_%s_%s" % (location_key(location), method, school)

    def _city_today(self):
        return now_in(self.store.get("location.timezone"))

    def _is_current(self):
        if not self.data:
            return False
        today = self._city_today().strftime("%Y-%m-%d")
        return self.data.get("city_date") == today

    def cache_path(self):
        return cache_dir() / ("prayer_%s.json" % self._key)

    def _load_cache(self):
        try:
            raw = json.loads(self.cache_path().read_text(encoding="utf-8"))
            if raw.get("key") == self._key and isinstance(raw.get("data"), dict):
                self.data = raw["data"]
            else:
                self.data = None
        except (OSError, ValueError, AttributeError):
            self.data = None

    def _save_cache(self):
        try:
            path = self.cache_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"key": self._key, "data": self.data}), encoding="utf-8")
        except OSError:
            pass

    # -- timers -------------------------------------------------------------
    def _schedule_midnight(self):
        if self._midnight_id is not None:
            GLib.source_remove(self._midnight_id)
        seconds = seconds_until_next_midnight(self._city_today())
        self._midnight_id = GLib.timeout_add_seconds(int(seconds) + 3, self._midnight_fired)

    def _midnight_fired(self):
        self._midnight_id = None
        self._schedule_midnight()
        self.refresh(force=True)
        return False

    def _cancel_retry(self):
        if self._retry_id is not None:
            GLib.source_remove(self._retry_id)
            self._retry_id = None

    def _schedule_retry(self):
        self._cancel_retry()
        self._retry_id = GLib.timeout_add_seconds(RETRY_SECONDS, self._retry_fired)

    def _retry_fired(self):
        self._retry_id = None
        if not self._is_current():
            self.refresh(force=True)
        return False

    # -- settings -----------------------------------------------------------
    def _on_setting_changed(self, _store, key):
        if key not in ("location", "prayer"):
            return
        new_key = self._current_key()
        if key == "prayer" and new_key == self._key:
            return  # e.g. time24 changed
        self._key = new_key
        self._fetching = False
        self._cancel_retry()
        self.data = None
        self.error = None
        self._load_cache()
        if key == "location":
            self._schedule_midnight()
        self.emit("updated")
        if not self._is_current():
            self.refresh(force=True)

    # -- fetching -----------------------------------------------------------
    def refresh(self, force=False):
        if self._fetching:
            return
        self._fetching = True
        self.loading = True
        location = self.store.get("location")
        key = self._current_key()
        self._key = key
        method = int(self.store.get("prayer.method", 1))
        school = int(self.store.get("prayer.school", 1))
        tz_name = location.get("timezone") or ""
        today = self._city_today()
        city_date = today.strftime("%Y-%m-%d")
        date_param = today.strftime("%d-%m-%Y")
        params = {
            "latitude": "%.5f" % float(location["latitude"]),
            "longitude": "%.5f" % float(location["longitude"]),
            "method": method,
            "school": school,
        }
        url = "https://api.aladhan.com/v1/timings/%s?%s" % (date_param, urllib.parse.urlencode(params))
        threading.Thread(
            target=self._worker, args=(key, url, city_date, method, school, tz_name), daemon=True
        ).start()

    def _worker(self, key, url, city_date, method, school, tz_name):
        try:
            payload = http_json(url)
            data = parse_prayer(payload, city_date, method=method, school=school, timezone_name=tz_name)
            GLib.idle_add(self._finished, key, data, None)
        except Exception as exc:  # noqa: BLE001
            GLib.idle_add(self._finished, key, None, str(exc))

    def _finished(self, key, data, error):
        if key != self._key:
            return False
        self._fetching = False
        self.loading = False
        if data is not None:
            self.data = data
            self.error = None
            self._cancel_retry()
            self._save_cache()
        else:
            self.error = error or "Prayer request failed"
            self._schedule_retry()
        self.emit("updated")
        return False
