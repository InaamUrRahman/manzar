"""The Top apps card: today's most used applications plus pinned shortcuts.

Every row is a button. Clicking a row brings the application's window to the
front, launching it when it is not running.
"""
from __future__ import annotations

import os

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gtk  # noqa: E402

from ..services.apps import MAX_CUSTOM_APPS, clean_custom_apps, focus_keys, open_app  # noqa: E402
from ..util import format_duration_short  # noqa: E402
from .base import ManzarCard, make_label  # noqa: E402
from .common import Meter  # noqa: E402

RANK_COLORS = ["accent", "blue", "amber", "purple", "accent_strong"]
FALLBACK_ICON = "application-x-executable-symbolic"
SHORTCUT_GLYPH = "↗"


def app_icon_image(icon, size=22):
    """Build a Gtk.Image for a desktop icon (theme name or absolute path)."""
    name = str(icon or "").strip()
    if name and os.path.isabs(name) and os.path.isfile(name):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(name, size, size, True)
            image = Gtk.Image.new_from_pixbuf(pixbuf)
            image.set_valign(Gtk.Align.CENTER)
            return image
        except Exception:  # noqa: BLE001
            pass
    theme = Gtk.IconTheme.get_default()
    icon_name = ""
    if name and not os.path.isabs(name) and theme is not None and theme.has_icon(name):
        icon_name = name
    if not icon_name:
        icon_name = FALLBACK_ICON
        if theme is not None and not theme.has_icon(icon_name):
            icon_name = "application-default-icon"
    image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
    image.set_pixel_size(size)
    image.set_valign(Gtk.Align.CENTER)
    return image


