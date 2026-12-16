"""MPRIS (D-Bus) media player integration."""
from __future__ import annotations

import hashlib
import os
import threading
import urllib.parse

import gi
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib, GObject  # noqa: E402

from ..config import cache_dir  # noqa: E402
from ..util import download_bytes  # noqa: E402

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
OBJECT_PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
ROOT_IFACE = "org.mpris.MediaPlayer2"

FRIENDLY_NAMES = {
    "spotify": "Spotify",
    "firefox": "Firefox",
    "mozilla firefox": "Firefox",
    "chromium": "Browser",
    "google chrome": "Browser",
    "chrome": "Browser",
    "vlc": "VLC",
    "vlc media player": "VLC",
    "rhythmbox": "Rhythmbox",
    "strawberry": "Strawberry",
    "audacious": "Audacious",
    "mpv": "mpv",
    "celluloid": "Celluloid",
    "elisa": "Elisa",
    "lollypop": "Lollypop",
}


class MediaService(GObject.GObject):
    """Reads and controls the active MPRIS player over the session bus."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self):
        super().__init__()
        self.available = False
        self.connection = None
        self.bus_name = None
        self.identity = ""
        self.title = ""
        self.artist = ""
        self.album = ""
        self.art_url = ""
        self.art_path = None
        self.status = "Stopped"
        self._sub_id = None
        self._owner_sub_id = None
        self._polling = False
        self._art_fetching = None
        self._last_signature = None
        self._timer_id = None
        try:
            self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.available = self.connection is not None
        except GLib.Error:
            self.connection = None
            self.available = False
        if not self.available:
            return
        try:
            self._owner_sub_id = self.connection.signal_subscribe(
                "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE,
                self._on_owner_changed,
            )
        except GLib.Error:
            self._owner_sub_id = None
        self._poll()
        self._timer_id = GLib.timeout_add_seconds(2, self._timer)

    # -- naming -------------------------------------------------------------
    @property
    def friendly_name(self):
        if not self.bus_name:
            return "Media"
        low = (self.identity or "").strip().lower()
        if low in FRIENDLY_NAMES:
            return FRIENDLY_NAMES[low]
        for needle, label in FRIENDLY_NAMES.items():
            if needle in low:
                return label
        if self.identity:
            return self.identity
        tail = self.bus_name[len(MPRIS_PREFIX):].split(".")[0]
        return tail.capitalize() if tail else "Media"
    @property
    def has_player(self):
        return bool(self.bus_name)

    @property
    def is_playing(self):
        return self.status == "Playing"

    # -- timers and subscriptions ------------------------------------------
    def _timer(self):
        self._poll()
        return True

    def _on_owner_changed(self, *_args):
        GLib.idle_add(self._idle_poll)
        return False

    def _on_props_changed(self, *_args):
        GLib.idle_add(self._idle_poll)
        return False

    def _idle_poll(self):
        self._poll()
        return False

    def _subscribe_player(self):
        if self._sub_id is not None and self.connection is not None:
            try:
                self.connection.signal_unsubscribe(self._sub_id)
            except Exception:  # noqa: BLE001
                pass
            self._sub_id = None
        if self.bus_name is None or self.connection is None:
            return
        try:
            self._sub_id = self.connection.signal_subscribe(
                self.bus_name, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                OBJECT_PATH, PLAYER_IFACE, Gio.DBusSignalFlags.NONE,
                self._on_props_changed,
            )
        except GLib.Error:
            self._sub_id = None

    # -- D-Bus helpers ------------------------------------------------------
    def _get_all(self, bus_name, interface):
        reply = self.connection.call_sync(
            bus_name, OBJECT_PATH, "org.freedesktop.DBus.Properties", "GetAll",
            GLib.Variant("(s)", (interface,)), None, Gio.DBusCallFlags.NONE, 900, None,
        )
        value = reply.unpack()
        return value[0] if value else {}

    def _list_players(self):
        reply = self.connection.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
            "ListNames", None, None, Gio.DBusCallFlags.NONE, 900, None,
        )
        names = reply.unpack()[0]
        return sorted(name for name in names if name.startswith(MPRIS_PREFIX) and len(name) > len(MPRIS_PREFIX))

    def _poll(self):
        if not self.available or self._polling or self.connection is None:
            return
        self._polling = True
        try:
            players = []
            for name in self._list_players():
                try:
                    props = self._get_all(name, PLAYER_IFACE)
                except GLib.Error:
                    continue
                players.append((name, props))
            playing = [p for p in players if p[1].get("PlaybackStatus") == "Playing"]
            paused = [p for p in players if p[1].get("PlaybackStatus") == "Paused"]
            chosen = (playing or paused or players or [None])[0]
            if chosen is None:
                self._apply(None, "", {}, "Stopped")
            else:
                name, props = chosen
                identity = self.identity
                if name != self.bus_name:
                    identity = ""
                    try:
                        root = self._get_all(name, ROOT_IFACE)
                        identity = str(root.get("Identity") or "")
                    except GLib.Error:
                        identity = ""
                    self._subscribe_player_after_set(name)
                self._apply(name, identity, props, str(props.get("PlaybackStatus") or "Stopped"))
        except GLib.Error:
            pass
        finally:
            self._polling = False

    def _subscribe_player_after_set(self, name):
        # _apply() sets self.bus_name; subscribe using the new name right away.
        self._pending_subscribe = True

    def _apply(self, name, identity, props, status):
        if name is None:
            self.bus_name = None
            self.identity = ""
            self.title = ""
            self.artist = ""
            self.album = ""
            self.status = "Stopped"
            self._update_art("")
        else:
            if name != self.bus_name:
                self.bus_name = name
                self.identity = identity
                self._subscribe_player()
            metadata = props.get("Metadata") or {}
            self.title = str(metadata.get("xesam:title") or "").strip()
            artists = metadata.get("xesam:artist") or []
            if isinstance(artists, (list, tuple)):
                self.artist = ", ".join(str(a).strip() for a in artists if str(a).strip())
            else:
                self.artist = str(artists).strip()
            self.album = str(metadata.get("xesam:album") or "").strip()
            self.status = status
            self._update_art(str(metadata.get("mpris:artUrl") or ""))
        self._emit_if_changed()

    def _emit_if_changed(self):
        signature = (self.bus_name, self.friendly_name, self.title, self.artist, self.album, self.status, self.art_path)
        if signature != self._last_signature:
            self._last_signature = signature
            self.emit("changed")

    # -- artwork ------------------------------------------------------------
    def _update_art(self, url):
        if url == self.art_url:
            return
        self.art_url = url
        self.art_path = None
        if not url:
            return
        if url.startswith("file://"):
            path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
            if os.path.isfile(path):
                self.art_path = path
            return
        if url.startswith("http://") or url.startswith("https://"):
            digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
            target = cache_dir() / ("art_%s.img" % digest)
            if target.is_file() and target.stat().st_size > 0:
                self.art_path = str(target)
                return
            if self._art_fetching == url:
                return
            self._art_fetching = url
            threading.Thread(target=self._art_worker, args=(url, target), daemon=True).start()

    def _art_worker(self, url, target):
        try:
            data = download_bytes(url, timeout=10, limit=8 * 1024 * 1024)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = str(target) + ".tmp"
            with open(tmp, "wb") as handle:
                handle.write(data)
            os.replace(tmp, target)
            GLib.idle_add(self._art_finished, url, str(target), None)
        except Exception as exc:  # noqa: BLE001
            GLib.idle_add(self._art_finished, url, None, str(exc))

    def _art_finished(self, url, path, _error):
        if self._art_fetching == url:
            self._art_fetching = None
        if self.art_url == url and path:
            self.art_path = path
            self._emit_if_changed()
        return False

    # -- actions ------------------------------------------------------------
    def _call_player(self, method):
        if not self.available or not self.bus_name or self.connection is None:
            return
        try:
            self.connection.call(
                self.bus_name, OBJECT_PATH, PLAYER_IFACE, method, None, None,
                Gio.DBusCallFlags.NONE, 1500, None, self._action_finished,
            )
        except GLib.Error:
            pass

    def _action_finished(self, connection, result):
        try:
            connection.call_finish(result)
        except GLib.Error:
            pass
        GLib.timeout_add(280, self._delayed_poll)

    def _delayed_poll(self):
        self._poll()
        return False

    def play_pause(self):
        self._call_player("PlayPause")

    def next_track(self):
        self._call_player("Next")

    def previous_track(self):
        self._call_player("Previous")
