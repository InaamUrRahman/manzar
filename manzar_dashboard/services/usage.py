"""Local AI usage readers (Codex, Claude, Grok Bot) and a manual drop file."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib, GObject  # noqa: E402

from ..config import data_dir  # noqa: E402
from ..util import parse_iso_epoch  # noqa: E402

REFRESH_SECONDS = 30
GROK_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
CODEX_TAIL_BYTES = 512 * 1024


def _home(home=None):
    return Path(home) if home else Path.home()


def _number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if result != result or result in (float("inf"), float("-inf")):
        return None
    return result


def _window_label_from_minutes(minutes):
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        return "Window"
    if minutes <= 0:
        return "Window"
    if minutes % 1440 == 0:
        return "%dd" % (minutes // 1440)
    if minutes % 60 == 0:
        return "%dh" % (minutes // 60)
    return "%dm" % minutes


def _normalise_epoch(value, default=None):
    number = _number(value)
    if number is None:
        parsed = parse_iso_epoch(value)
        return parsed if parsed is not None else default
    if number > 1e12:
        number /= 1000.0
    return number


# ---------------------------------------------------------------------------
# Codex: recent ~/.codex/sessions/**/*.jsonl token_count reports
# ---------------------------------------------------------------------------

def read_codex(home=None):
    root = _home(home) / ".codex" / "sessions"
    if not root.is_dir():
        return None
    try:
        candidates = []
        for path in root.rglob("*.jsonl"):
            try:
                candidates.append((path.stat().st_mtime, path))
            except OSError:
                continue
        candidates.sort(key=lambda item: item[0], reverse=True)
    except OSError:
        return None
    for mtime, path in candidates[:6]:
        try:
            size = path.stat().st_size
            with open(path, "rb") as handle:
                handle.seek(max(0, size - CODEX_TAIL_BYTES))
                text = handle.read().decode("utf-8", "replace")
        except OSError:
            continue
        for line in reversed(text.splitlines()):
            if '"type":"token_count"' not in line or '"rate_limits":{' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            payload = row.get("payload") if isinstance(row, dict) else None
            limits = payload.get("rate_limits") if isinstance(payload, dict) else None
            if not isinstance(limits, dict):
                continue
            limit_id = limits.get("limit_id")
            if limit_id and limit_id != "codex":
                continue
            windows = []
            for key in ("primary", "secondary"):
                item = limits.get(key)
                if not isinstance(item, dict):
                    continue
                resets = _normalise_epoch(item.get("resets_at"))
                percent = _number(item.get("used_percent"))
                if resets is None or resets <= 0 or percent is None:
                    continue
                resets_at = resets if resets < 1e11 else resets / 1000.0
                windows.append({
                    "label": _window_label_from_minutes(item.get("window_minutes")),
                    "percent": percent,
                    "resets_at": resets_at,
                })
            if not windows:
                continue
            reported = parse_iso_epoch(row.get("timestamp"))
            credits = limits.get("credits")
            credit_balance = None
            if isinstance(credits, dict) and credits.get("balance") is not None:
                credit_balance = str(credits.get("balance"))
            report = {
                "service": "Codex",
                "windows": windows,
                "reported_at": reported if reported is not None else mtime,
                "source": "codex-session",
            }
            if credit_balance:
                report["credit_balance"] = credit_balance
            return report
    return None


# ---------------------------------------------------------------------------
# Claude: ~/.claude.json snapshot, optional status-line report, desktop history
# ---------------------------------------------------------------------------

def _claude_snapshot(home):
    path = _home(home) / ".claude.json"
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    snapshot = raw.get("cachedUsageUtilization") if isinstance(raw, dict) else None
    if not isinstance(snapshot, dict):
        return None
    utilization = snapshot.get("utilization")
    if not isinstance(utilization, dict):
        return None
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = time.time()
    reported = _normalise_epoch(snapshot.get("fetchedAtMs"), mtime)
    windows = []
    for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
        item = utilization.get(key)
        if not isinstance(item, dict):
            continue
        percent = _number(item.get("utilization_precise"))
        if percent is None:
            percent = _number(item.get("utilization"))
        reset = parse_iso_epoch(item.get("resets_at"))
        if percent is None or reset is None:
            continue
        windows.append({"label": label, "percent": percent, "resets_at": reset})
    if not windows:
        return None
    return {"service": "Claude", "windows": windows, "reported_at": reported, "source": "claude-snapshot"}


def _claude_statusline(home, data_directory=None):
    folder = Path(data_directory) if data_directory else data_dir()
    path = folder / "claude.json"
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        mtime = path.stat().st_mtime
    except (OSError, ValueError):
        return None
    if not isinstance(raw, list):
        return None
    windows = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        label = str(row.get("label") or "")
        percent = _number(row.get("used"))
        reset = _normalise_epoch(row.get("reset"))
        if not label or percent is None or reset is None:
            continue
        if label in ("5h", "5-hour", "five_hour"):
            label = "5h"
        elif label in ("7d", "Weekly", "weekly", "seven_day"):
            label = "7d"
        windows.append({"label": label, "percent": percent, "resets_at": reset})
    if not windows:
        return None
    return {"service": "Claude", "windows": windows, "reported_at": mtime, "source": "claude-statusline"}


def _claude_desktop(home, now=None):
    """Read Claude Desktop's plan-usage-history.json (weekly sample, 24h fresh)."""
    now = time.time() if now is None else now
    base = _home(home)
    patterns = [
        base / ".config" / "Claude" / "claude_*" / "plan-usage-history.json",
        base / ".local" / "share" / "Claude" / "claude_*" / "plan-usage-history.json",
        base / ".config" / "Claude" / "plan-usage-history.json",
    ]
    latest = None
    for pattern in patterns:
        parent = pattern.parent
        if str(parent).endswith("claude_*"):
            try:
                dirs = [p for p in parent.parent.iterdir() if p.is_dir() and p.name.startswith("claude_")]
            except OSError:
                dirs = []
            files = [d / "plan-usage-history.json" for d in dirs]
        else:
            files = [pattern]
        for path in files:
            if not path.is_file():
                continue
            try:
                if path.stat().st_size > 2 * 1024 * 1024:
                    continue
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(raw, dict) or raw.get("version") != 2:
                continue
            samples = raw.get("samples")
            if not isinstance(samples, list):
                continue
            for sample in samples:
                if not isinstance(sample, dict):
                    continue
                stamp = _number(sample.get("t"))
                util = sample.get("u")
                percent = _number(util.get("sd")) if isinstance(util, dict) else None
                if stamp is None or stamp <= 0 or percent is None or percent < 0:
                    continue
                at = stamp / 1000.0 if stamp > 1e11 else stamp
                if latest is None or latest["at"] < at:
                    latest = {"at": at, "percent": percent}
    if latest is None:
        return None
    if latest["at"] + 86400 <= now or latest["at"] > now + 300:
        return None  # older than 24 hours
    return {
        "service": "Claude",
        "percent": latest["percent"],
        "reported_at": latest["at"],
        "expires_at": latest["at"] + 86400,
        "source": "claude-desktop",
    }


