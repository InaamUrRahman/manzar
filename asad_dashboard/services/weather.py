"""Open-Meteo weather and seven day forecast."""
from __future__ import annotations

import json
import threading
import time
import urllib.parse

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib, GObject  # noqa: E402

from ..config import cache_dir  # noqa: E402
from ..util import ServiceError, http_json  # noqa: E402

REFRESH_SECONDS = 15 * 60
RETRY_SECONDS = 3 * 60

WEATHER_TEXT = {
    0: "Clear",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Dense drizzle",
    56: "Freezing drizzle",
    57: "Freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Rain showers",
    81: "Rain showers",
    82: "Heavy showers",
    85: "Snow showers",
    86: "Snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm, hail",
    99: "Thunderstorm, hail",
}


def weather_text(code):
    try:
        return WEATHER_TEXT.get(int(code), "Unknown")
    except (TypeError, ValueError):
        return "Unknown"


def weather_category(code):
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "cloudy"
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (51, 53, 55, 56, 57):
        return "drizzle"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "thunder"
    return "cloudy"


def location_key(location):
    return "%.4f_%.4f" % (float(location["latitude"]), float(location["longitude"]))


def parse_weather(payload, fetched_at=None):
    """Turn an Open-Meteo response into the compact structure the UI uses."""
    if not isinstance(payload, dict):
        raise ServiceError("Unexpected weather response")
    current = payload.get("current") or {}
    daily = payload.get("daily") or {}
    if not current or not daily:
        raise ServiceError("Incomplete weather response")

    def number(value, digits=None):
        try:
            result = float(value)
        except (TypeError, ValueError):
            return None
        return round(result, digits) if digits is not None else result

    current_code = current.get("weather_code")
    if current_code is None:
        current_code = current.get("weathercode")
    data = {
        "current": {
            "temp": number(current.get("temperature_2m"), 1),
            "feels": number(current.get("apparent_temperature"), 1),
            "humidity": number(current.get("relative_humidity_2m")),
            "wind": number(current.get("wind_speed_10m"), 1),
            "code": int(current_code) if current_code is not None else 0,
            "is_day": int(current.get("is_day", 1) or 0),
            "time": current.get("time") or "",
        },
        "daily": [],
        "fetched_at": float(fetched_at if fetched_at is not None else time.time()),
    }
    times = daily.get("time") or []
    codes = daily.get("weather_code") or daily.get("weathercode") or []
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    for index, day in enumerate(times[:7]):
        data["daily"].append({
            "date": day,
            "code": int(codes[index]) if index < len(codes) and codes[index] is not None else 0,
            "tmax": number(highs[index] if index < len(highs) else None, 1),
            "tmin": number(lows[index] if index < len(lows) else None, 1),
        })
    if not data["daily"]:
        raise ServiceError("No forecast data in response")
    return data


class WeatherService(GObject.GObject):
    __gsignals__ = {
        "updated": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.data = None
        self.error = None
        self.loading = False
        self._key = location_key(store.get("location"))
        self._fetching = False
        self._periodic_id = None
        self._retry_id = None
        self._midnight_id = None
        self._load_cache()
        store.connect("changed", self._on_setting_changed)
        if not self.data or self.age() > REFRESH_SECONDS:
            self.refresh(force=True)
        self._schedule_periodic()

    # -- helpers ------------------------------------------------------------
    def age(self):
        if not self.data:
            return float("inf")
        return time.time() - float(self.data.get("fetched_at", 0))

    def cache_path(self):
        return cache_dir() / ("weather_%s.json" % self._key)

    def _load_cache(self):
        try:
            raw = json.loads(self.cache_path().read_text(encoding="utf-8"))
            if raw.get("key") == self._key and isinstance(raw.get("data"), dict):
                self.data = raw["data"]
        except (OSError, ValueError, AttributeError):
            self.data = None

    def _save_cache(self):
        try:
            path = self.cache_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"key": self._key, "data": self.data}), encoding="utf-8")
        except OSError:
            pass

    def _schedule_periodic(self):
        if self._periodic_id is not None:
            GLib.source_remove(self._periodic_id)
        self._periodic_id = GLib.timeout_add_seconds(REFRESH_SECONDS, self._periodic_fired)

    def _periodic_fired(self):
        self._periodic_id = None
        self.refresh(force=True)
        self._schedule_periodic()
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
        self.refresh(force=True)
        return False

    # -- settings -----------------------------------------------------------
    def _on_setting_changed(self, _store, key):
        if key != "location":
            return
        new_key = location_key(self.store.get("location"))
        if new_key == self._key:
            return
        self._key = new_key
        self._fetching = False
        self._cancel_retry()
        self.data = None
        self.error = None
        self._load_cache()
        self.emit("updated")
        self.refresh(force=True)

    # -- fetching -----------------------------------------------------------
    def refresh(self, force=False):
        if self._fetching:
            return
        if not force and self.data and self.age() < REFRESH_SECONDS:
            return
        location = self.store.get("location")
        key = location_key(location)
        self._key = key
        self._fetching = True
        self.loading = True
        params = {
            "latitude": "%.5f" % float(location["latitude"]),
            "longitude": "%.5f" % float(location["longitude"]),
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,is_day,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "timezone": location.get("timezone") or "auto",
            "forecast_days": 7,
            "temperature_unit": "celsius",
        }
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
        threading.Thread(target=self._worker, args=(key, url), daemon=True).start()

    def _worker(self, key, url):
        try:
            payload = http_json(url)
            data = parse_weather(payload)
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
            self.error = error or "Weather request failed"
            if error:
                self._schedule_retry()
        self.emit("updated")
        return False
