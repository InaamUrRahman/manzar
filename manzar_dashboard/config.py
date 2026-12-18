"""Persistent settings and application paths."""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GObject  # noqa: E402

APP_DIR = Path(__file__).resolve().parent.parent
APP_SLUG = "manzar-dashboard"

WIDGET_KEYS = [
    "weather", "prayer", "focus", "dayprogress", "media",
    "screentime", "mail", "topapps", "topsites",
]

# Focus timer durations (minutes), stored under the "focus" settings key.
FOCUS_DEFAULTS = {"focus_minutes": 25, "break_minutes": 5}
FOCUS_LIMITS = {"focus_minutes": (5, 120), "break_minutes": (1, 60)}
FOCUS_STEPS = {"focus_minutes": 5, "break_minutes": 1}

DEFAULTS = {
    "version": 1,
    "location": {
        "name": "Lahore",
        "admin1": "Punjab",
        "country": "Pakistan",
        "latitude": 31.558,
        "longitude": 74.35071,
        "timezone": "Asia/Karachi",
    },
    "prayer": {"method": 1, "school": 1},
    "layout": "dashboard",          # dashboard | panorama | portrait | compact
    "theme": "dark",                # dark | light
    "time24": False,
    "always_on_top": False,
    "start_with_login": False,
    "display": 0,
    "home_screen": False,           # replace the desktop wallpaper while on the dashboard
    "custom_apps": [],              # pinned app shortcuts shown first in Top apps
    "custom_sites": [],             # pinned website shortcuts shown first in Top websites
    "opacity": {"dashboard": 100, "card": 100, "foreground": 100},
    "focus": dict(FOCUS_DEFAULTS),

    "colors": {
        "shared": None,
        "clock": None,
        "media": None,
        "screentime": None,
        "mail": None,
        "focus": None,
        "topapps": None,
        "topsites": None,
        "dayprogress": None,
    },
    "widgets": {key: True for key in WIDGET_KEYS},
    "positions": {},                # layout -> {"dx": int, "dy": int} relative to monitor
    "mail": {
        "enabled": False,
        "address": "",
        "imap_host": "",
        "imap_port": 993,
        "use_ssl": True,
    },
}


def focus_minutes(store, key):
    """Return a stored focus/break length clamped to its allowed range."""
    default = FOCUS_DEFAULTS[key]
    low, high = FOCUS_LIMITS[key]
    value = store.get("focus.%s" % key, default)
    if value is None:
        value = default
    try:
        minutes = int(round(float(value)))
    except (TypeError, ValueError):
        minutes = default
    return max(low, min(high, minutes))


def set_focus_minutes(store, key, value):
    """Store a clamped focus/break length and return whether it changed."""
    low, high = FOCUS_LIMITS[key]
    try:
        minutes = int(round(float(value)))
    except (TypeError, ValueError):
        minutes = FOCUS_DEFAULTS[key]
    minutes = max(low, min(high, minutes))
    return store.set("focus.%s" % key, minutes)


def _xdg(env_name, fallback):
    value = os.environ.get(env_name)
    if value:
        return Path(value) / APP_SLUG
    return Path.home() / fallback / APP_SLUG


def config_dir():
    override = os.environ.get("MANZAR_CONFIG_DIR")
    if override:
        return Path(override)
    return _xdg("XDG_CONFIG_HOME", ".config")


def data_dir():
    override = os.environ.get("MANZAR_DATA_DIR")
    if override:
        return Path(override)
    return _xdg("XDG_DATA_HOME", ".local/share")


def cache_dir():
    override = os.environ.get("MANZAR_CACHE_DIR")
    if override:
        return Path(override)
    return _xdg("XDG_CACHE_HOME", ".cache")


def settings_path():
    return config_dir() / "settings.json"


def autostart_path():
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "autostart" / f"{APP_SLUG}.desktop"


def autostart_command():
    launcher = APP_DIR / "manzar"
    if launcher.exists():
        return str(launcher)
    return f"{os.sys.executable} -m manzar_dashboard"


def _desktop_exec_arg(arg):
    """Quote one argument for a .desktop Exec= line (Desktop Entry spec)."""
    text = str(arg).replace("%", "%%")
    if not text or any(ch in text for ch in ' \t\n"\'\\><~|&;$*?#()`'):
        for ch in ("\\", '"', "`", "$"):
            text = text.replace(ch, "\\" + ch)
        return '"%s"' % text
    return text


def apply_autostart(enabled):
    """Create or remove the XDG autostart entry. Returns True on success."""
    target = autostart_path()
    try:
        if enabled:
            target.parent.mkdir(parents=True, exist_ok=True)
            command = _desktop_exec_arg(autostart_command())
            icon = APP_DIR / "assets" / "icons" / "hicolor" / "64x64" / "apps" / "manzar.png"
            content = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Manzar Dashboard\n"
                "Comment=Linux desktop dashboard\n"
                f"Exec={command}\n"
                f"Path={APP_DIR}\n"
                f"Icon={icon}\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n"
            )
            target.write_text(content, encoding="utf-8")
        elif target.exists():
            target.unlink()
        return True
    except OSError:
        return False


def deep_merge(base, override):
    """Merge loaded settings over defaults, ignoring fields of the wrong type."""
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for key, value in override.items():
        if key not in base:
            out[key] = copy.deepcopy(value)
            continue
        default = base[key]
        if isinstance(default, dict):
            if isinstance(value, dict):
                out[key] = deep_merge(default, value)
        elif default is None:
            out[key] = copy.deepcopy(value)
        elif isinstance(default, bool):
            if isinstance(value, bool):
                out[key] = value
        elif isinstance(default, (int, float)) and not isinstance(default, bool):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out[key] = value
        elif isinstance(default, type(value)):
            out[key] = copy.deepcopy(value)
    return out


class SettingsStore(GObject.GObject):
    """JSON backed settings store emitting ``changed`` with a top-level key."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, directory=None):
        super().__init__()
        self.dir = Path(directory) if directory else config_dir()
        self.path = self.dir / "settings.json"
        self.first_run = not self.path.exists()
        raw = {}
        if not self.first_run:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raw = {}
        self.data = deep_merge(DEFAULTS, raw)

    # -- dictionary style access ------------------------------------------
    def get(self, dotted, default=None):
        node = self.data
        for part in dotted.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node

    def set(self, dotted, value, save=True):
        parts = dotted.split(".")
        node = self.data
        for part in parts[:-1]:
            nxt = node.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                node[part] = nxt
            node = nxt
        if node.get(parts[-1]) == value and parts[-1] in node:
            return False
        node[parts[-1]] = value
        if save:
            self.save()
        self.emit("changed", parts[0])
        return True

    def save(self):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(self.dir, 0o700)
            except OSError:
                pass
            fd, tmp = tempfile.mkstemp(prefix="settings.", suffix=".json", dir=str(self.dir))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(self.data, handle, ensure_ascii=False, indent=2)
                    handle.write("\n")
                os.chmod(tmp, 0o600)
                os.replace(tmp, self.path)
            except Exception:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError:
            pass
