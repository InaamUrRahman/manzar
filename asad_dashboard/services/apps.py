"""Desktop application registry: friendly names, icons and open/focus helpers.

Foreground windows are identified by their X11 WM_CLASS. This module maps that
class to a matching ``.desktop`` entry (name, icon, desktop id and executable)
and can either raise the app's existing window or launch it. Websites are
opened in the user's default browser.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import gi
gi.require_version("GLib", "2.0")
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

_FIELD_CODES = re.compile(r"%[fFuUdDnNickvm]")
_DEVNULL = subprocess.DEVNULL

# Friendly labels for window classes that have no desktop entry on this machine.
FALLBACK_NAMES = {
    "firefox": "Firefox",
    "firefox-esr": "Firefox ESR",
    "librewolf": "LibreWolf",
    "google-chrome": "Google Chrome",
    "chrome": "Chrome",
    "chromium": "Chromium",
    "chromium-browser": "Chromium",
    "brave-browser": "Brave",
    "microsoft-edge": "Microsoft Edge",
    "opera": "Opera",
    "vivaldi-stable": "Vivaldi",
    "gnome-terminal-server": "Terminal",
    "gnome-terminal": "Terminal",
    "org.gnome.terminal": "Terminal",
    "org.gnome.nautilus": "Files",
    "nemo": "Files",
    "nautilus": "Files",
    "code": "Visual Studio Code",
    "code-insiders": "VS Code Insiders",
    "codium": "VSCodium",
    "vlc": "VLC",
    "rhythmbox": "RhythmBox",
    "spotify": "Spotify",
    "libreoffice-writer": "LibreOffice Writer",
    "libreoffice-calc": "LibreOffice Calc",
    "libreoffice-impress": "LibreOffice Impress",
    "gimp": "GIMP",
    "inkscape": "Inkscape",
    "thunderbird": "Thunderbird",
    "telegram": "Telegram",
    "telegramdesktop": "Telegram",
    "discord": "Discord",
    "slack": "Slack",
    "obs": "OBS Studio",
    "xterm": "XTerm",
    "kitty": "Kitty",
}

# WM_CLASS values that differ from the desktop-id stem of their .desktop entry.
_DESKTOP_ALIASES = {
    "gnome-terminal-server": "org.gnome.terminal",
    "gnome-terminal": "org.gnome.terminal",
    "nautilus": "nemo",
    "org.gnome.nautilus": "nemo",
    "chromium-browser": "chromium",
}


def normalize_class(class_name):
    """Normalise a WM_CLASS value into a stable lookup key."""
    return str(class_name or "").strip().lower()


def display_name_fallback(key):
    if key in FALLBACK_NAMES:
        return FALLBACK_NAMES[key]
    words = [part for part in re.split(r"[-_.\s]+", key) if part]
    if not words:
        return "Application"
    return " ".join(word[:1].upper() + word[1:] for word in words)


def _desktop_dirs():
    dirs = []
    seen = set()

    def add(base):
        path = Path(str(base)).expanduser() / "applications"
        try:
            key = str(path)
            if key not in seen and path.is_dir():
                seen.add(key)
                dirs.append(path)
        except OSError:
            pass

    data_home = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    add(data_home)
    for base in GLib.get_system_data_dirs() or []:
        add(base)
    add("/var/lib/flatpak/exports/share")
    add(Path.home() / ".local/share/flatpak/exports/share")
    add("/var/lib/snapd/desktop")
    return dirs


def _parse_exec(exec_line):
    """Turn a desktop Exec= line into an argv list without field codes."""
    line = _FIELD_CODES.sub("", exec_line or "").strip()
    if not line:
        return []
    try:
        parts = shlex.split(line)
    except ValueError:
        parts = line.split()
    while parts and os.path.basename(parts[0]) == "env":
        parts = parts[1:]
        while parts and "=" in parts[0] and not parts[0].startswith("/"):
            parts = parts[1:]
    return [part for part in parts if part]


def _read_desktop_file(path):
    try:
        keyfile = GLib.KeyFile()
        keyfile.load_from_file(str(path), GLib.KeyFileFlags.NONE)
    except (GLib.Error, OSError):
        return None

    def get(key, default=""):
        try:
            value = keyfile.get_string("Desktop Entry", key)
            return value if value is not None else default
        except GLib.Error:
            return default

    if get("Type") != "Application":
        return None
    if get("Hidden", "false").lower() == "true" or get("NoDisplay", "false").lower() == "true":
        return None
    name = get("Name").strip()
    if not name:
        return None
    exec_line = get("Exec")
    argv = _parse_exec(exec_line)
    executable = os.path.basename(argv[0]).lower() if argv else ""
    desktop_id = path.name
    stem = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
    return {
        "desktop_id": desktop_id,
        "desktop_path": str(path),
        "stem": stem.lower(),
        "name": name,
        "icon": get("Icon").strip(),
        "wm_class": get("StartupWMClass").strip().lower(),
        "executable": executable,
        "exec_argv": argv,
    }


class AppRegistry:
    """Lazy index of installed desktop entries with a small resolve cache."""

    def __init__(self):
        self._entries = None
        self._by_wm = {}
        self._by_stem = {}
        self._by_exe = {}
        self._by_name = {}
        self._cache = {}

    def _load(self):
        if self._entries is not None:
            return
        entries = []
        seen_paths = set()
        for directory in _desktop_dirs():
            try:
                files = sorted(directory.glob("*.desktop"))
            except OSError:
                continue
            for path in files:
                key = str(path)
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                entry = _read_desktop_file(path)
                if entry is None:
                    continue
                entries.append(entry)
                if entry["wm_class"]:
                    self._by_wm.setdefault(entry["wm_class"], entry)
                self._by_stem.setdefault(entry["stem"], entry)
                if entry["executable"]:
                    self._by_exe.setdefault(entry["executable"], entry)
                self._by_name.setdefault(entry["name"].lower(), entry)
        self._entries = entries

    def reload(self):
        self._entries = None
        self._by_wm.clear()
        self._by_stem.clear()
        self._by_exe.clear()
        self._by_name.clear()
        self._cache.clear()

    def match_entry(self, wm_class):
        self._load()
        key = normalize_class(wm_class)
        if not key:
            return None
        if key in self._by_wm:
            return self._by_wm[key]
        if key in self._by_stem:
            return self._by_stem[key]
        if key in self._by_exe:
            return self._by_exe[key]
        if key in self._by_name:
            return self._by_name[key]
        alias = _DESKTOP_ALIASES.get(key)
        if alias and alias in self._by_stem:
            return self._by_stem[alias]
        return None

    def resolve(self, wm_class):
        """Return display/launch metadata for a foreground window class."""
        key = normalize_class(wm_class)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        entry = self.match_entry(key)
        if entry is not None:
            info = {
                "key": key,
                "wm_class": key,
                "name": entry["name"],
                "icon": entry["icon"] or entry["executable"] or key,
                "desktop_id": entry["desktop_id"],
                "desktop_path": entry["desktop_path"],
                "exec_argv": list(entry["exec_argv"]),
            }
        else:
            info = {
                "key": key,
                "wm_class": key,
                "name": display_name_fallback(key),
                "icon": "",
                "desktop_id": "",
                "desktop_path": "",
                "exec_argv": [],
            }
        self._cache[key] = info
        return info

    def list_applications(self):
        """Return all installed applications suitable for a shortcut picker."""
        self._load()
        entries = []
        seen_ids = set()
        for entry in self._entries:
            desktop_id = entry["desktop_id"]
            if desktop_id in seen_ids or not entry["exec_argv"]:
                continue
            seen_ids.add(desktop_id)
            entries.append(dict(entry))
        entries.sort(key=lambda item: (item["name"].casefold(), item["desktop_id"].casefold()))
        return entries


_REGISTRY = None


def registry():
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = AppRegistry()
    return _REGISTRY


def resolve(wm_class):
    return registry().resolve(wm_class)


def list_applications():
    return registry().list_applications()


# -- custom (pinned) app shortcuts -------------------------------------------
MAX_CUSTOM_APPS = 6


def _clean_argv(value):
    if not isinstance(value, (list, tuple)):
        return []
    return [str(part) for part in value if str(part or "").strip()]


def clean_custom_apps(raw):
    """Validate the custom_apps setting and return a clean list of dicts."""
    items = []
    seen = set()
    if not isinstance(raw, (list, tuple)):
        return items
    for value in raw:
        if not isinstance(value, dict):
            continue
        name = str(value.get("name") or "").strip()
        argv = _clean_argv(value.get("exec_argv"))
        desktop_id = str(value.get("desktop_id") or "").strip()
        desktop_path = str(value.get("desktop_path") or "").strip()
        if not name or not (argv or desktop_id or desktop_path):
            continue
        marker = desktop_id.lower() or ("name:" + name.casefold())
        if marker in seen:
            continue
        seen.add(marker)
        default_stem = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
        stem = str(value.get("desktop_stem") or default_stem).strip().lower()
        wm_class = normalize_class(value.get("wm_class"))
        executable = str(value.get("executable") or "").strip().lower()
        key = normalize_class(value.get("key")) or wm_class or stem or executable
        if not key:
            continue
        items.append({
            "key": key,
            "name": name,
            "icon": str(value.get("icon") or "").strip(),
            "desktop_id": desktop_id,
            "desktop_path": desktop_path,
            "exec_argv": argv,
            "wm_class": wm_class,
            "desktop_stem": stem,
            "executable": executable,
        })
        if len(items) >= MAX_CUSTOM_APPS:
            break
    return items


def _stored_app_from_entry(app_entry):
    desktop_id = str(app_entry.get("desktop_id") or "").strip()
    stem = str(app_entry.get("stem") or app_entry.get("desktop_stem") or "").strip().lower()
    if not stem and desktop_id.endswith(".desktop"):
        stem = desktop_id[:-8].lower()
    argv = _clean_argv(app_entry.get("exec_argv"))
    wm_class = normalize_class(app_entry.get("wm_class"))
    executable = os.path.basename(argv[0]).lower() if argv else ""
    return {
        "key": wm_class or stem or executable,
        "name": str(app_entry.get("name") or "").strip(),
        "icon": str(app_entry.get("icon") or "").strip(),
        "desktop_id": desktop_id,
        "desktop_path": str(app_entry.get("desktop_path") or "").strip(),
        "exec_argv": argv,
        "wm_class": wm_class,
        "desktop_stem": stem,
        "executable": executable,
    }


def add_custom_app(existing, app_entry):
    """Return (updated_list, added_entry_or_None, error_message)."""
    items = clean_custom_apps(existing)
    entry = _stored_app_from_entry(app_entry or {})
    if not entry["name"] or not (entry["exec_argv"] or entry["desktop_id"] or entry["desktop_path"]):
        return items, None, "That application could not be added."
    marker = entry["desktop_id"].lower() or ("name:" + entry["name"].casefold())
    for item in items:
        other = str(item.get("desktop_id") or "").lower() or ("name:" + str(item.get("name") or "").casefold())
        if other == marker:
            return items, None, "That app is already in your shortcuts."
    if len(items) >= MAX_CUSTOM_APPS:
        return items, None, "You can add up to %d custom apps. Remove one first." % MAX_CUSTOM_APPS
    items.append(entry)
    return items, entry, ""


def remove_custom_app(existing, desktop_id="", key=""):
    did = str(desktop_id or "").strip().lower()
    wanted_key = normalize_class(key)
    result = []
    for item in clean_custom_apps(existing):
        item_did = str(item.get("desktop_id") or "").lower()
        if did and item_did == did:
            continue
        if not did and wanted_key and item.get("key") == wanted_key:
            continue
        if did and not item_did and wanted_key and item.get("key") == wanted_key:
            continue
        result.append(item)
    return result


def focus_keys(entry):
    """Candidate WM_CLASS keys to look for when focusing an app window."""
    keys = []
    for value in (
        entry.get("key"),
        entry.get("wm_class"),
        entry.get("desktop_stem"),
        entry.get("executable"),
    ):
        key = normalize_class(value)
        if key and key not in keys:
            keys.append(key)
    return keys


def reset_registry():
    global _REGISTRY
    _REGISTRY = None


# -- window focus / launching -------------------------------------------------
def parse_wmctrl_windows(text):
    """Parse ``wmctrl -lx`` output into dicts with id and WM_CLASS token."""
    windows = []
    for line in (text or "").splitlines():
        parts = line.split(None, 4)
        if len(parts) < 4:
            continue
        windows.append({
            "id": parts[0],
            "desktop": parts[1],
            "wm_class_token": parts[2].lower(),
            "host": parts[3],
            "title": parts[4] if len(parts) > 4 else "",
        })
    return windows


def window_matches_class(key, token):
    """True when a wmctrl ``instance.class`` token belongs to the class key."""
    key = normalize_class(key)
    token = (token or "").strip().lower()
    if not key or not token:
        return False
    if token == key:
        return True
    return token.endswith("." + key)


def find_window_ids(key):
    wmctrl = shutil.which("wmctrl")
    if not wmctrl:
        return []
    try:
        result = subprocess.run(
            [wmctrl, "-lx"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=0.9,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [
        window["id"] for window in parse_wmctrl_windows(result.stdout)
        if window_matches_class(key, window["wm_class_token"])
    ]


def focus_existing(key):
    """Raise an already running window of this app. Returns True on success."""
    wmctrl = shutil.which("wmctrl")
    if not wmctrl:
        return False
    ids = find_window_ids(key)
    if not ids:
        return False
    try:
        result = subprocess.run(
            [wmctrl, "-i", "-a", ids[0]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.2,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _spawn(argv):
    try:
        subprocess.Popen(
            argv, stdin=_DEVNULL, stdout=_DEVNULL, stderr=_DEVNULL, start_new_session=True
        )
        return True
    except (OSError, ValueError):
        return False


def launch_entry(entry):
    """Launch an application described by a resolved entry dict."""
    desktop_path = entry.get("desktop_path") or ""
    desktop_id = entry.get("desktop_id") or ""
    if desktop_path and os.path.isfile(desktop_path):
        try:
            info = Gio.DesktopAppInfo.new_from_filename(desktop_path)
        except Exception:  # noqa: BLE001
            info = None
        if info is not None:
            try:
                info.launch([], None)
                return True
            except Exception:  # noqa: BLE001
                pass
    if desktop_id and shutil.which("gtk-launch"):
        if _spawn(["gtk-launch", desktop_id]):
            return True
    if desktop_path and os.path.isfile(desktop_path) and shutil.which("gio"):
        if _spawn(["gio", "launch", desktop_path]):
            return True
    argv = list(entry.get("exec_argv") or [])
    if argv:
        executable = argv[0]
        if os.path.isabs(executable) or shutil.which(executable):
            if _spawn(argv):
                return True
    return False


def open_app(entry):
    """Bring an app to the front, launching it first when it is not running."""
    for key in focus_keys(entry):
        if focus_existing(key):
            return True
    return launch_entry(entry)


def open_url(url, parent=None):
    """Open an http(s) URL in the user's default browser."""
    if not url:
        return False
    try:
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, Gtk  # noqa: E402

        if parent is not None:
            if Gtk.show_uri_on_window(parent, url, Gdk.CURRENT_TIME):
                return True
        else:
            screen = Gdk.Screen.get_default()
            if screen is not None and Gtk.show_uri(screen, url, Gdk.CURRENT_TIME):
                return True
    except Exception:  # noqa: BLE001
        pass
    return _spawn(["xdg-open", url])