def read_claude(home=None, now=None, data_directory=None):
    now = time.time() if now is None else now
    home = _home(home)
    native = {}
    reports = [r for r in (_claude_snapshot(home), _claude_statusline(home, data_directory)) if r]
    if reports:
        newest = max(reports, key=lambda r: r["reported_at"])
        for report in reports:
            for window in report["windows"]:
                current = native.get(window["label"])
                if current is None or report["reported_at"] > current[1]:
                    native[window["label"]] = (window, report["reported_at"])
        base_reported = newest["reported_at"]
    else:
        base_reported = 0.0
    windows = []
    desktop = _claude_desktop(home, now=now)
    if desktop is not None:
        native_weekly = native.get("7d")
        use_desktop = native_weekly is None
        if native_weekly is not None:
            weekly_window, weekly_reported = native_weekly
            weekly_reset = weekly_window.get("resets_at") or 0
            use_desktop = (
                desktop["reported_at"] > weekly_reported
                and (weekly_reset > now or desktop["reported_at"] >= weekly_reset)
            )
        if use_desktop:
            weekly_reset = None
            if native_weekly is not None and (native_weekly[0].get("resets_at") or 0) > now:
                weekly_reset = native_weekly[0]["resets_at"]
            windows.append({
                "label": "7d",
                "percent": desktop["percent"],
                "resets_at": weekly_reset,
                "expires_at": desktop["expires_at"],
            })
            base_reported = max(base_reported, desktop["reported_at"])
    for label in ("5h", "7d"):
        if any(w["label"] == label for w in windows):
            continue
        if label in native:
            window, _reported = native[label]
            if window.get("resets_at") and window["resets_at"] <= now:
                continue  # expired
            windows.append(dict(window))
    if not windows:
        return None
    order = {"5h": 0, "7d": 1}
    windows.sort(key=lambda w: order.get(w["label"], 9))
    sources = []
    if any(label in native for label in ("5h", "7d")):
        sources.append("claude-code")
    if desktop is not None and any(w.get("expires_at") for w in windows):
        sources.append("claude-desktop")
    return {
        "service": "Claude",
        "windows": windows,
        "reported_at": base_reported or now,
        "source": "+".join(sources) or "claude",
    }


# ---------------------------------------------------------------------------
# Grok Bot: sand-client-persistence *.blob weekly usage cache
# ---------------------------------------------------------------------------

def decode_grok_filename(stem):
    """Decode the base32-ish cache key used as the .blob filename."""
    key = bytearray()
    buffer = 0
    bits = 0
    for char in stem.lower():
        value = GROK_ALPHABET.find(char)
        if value < 0:
            return ""
        buffer = (buffer << 5) | value
        bits += 5
        if bits >= 8:
            bits -= 8
            key.append((buffer >> bits) & 0xFF)
    return bytes(key).decode("latin-1")


