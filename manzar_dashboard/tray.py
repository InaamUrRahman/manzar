"""System tray icon and menu (Ayatana AppIndicator)."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

LAYOUTS = [
    ("dashboard", "Full dashboard"),
    ("panorama", "Panorama"),
    ("portrait", "Portrait"),
    ("compact", "Compact"),
]


class Tray:
    """AppIndicator with quick actions. Fails silently when unavailable."""

    def __init__(self, app):
        self.app = app
        self.indicator = None
        self.menu = None
        self._layout_items = {}
        self._layout_handlers = {}
        self._top_item = None
        self._home_item = None
        self._home_handler = None
        try:
            gi.require_version("AyatanaAppIndicator3", "0.1")
            from gi.repository import AyatanaAppIndicator3 as AppIndicator
        except Exception:  # noqa: BLE001
            AppIndicator = None
        if AppIndicator is None:
            return
        try:
            indicator = AppIndicator.Indicator.new(
                "manzar-dashboard", "manzar", AppIndicator.IndicatorCategory.APPLICATION_STATUS
            )
            indicator.set_title("Manzar Dashboard")
            try:
                indicator.set_icon_full("manzar", "Manzar Dashboard")
            except Exception:  # noqa: BLE001
                try:
                    indicator.set_icon("manzar")
                except Exception:  # noqa: BLE001
                    pass
            self.menu = self._build_menu()
            indicator.set_menu(self.menu)
            indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
            try:
                indicator.connect("activate", self._on_activate)
            except Exception:  # noqa: BLE001
                pass
            self.indicator = indicator
        except Exception:  # noqa: BLE001
            self.indicator = None

    @property
    def active(self):
        return self.indicator is not None

    def _build_menu(self):
        menu = Gtk.Menu()
        self._top_item = Gtk.MenuItem(label="Show dashboard")
        self._top_item.connect("activate", lambda *_: self._on_activate())
        menu.append(self._top_item)

        layout_item = Gtk.MenuItem(label="Layout")
        submenu = Gtk.Menu()
        group = None
        current = self.app.store.get("layout", "dashboard")
        for key, label in LAYOUTS:
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = group or item
            item.set_active(key == current)
            handler_id = item.connect("activate", lambda _item, k=key: self.app.set_layout(k))
            submenu.append(item)
            self._layout_items[key] = item
            self._layout_handlers[key] = handler_id
        layout_item.set_submenu(submenu)
        menu.append(layout_item)

        settings_item = Gtk.MenuItem(label="Settings…")
        settings_item.connect("activate", lambda *_: self.app.open_settings("widgets"))
        menu.append(settings_item)

        refresh_item = Gtk.MenuItem(label="Refresh data")
        refresh_item.connect("activate", lambda *_: self.app.refresh_data())
        menu.append(refresh_item)

        self._home_item = Gtk.CheckMenuItem(label="Home screen mode")
        self._home_item.set_active(bool(self.app.store.get("home_screen", False)))
        self._home_handler = self._home_item.connect(
            "toggled", lambda item: self.app.store.set("home_screen", bool(item.get_active()))
        )
        menu.append(self._home_item)

        menu.append(Gtk.SeparatorMenuItem())

        hide_item = Gtk.MenuItem(label="Hide dashboard")
        hide_item.connect("activate", lambda *_: self.app.hide_dashboard())
        menu.append(hide_item)

        quit_item = Gtk.MenuItem(label="Quit Manzar")
        quit_item.connect("activate", lambda *_: self.app.quit_app())
        menu.append(quit_item)
        menu.show_all()
        return menu

    def _on_activate(self, *_args):
        self.app.toggle_dashboard()

    def update(self):
        current = self.app.store.get("layout", "dashboard")
        # Menu items exported through AppIndicator can emit "activate"/"toggled"
        # when set_active() syncs them. Block every handler while syncing, and
        # only activate the current layout so the radio group stays consistent.
        for key, item in self._layout_items.items():
            handler_id = self._layout_handlers.get(key)
            if handler_id is not None:
                item.handler_block(handler_id)
        try:
            target = self._layout_items.get(current)
            if target is not None and not target.get_active():
                target.set_active(True)
            for key, item in self._layout_items.items():
                if key != current and item.get_active():
                    item.set_active(False)
        finally:
            for key, item in self._layout_items.items():
                handler_id = self._layout_handlers.get(key)
                if handler_id is not None:
                    item.handler_unblock(handler_id)
        if self._home_item is not None:
            wanted = bool(self.app.store.get("home_screen", False))
            if self._home_handler is not None:
                self._home_item.handler_block(self._home_handler)
            try:
                if bool(self._home_item.get_active()) != wanted:
                    self._home_item.set_active(wanted)
            finally:
                if self._home_handler is not None:
                    self._home_item.handler_unblock(self._home_handler)
        if self._top_item is not None:
            visible = bool(self.app.window and self.app.window.get_visible())
            self._top_item.set_label("Hide dashboard" if visible else "Show dashboard")