class TopAppsCard(ManzarCard):
    def __init__(self, app, compact=False):
        super().__init__(app, "topapps", title="Top apps", tag="Today", tag_class="tag-accent")
        self.compact = bool(compact)
        self.limit = 5 if self.compact else 6
        self._last_keys = None
        self._rows = {}
        self._empty_shown = False

        self.add_header_action(
            "list-add-symbolic",
            "Add a pinned app shortcut (up to %d)" % MAX_CUSTOM_APPS,
            lambda: self._open_add_dialog(),
        )

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.set_margin_top(8)
        self.box.pack_start(self.body, True, True, 0)

        self.hint = make_label("Click an app to open or focus it", "t-card-hint", ellipsize=3)
        self.box.pack_end(self.hint, False, False, 0)
        self.bind(app.store, "changed", self._on_store_changed)
        self.tick()

    # -- actions ------------------------------------------------------------
    def _open(self, entry):
        if not open_app(entry):
            self.hint.set_text("Could not open %s" % entry.get("name", "app"))

    def _open_add_dialog(self):
        from ..dialogs.addapp import AddAppDialog

        dialog = AddAppDialog(self.app, self.app.window)
        dialog.run()
        dialog.destroy()

    def extend_card_menu(self, menu):
        menu.append(Gtk.SeparatorMenuItem())
        add_item = Gtk.MenuItem(label="Add app shortcut…")
        add_item.connect("activate", lambda *_: self._open_add_dialog())
        menu.append(add_item)
        manage = Gtk.MenuItem(label="Manage shortcuts…")
        manage.connect("activate", lambda *_: self.app.open_settings("widgets"))
        menu.append(manage)

    def _on_store_changed(self, _store, key):
        if key == "custom_apps":
            self._last_keys = None
            self.tick()

    # -- data ---------------------------------------------------------------
    def _display_entries(self):
        custom = clean_custom_apps(self.app.store.get("custom_apps", []))
        tracked = self.app.screentime.top_apps(200)
        tracked_by_key = {item["key"]: item for item in tracked}
        tracked_by_did = {}
        for item in tracked:
            desktop_id = str(item.get("desktop_id") or "").lower()
            if desktop_id:
                tracked_by_did.setdefault(desktop_id, item)

        entries = []
        used_tracked = set()
        for item in custom:
            entry = dict(item)
            entry["custom"] = True
            desktop_id = str(item.get("desktop_id") or "").lower()
            match = tracked_by_did.get(desktop_id) if desktop_id else None
            if match is None:
                for key in focus_keys(item):
                    if key in tracked_by_key:
                        match = tracked_by_key[key]
                        break
            if match is not None:
                entry["seconds"] = float(match.get("seconds", 0) or 0)
                used_tracked.add(match["key"])
            else:
                entry["seconds"] = 0.0
            entries.append(entry)
        for item in tracked:
            if len(entries) >= self.limit:
                break
            if item["key"] in used_tracked:
                continue
            entry = dict(item)
            entry["custom"] = False
            entries.append(entry)
        return entries[: self.limit]

    # -- rendering ----------------------------------------------------------
    def _clear(self):
        for child in self.body.get_children():
            child.destroy()
        self._rows = {}
        self._empty_shown = False

    def _build_rows(self, entries):
        self._clear()
        entries = entries[: self.limit]
        if not entries:
            empty = make_label("No apps yet", "t-app-empty", xalign=0.5, halign=Gtk.Align.CENTER, ellipsize=3)
            empty.set_margin_top(14)
            self.body.pack_start(empty, False, False, 0)
            self._empty_shown = True
            self.hint.set_text("Use + to pin your daily apps")
            self._last_keys = []
            return
        self.hint.set_text("Click to open or focus · + adds apps")
        self._last_keys = [entry["key"] for entry in entries]
        top_seconds = max(float(entry.get("seconds", 0) or 0) for entry in entries) or 1.0
        for index, entry in enumerate(entries):
            seconds = float(entry.get("seconds", 0) or 0)
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_can_focus(False)
            button.get_style_context().add_class("app-row")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
            row.pack_start(app_icon_image(entry.get("icon"), 22), False, False, 0)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            text_col.set_hexpand(True)
            text_col.set_valign(Gtk.Align.CENTER)
            name_text = str(entry.get("name") or entry["key"])
            name_label = make_label(name_text, "t-app-name", ellipsize=3)
            name_label.set_halign(Gtk.Align.START)
            meter = Meter(self.app, 100.0 * seconds / top_seconds,
                          color_key=RANK_COLORS[index % len(RANK_COLORS)], height=5)
            text_col.pack_start(name_label, False, False, 0)
            text_col.pack_start(meter, False, False, 0)
            row.pack_start(text_col, True, True, 0)

            label = format_duration_short(seconds) if seconds > 0 else SHORTCUT_GLYPH
            time_label = make_label(label, "t-app-time", xalign=1.0)
            time_label.set_valign(Gtk.Align.CENTER)
            time_label.set_size_request(46, -1)
            row.pack_end(time_label, False, False, 0)

            button.add(row)
            if entry.get("custom"):
                tooltip = "Pinned shortcut · Open or focus %s" % name_text
            else:
                tooltip = "Open or focus %s" % name_text
            button.set_tooltip_text(tooltip)
            button.connect("clicked", lambda _button, item=dict(entry): self._open(item))
            self.body.pack_start(button, False, False, 0)
            self._rows[entry["key"]] = {
                "time_label": time_label,
                "meter": meter,
                "seconds": seconds,
                "shown_seconds": int(seconds),
                "shown_label": label,
                "shown_fraction": 100.0 * seconds / top_seconds,
            }
        self.body.show_all()

    def _update_rows(self, entries):
        top_seconds = max(float(entry.get("seconds", 0) or 0) for entry in entries) or 1.0
        for entry in entries:
            row = self._rows.get(entry["key"])
            if row is None:
                continue
            seconds = float(entry.get("seconds", 0) or 0)
            label = format_duration_short(seconds) if seconds > 0 else SHORTCUT_GLYPH
            if label != row["shown_label"]:
                row["shown_label"] = label
                row["time_label"].set_text(label)
            if int(seconds) != row["shown_seconds"]:
                row["shown_seconds"] = int(seconds)
            fraction = 100.0 * seconds / top_seconds
            if abs(fraction - row["shown_fraction"]) > 0.2:
                row["shown_fraction"] = fraction
                row["meter"].set_value(fraction)

    def tick(self, _now=None):
        entries = self._display_entries()
        keys = [entry["key"] for entry in entries]
        if keys != self._last_keys:
            self._build_rows(entries)
        elif entries:
            self._update_rows(entries)
