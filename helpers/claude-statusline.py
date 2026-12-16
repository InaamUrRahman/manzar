#!/usr/bin/env python3
"""Claude Code status-line helper for Manzar Dashboard.

Claude Code can run this script as its ``statusLine`` command. Claude passes a
JSON document on stdin that may contain ``rate_limits``:

    {"rate_limits": {
        "five_hour": {"used_percentage": 42.5, "resets_at": 1760000000},
        "seven_day": {"used_percentage": 18.2, "resets_at": 1760400000}
    }}

Only the window labels, used percentages and reset times are stored, in
``<data dir>/claude.json`` where Manzar picks them up.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

FIELDS = [("five_hour", "5h"), ("seven_day", "7d"), ("spend_limit", "Spend")]


def data_directory():
    override = os.environ.get("MANZAR_DATA_DIR")
    if override:
        return Path(override)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "manzar-dashboard"


def _finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def build_rows(payload):
    rows = []
    limits = payload.get("rate_limits") if isinstance(payload, dict) else None
    if not isinstance(limits, dict):
        return rows
    for name, label in FIELDS:
        window = limits.get(name)
        if not isinstance(window, dict):
            continue
        used = _finite(window.get("used_percentage"))
        reset = _finite(window.get("resets_at"))
        if used is None or reset is None:
            continue
        if reset > 1e12:  # milliseconds -> seconds
            reset /= 1000.0
        rows.append({"label": label, "used": used, "reset": reset})
    return rows


def write_rows(rows, directory=None):
    target = Path(directory) if directory else data_directory()
    target.mkdir(parents=True, exist_ok=True)
    path = target / "claude.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rows), encoding="utf-8")
    tmp.replace(path)
    return path


def summary(rows):
    if not rows:
        return "Claude Code"
    return "  |  ".join("%s %s%% used" % (row["label"], row["used"]) for row in rows)


def main(argv=None):
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        payload = {}
    rows = build_rows(payload)
    if rows:
        try:
            write_rows(rows)
        except OSError:
            pass
    print(summary(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
