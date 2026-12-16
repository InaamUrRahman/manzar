"""Today's top websites from local browser history (Firefox and Chromium family).

The history databases are opened read-only. Nothing leaves the computer: the
service only aggregates today's http(s) visits and keeps the display fields the
dashboard needs (url, title, host, visit count and last visit time).
"""
from __future__ import annotations

import ipaddress
import re
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import gi
gi.require_version("GLib", "2.0")
gi.require_version("GObject", "2.0")
from gi.repository import GLib, GObject  # noqa: E402

from ..util import now_in  # noqa: E402

CHROMIUM_DIRS = [
    ".config/google-chrome",
    ".config/chromium",
    ".config/BraveSoftware/Brave-Browser",
    ".config/microsoft-edge",
    ".config/vivaldi",
    ".config/opera",
    ".var/app/com.google.Chrome/config/google-chrome",
    ".var/app/org.chromium.Chromium/config/chromium",
    "snap/chromium/common/chromium",
    "snap/brave/common/.config/BraveSoftware/Brave-Browser",
]
FIREFOX_GLOBS = [
    ".mozilla/firefox/*/places.sqlite",
    "snap/firefox/common/.mozilla/firefox/*/places.sqlite",
    ".var/app/org.mozilla.firefox/.mozilla/firefox/*/places.sqlite",
    ".librewolf/*/places.sqlite",
    ".waterfox/*/places.sqlite",
]
WEBKIT_EPOCH_DELTA = 11644473600  # seconds between 1601-01-01 and Unix epoch

_BIDI_AND_CONTROL = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\u0000-\u001f\u007f]")


def clean_title(title):
    text = _BIDI_AND_CONTROL.sub(" ", str(title or ""))
    return re.sub(r"\s+", " ", text).strip()


def display_host(url):
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        host = ""
    host = host.strip(".").lower()
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("ascii").decode("idna")
    except (UnicodeError, AttributeError):
        pass
    return host


# -- custom (pinned) website shortcuts ----------------------------------------
MAX_CUSTOM_SITES = 5
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")
_HOST_LABEL_RE = re.compile(r"^[a-z0-9\u0080-\uffff](?:[a-z0-9\u0080-\uffff-]{0,61}[a-z0-9\u0080-\uffff])?$")


def normalize_site_url(raw):
    """Return a clean http(s) URL, adding https:// when the scheme is omitted."""
    text = str(raw or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return ""
    if not _SCHEME_RE.match(text):
        if "://" in text:
            return ""
        # Reject non-web schemes such as mailto: or javascript:; allow host:port.
        colon = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):(.*)$", text)
        if colon:
            prefix, rest = colon.group(1).lower(), colon.group(2)
            if not (("." in prefix or prefix == "localhost") and rest.isdigit()):
                return ""
        text = "https://" + text
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        return ""
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return ""
    host = (parts.hostname or "").strip(".").lower()
    if not host or len(host) > 253 or ":" in host:
        return ""
    try:
        ipv4 = ipaddress.IPv4Address(host)
    except ValueError:
        ipv4 = None
    if ipv4 is None and host != "localhost":
        labels = host.split(".")
        if len(labels) < 2 or not all(_HOST_LABEL_RE.match(label) for label in labels):
            return ""
        if labels[-1].isdigit():
            return ""
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    netloc = ascii_host
    if port is not None and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = "%s:%d" % (ascii_host, port)
    path = parts.path or "/"
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def clean_custom_sites(raw):
    """Validate the custom_sites setting and return a clean list of dicts."""
    items = []
    seen = set()
    if not isinstance(raw, (list, tuple)):
        return items
    for value in raw:
        if isinstance(value, str):
            name = ""
            url = normalize_site_url(value)
        elif isinstance(value, dict):
            name = clean_title(value.get("name"))
            url = normalize_site_url(value.get("url"))
        else:
            continue
        if not url:
            continue
        marker = url.lower()
        if marker in seen:
            continue
        seen.add(marker)
        items.append({"name": name or display_host(url) or url, "url": url})
        if len(items) >= MAX_CUSTOM_SITES:
            break
    return items


def add_custom_site(existing, name, url):
    """Return (updated_list, added_entry_or_None, error_message)."""
    items = clean_custom_sites(existing)
    raw = str(url or "").strip()
    if not raw:
        return items, None, "Enter a website address, for example youtube.com."
    normalized = normalize_site_url(raw)
    if not normalized:
        return items, None, "That doesn't look like a valid website address."
    if any(item["url"].lower() == normalized.lower() for item in items):
        return items, None, "That website is already in your list."
    if len(items) >= MAX_CUSTOM_SITES:
        return items, None, "You can add up to %d custom websites. Remove one first." % MAX_CUSTOM_SITES
    entry = {"name": clean_title(name) or display_host(normalized) or normalized, "url": normalized}
    items.append(entry)
    return items, entry, ""


def remove_custom_site(existing, url):
    target = str(url or "").strip().lower()
    return [item for item in clean_custom_sites(existing) if item["url"].lower() != target]


