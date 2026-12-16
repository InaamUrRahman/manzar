"""Shared helpers: HTTP, colours, time zones and formatting."""
from __future__ import annotations

import calendar
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

APP_NAME = "Manzar"
APP_ID = "org.manzar.Dashboard"
USER_AGENT = "ManzarDashboard/1.0 (Linux; GTK)"


class ServiceError(Exception):
    """A friendly error raised by a network service."""


def http_json(url, timeout=14, payload=None):
    """GET (or POST) a JSON document and return it decoded."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - network errors vary widely
        raise ServiceError(str(exc)) from exc


def download_bytes(url, timeout=14, limit=4 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ServiceError("Response too large")
    return data


# --------------------------------------------------------------------------
# Colour helpers
# --------------------------------------------------------------------------

def is_hex_color(value):
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        return False
    try:
        int(value[1:], 16)
    except ValueError:
        return False
    return True


def hex_to_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in rgb[:3])


def clamp(value, low, high):
    return max(low, min(high, value))


def rgba_css(color, alpha=1.0):
    r, g, b = hex_to_rgb(color)
    return "rgba(%d, %d, %d, %.4f)" % (r, g, b, clamp(alpha, 0.0, 1.0))


def rgba_tuple(color, alpha=1.0):
    r, g, b = hex_to_rgb(color)
    return (r / 255.0, g / 255.0, b / 255.0, clamp(alpha, 0.0, 1.0))


def mix_colors(color_a, color_b, t):
    a, b = hex_to_rgb(color_a), hex_to_rgb(color_b)
    return rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def shift_color(color, amount):
    """Lighten (amount > 0) or darken (amount < 0) a hex colour."""
    target = "#FFFFFF" if amount > 0 else "#000000"
    return mix_colors(color, target, min(1.0, abs(amount)))


# --------------------------------------------------------------------------
# Time zones and dates
# --------------------------------------------------------------------------

def get_zone(tz_name):
    try:
        return ZoneInfo(tz_name) if tz_name else datetime.now().astimezone().tzinfo
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return datetime.now().astimezone().tzinfo


def now_in(tz_name):
    return datetime.now(get_zone(tz_name))


def utc_offset_label(dt):
    offset = dt.utcoffset() or timedelta(0)
    total = int(offset.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return "UTC%s%02d:%02d" % (sign, total // 3600, (total % 3600) // 60)


def days_in_year(year):
    return 366 if calendar.isleap(year) else 365


def seconds_until_next_midnight(dt):
    next_day = (dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1.0, (next_day - dt).total_seconds())


def parse_iso_epoch(value):
    """Parse ISO-8601 text or a number into Unix seconds; return None on failure."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 1e12:  # milliseconds
            number /= 1000.0
        return number
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def clean_timing(value):
    """'05:28 (PKT)' -> '05:28'."""
    if not isinstance(value, str):
        return None
    text = value.strip().split(" ")[0]
    parts = text.split(":")
    if len(parts) < 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return "%02d:%02d" % (hour, minute)


# --------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------

def format_temp(value, digits=0):
    if value is None:
        return "—"
    try:
        return ("%." + str(digits) + "f°C") % float(value)
    except (TypeError, ValueError):
        return "—"


def clock_parts(dt, time24):
    """Return (time text without suffix, suffix or '')."""
    if time24:
        return dt.strftime("%H:%M"), ""
    hour = dt.hour % 12 or 12
    return "%d:%02d" % (hour, dt.minute), ("AM" if dt.hour < 12 else "PM")


def format_clock_value(dt, time24, seconds=False):
    if time24:
        return dt.strftime("%H:%M:%S" if seconds else "%H:%M")
    text, suffix = clock_parts(dt, False)
    if seconds:
        text += ":%02d" % dt.second
    return "%s %s" % (text, suffix)


def format_hhmm(hhmm, time24):
    """Format a prayer time given as 'HH:MM'."""
    if not hhmm:
        return "—"
    try:
        hour, minute = (int(p) for p in hhmm.split(":")[:2])
    except ValueError:
        return hhmm
    if time24:
        return "%02d:%02d" % (hour, minute)
    suffix = "AM" if hour < 12 else "PM"
    return "%d:%02d %s" % (hour % 12 or 12, minute, suffix)


def format_datetime(dt, time24):
    text = dt.strftime("%d %b")
    tm = dt.strftime("%H:%M") if time24 else dt.strftime("%I:%M %p").lstrip("0")
    return "%s %s" % (text, tm)


def format_long_date(dt):
    return dt.strftime("%A, %d %B %Y")


def format_short_date(dt):
    return dt.strftime("%a %d %b").replace(" 0", " ")


def format_duration_short(seconds):
    """'3h 3m' / '50m' / '45s' for card statistics."""
    seconds = int(max(0, seconds))
    if seconds < 60:
        return "%ds" % seconds
    minutes = seconds // 60
    if minutes < 60:
        return "%dm" % minutes
    hours, minutes = divmod(minutes, 60)
    return ("%dh %dm" % (hours, minutes)) if minutes else ("%dh" % hours)


def format_compact_duration(seconds):
    """'30m' / '1h 5m' / '45s' for inline breakdowns."""
    return format_duration_short(seconds)


def format_clock_hm(seconds):
    seconds = int(max(0, math.ceil(seconds)))
    return "%02d:%02d" % (seconds // 60, seconds % 60)


def format_countdown(until_epoch, now_epoch):
    """Rozora-style reset countdown."""
    if until_epoch is None:
        return "Reset not reported"
    remaining = int(math.ceil(until_epoch - now_epoch))
    if remaining <= 0:
        return "Awaiting refresh"
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return "Resets in %dd %02d:%02d:%02d" % (days, hours, minutes, secs)
    return "Resets in %02d:%02d:%02d" % (hours, minutes, secs)


def format_remaining(seconds):
    """Compact countdown for the header: '1h 05m', '23m', '45s'."""
    seconds = int(max(0, seconds))
    if seconds < 60:
        return "%ds" % seconds
    minutes = seconds // 60
    if minutes < 60:
        return "%dm" % minutes
    hours, minutes = divmod(minutes, 60)
    return "%dh %02dm" % (hours, minutes)


def format_left_time(seconds):
    """'3h 46m left' for the day progress card."""
    seconds = int(max(0, seconds))
    if seconds <= 0:
        return "0m left"
    minutes = int(math.ceil(seconds / 60.0))
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return "%dh %dm left" % (hours, minutes)
    if hours:
        return "%dh left" % hours
    return "%dm left" % minutes


def quote_plus(value):
    return urllib.parse.quote_plus(str(value))