def is_grok_usage_file(path):
    name = Path(path).name
    stem = name.rsplit(".", 1)[0] if "." in name else name
    decoded = decode_grok_filename(stem)
    return decoded.startswith("sand.client.slice.account.") and decoded.endswith(".weekly-usage.cache")


def read_grok(home=None, now=None):
    now = time.time() if now is None else now
    base = _home(home)
    roots = [
        base / ".config" / "Grok Bot" / "sand-client-persistence",
        base / ".config" / "grok-bot" / "sand-client-persistence",
        base / ".config" / "grok" / "sand-client-persistence",
    ]
    latest = None
    for root in roots:
        if not root.is_dir():
            continue
        try:
            files = list(root.rglob("*.blob"))
        except OSError:
            continue
        for path in files:
            if not is_grok_usage_file(path):
                continue
            try:
                if path.stat().st_size > 2 * 1024 * 1024:
                    continue
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(raw, dict) or raw.get("schemaVersion") != 3:
                continue
            value = raw.get("value")
            if not isinstance(value, dict) or value.get("kind") != "present":
                continue
            reading = value.get("reading")
            if not isinstance(reading, dict):
                continue
            usage = reading.get("usage")
            if not isinstance(usage, dict):
                continue
            percent = _number(usage.get("percentUsed"))
            read_at = _normalise_epoch(reading.get("readAtMs"))
            reset = _normalise_epoch(usage.get("nextResetMs"))
            expires = _normalise_epoch(value.get("expiresAtMs"))
            if percent is None or percent < 0 or read_at is None or read_at <= 0 or reset is None:
                continue
            if latest is None or latest["read_at"] < read_at:
                latest = {
                    "percent": percent,
                    "read_at": read_at,
                    "reset": reset,
                    "expires": expires if expires is not None else read_at + 7 * 86400,
                }
    if latest is None:
        return None
    fresh = now < latest["expires"] and now < latest["reset"]
    if not fresh:
        return None
    return {
        "service": "Grok",
        "windows": [{"label": "Weekly", "percent": latest["percent"], "resets_at": latest["reset"]}],
        "reported_at": latest["read_at"],
        "source": "grok-cache",
    }


# ---------------------------------------------------------------------------
# Manual drop file (~/.local/share/manzar-dashboard/usage.json)
# ---------------------------------------------------------------------------

def _normalise_manual_windows(entry, now):
    windows = []
    items = entry.get("windows")
    if not isinstance(items, list):
        return windows
    for item in items:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "Weekly")
        percent = _number(item.get("percent", item.get("used")))
        if percent is None:
            continue
        reset = _normalise_epoch(item.get("resets_at", item.get("reset")))
        expires = _normalise_epoch(item.get("expires_at"))
        window = {"label": label, "percent": percent, "resets_at": reset}
        if expires is not None:
            window["expires_at"] = expires
        if reset is not None and reset <= now:
            continue
        if expires is not None and expires <= now:
            continue
        windows.append(window)
    return windows


def read_manual_usage(data_directory=None):
    folder = Path(data_directory) if data_directory else data_dir()
    path = folder / "usage.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    now = time.time()
    reports = {}
    for key, service_name in (("codex", "Codex"), ("claude", "Claude"), ("grok", "Grok")):
        entry = raw.get(key)
        if not isinstance(entry, dict):
            continue
        windows = _normalise_manual_windows(entry, now)
        if not windows:
            continue
        reported = _normalise_epoch(entry.get("reported_at", entry.get("reported")), now)
        reports[key] = {
            "service": service_name,
            "windows": windows,
            "reported_at": reported,
            "source": "manual",
        }
    return reports


def collect_usage(home=None, data_directory=None, now=None):
    reports = {
        "codex": read_codex(home),
        "claude": read_claude(home, now=now, data_directory=data_directory),
        "grok": read_grok(home, now=now),
    }
    manual = read_manual_usage(data_directory)
    for key, report in manual.items():
        existing = reports.get(key)
        if existing is None or float(report.get("reported_at", 0)) > float(existing.get("reported_at", 0)):
            reports[key] = report
    return reports


def report_signature(reports):
    return json.dumps(reports, sort_keys=True, default=str)


class UsageService(GObject.GObject):
    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, store=None):
        super().__init__()
        self.store = store
        self.reports = {}
        self._signature = None
        self._timer_id = GLib.timeout_add_seconds(REFRESH_SECONDS, self._timer)
        self.refresh(force=True)

    def _timer(self):
        self.refresh()
        return True

    def refresh(self, force=False):
        try:
            reports = collect_usage()
        except Exception:  # noqa: BLE001 - never let a broken cache crash the UI
            reports = {"codex": None, "claude": None, "grok": None}
        signature = report_signature(reports)
        self.reports = reports
        if force or signature != self._signature:
            self._signature = signature
            self.emit("changed")

    def report(self, key):
        return self.reports.get(key)

    def shutdown(self):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