def _query(db_path, sql, params):
    """Run a read-only query, falling back to a private copy if locked."""
    path = Path(db_path)
    try:
        uri = "file:%s?mode=ro" % quote(str(path))
        con = sqlite3.connect(uri, uri=True, timeout=0.5)
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        pass
    temp_dir = Path(tempfile.mkdtemp(prefix="manzar-history-"))
    try:
        for suffix in ("", "-wal", "-shm", "-journal"):
            source = Path(str(path) + suffix)
            if source.exists():
                shutil.copy2(source, temp_dir / (path.name + suffix))
        con = sqlite3.connect(str(temp_dir / path.name))
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return []
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _firefox_visits(db_path, since_us):
    sql = (
        "SELECT p.url, p.title, COUNT(*) AS visits, MAX(v.visit_date) AS last "
        "FROM moz_historyvisits v JOIN moz_places p ON p.id = v.place_id "
        "WHERE v.visit_date >= ? AND (p.url LIKE 'http://%' OR p.url LIKE 'https://%') "
        "GROUP BY p.url ORDER BY visits DESC, last DESC LIMIT 80"
    )
    rows = _query(db_path, sql, (int(since_us),))
    result = []
    for url, title, visits, last in rows:
        try:
            last_epoch = float(last) / 1_000_000.0 if last is not None else 0.0
        except (TypeError, ValueError):
            last_epoch = 0.0
        result.append((url, title, int(visits or 0), last_epoch))
    return result


def _chromium_visits(db_path, since_webkit_us):
    sql = (
        "SELECT u.url, u.title, COUNT(*) AS visits, MAX(v.visit_time) AS last "
        "FROM visits v JOIN urls u ON u.id = v.url "
        "WHERE v.visit_time >= ? AND (u.url LIKE 'http://%' OR u.url LIKE 'https://%') "
        "GROUP BY u.url ORDER BY visits DESC, last DESC LIMIT 80"
    )
    rows = _query(db_path, sql, (int(since_webkit_us),))
    result = []
    for url, title, visits, last in rows:
        try:
            last_epoch = float(last) / 1_000_000.0 - WEBKIT_EPOCH_DELTA if last is not None else 0.0
        except (TypeError, ValueError):
            last_epoch = 0.0
        result.append((url, title, int(visits or 0), last_epoch))
    return result


def collect_top_sites(start_epoch, home=None, limit=10):
    """Aggregate today's visits since ``start_epoch`` from local browsers."""
    home = Path(home) if home is not None else Path.home()
    since_us = int(float(start_epoch) * 1_000_000)
    since_webkit = int((float(start_epoch) + WEBKIT_EPOCH_DELTA) * 1_000_000)
    found = {}

    def add(url, title, visits, last_epoch, source):
        if not url or not isinstance(url, str):
            return
        if not url.startswith(("http://", "https://")):
            return
        host = display_host(url)
        if not host or host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
            return
        if visits <= 0:
            return
        clean = clean_title(title)
        item = found.get(url)
        if item is None:
            found[url] = {
                "url": url,
                "title": clean or host,
                "host": host,
                "visits": int(visits),
                "last": float(last_epoch),
                "sources": {source},
            }
            return
        item["visits"] += int(visits)
        if clean:
            item["title"] = clean
        if last_epoch > item["last"]:
            item["last"] = float(last_epoch)
        item["sources"].add(source)

    for pattern in FIREFOX_GLOBS:
        try:
            db_paths = sorted(home.glob(pattern))
        except OSError:
            db_paths = []
        for db_path in db_paths:
            if not db_path.is_file():
                continue
            for url, title, visits, last_epoch in _firefox_visits(db_path, since_us):
                add(url, title, visits, last_epoch, "Firefox")

    for rel in CHROMIUM_DIRS:
        root = home / rel
        if not root.is_dir():
            continue
        profiles = []
        default = root / "Default"
        if default.is_dir():
            profiles.append(default)
        try:
            profiles.extend(sorted(root.glob("Profile *")))
        except OSError:
            pass
        for profile in profiles:
            history = profile / "History"
            if not history.is_file():
                continue
            for url, title, visits, last_epoch in _chromium_visits(history, since_webkit):
                add(url, title, visits, last_epoch, "Chrome")

    ordered = sorted(found.values(), key=lambda item: (-item["visits"], -item["last"], item["url"]))
    result = []
    for item in ordered[: max(0, int(limit))]:
        item = dict(item)
        item["sources"] = sorted(item["sources"])
        result.append(item)
    return result


class SitesService(GObject.GObject):
    """Publishes today's most visited sites; refresh every minute."""

    __gsignals__ = {
        "updated": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.sites = []
        self.error = ""
        self.last_checked = 0.0
        self._timer_id = None
        self.refresh()
        self._timer_id = GLib.timeout_add_seconds(60, self._on_timer)

    def day_start_epoch(self):
        now = now_in(self.store.get("location.timezone"))
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight.timestamp()

    def refresh(self, force=False):
        try:
            self.sites = collect_top_sites(self.day_start_epoch(), home=Path.home(), limit=10)
            self.error = ""
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)
        self.last_checked = time.time()
        self.emit("updated")
        return True

    def _on_timer(self):
        self.refresh()
        return True

    def shutdown(self):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
