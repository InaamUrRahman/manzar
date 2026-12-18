"""Manzar application: lifecycle, main window, services and settings glue."""
from __future__ import annotations

import argparse
import signal
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gio", "2.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import config
from .config import APP_DIR  # noqa: E402
from .services.mail import MailService  # noqa: E402
from .services.mpris import MediaService  # noqa: E402
from .services.prayer import PrayerService, next_prayer  # noqa: E402
from .services.screentime import ScreenTimeService  # noqa: E402
from .services.sites import SitesService  # noqa: E402
from .services.weather import WeatherService  # noqa: E402
from .theme import build_css, palette_for, resolved_colors  # noqa: E402
from .util import APP_ID, APP_NAME, clamp, format_remaining, rgb_to_hex, rgba_tuple  # noqa: E402
from .views import (  # noqa: E402
    DashboardView, HomeView, MINI_LAYOUTS, MINI_SIZES, MiniView, compute_dashboard_spec, redraw_tree,
)

LAYOUT_CHOICES = ["dashboard", "panorama", "portrait", "compact"]
TAB_CHOICES = ["location", "widgets", "appearance", "integrations"]


def build_cli_parser():
    parser = argparse.ArgumentParser(prog="manzar", add_help=False)
    parser.add_argument("--layout", choices=LAYOUT_CHOICES)
    parser.add_argument("--settings", action="store_true")
    parser.add_argument("--tab", choices=TAB_CHOICES)
    parser.add_argument("--hide", action="store_true")
    parser.add_argument("--home", action="store_true")
    parser.add_argument("--window", action="store_true")
    return parser


def parse_cli(args):
    parser = build_cli_parser()
    namespace, _unknown = parser.parse_known_args(list(args))
    return namespace


class MainWindow(Gtk.Window):
    """Frameless transparent window that hosts the dashboard or a mini layout."""

    def __init__(self, app):
        super().__init__(title="Manzar")
        self.app = app
        if getattr(app, "window", None) is None:
            app.window = self
        try:
            self.set_application(app)
        except Exception:  # noqa: BLE001
            pass
        self.view = None
        self._layout = None
        self._compact = False
        self.home_mode = False
        self._tick_id = None
        self._popup_menu = None
        self._screen_rebuild_id = None
        self._pending_place_id = None
        self.is_dragging = False
        self._drag_start = (0, 0)
        self._drag_window_pos = (0, 0)

        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_keep_above(bool(app.store.get("always_on_top", False)))
        self.get_style_context().add_class("manzar-window")

        screen = self.get_screen()
        if screen is not None:
            visual = screen.get_rgba_visual()
            if visual is not None and screen.is_composited():
                self.set_visual(visual)
                self.set_app_paintable(True)
            try:
                screen.connect("monitors-changed", self._on_screen_changed)
                screen.connect("size-changed", self._on_screen_changed)
            except Exception:  # noqa: BLE001
                pass
        self.connect("key-press-event", self._on_key_press)
        self.connect("delete-event", self._on_delete_event)
        self.rebuild_view()
        self._tick_id = GLib.timeout_add_seconds(1, self._tick)

    # -- monitor geometry ---------------------------------------------------
    def _monitor_info(self):
        display = self.get_display() or Gdk.Display.get_default()
        if display is None:
            return (0, 0, 1920, 1050), (0, 0, 1920, 1050)
        count = max(1, display.get_n_monitors())
        try:
            index = int(self.app.store.get("display", 0) or 0)
        except (TypeError, ValueError):
            index = 0
        index = max(0, min(index, count - 1))
        monitor = display.get_monitor(index)
        geometry = monitor.get_geometry()
        workarea = monitor.get_workarea()
        return (
            (geometry.x, geometry.y, geometry.width, geometry.height),
            (workarea.x, workarea.y, workarea.width, workarea.height),
        )

    def _layout_spec(self, layout):
        _geo, work = self._monitor_info()
        if layout == "dashboard":
            return compute_dashboard_spec(work)
        width, height = MINI_SIZES.get(layout, MINI_SIZES["panorama"])
        return width, height, False

    def _apply_mode(self, home):
        """Switch between the floating/dock window and the desktop wallpaper layer."""
        context = self.get_style_context()
        if home:
            self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
            self.set_keep_below(True)
            self.set_keep_above(False)
            self.stick()
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_app_paintable(False)
            context.add_class("home-mode")
            return
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_keep_below(False)
        self.unstick()
        self.set_keep_above(bool(self.app.store.get("always_on_top", False)))
        self.set_accept_focus(True)
        self.set_focus_on_map(True)
        self.set_app_paintable(True)
        context.remove_class("home-mode")

    # -- view lifecycle -----------------------------------------------------
    def rebuild_view(self):
        layout = str(self.app.store.get("layout", "dashboard") or "dashboard")
        if layout != "dashboard" and layout not in MINI_SIZES:
            layout = "dashboard"
        self._layout = layout
        home = bool(self.app.store.get("home_screen", False)) and layout == "dashboard"
        visible_before = self.get_visible()
        mode_changed = home != self.home_mode
        if mode_changed and self.get_realized():
            self.hide()
        self.home_mode = home
        self._apply_mode(home)
        if self.view is not None:
            cleanup = getattr(self.view, "cleanup", None)
            if cleanup is not None:
                try:
                    cleanup()
                except Exception:  # noqa: BLE001
                    pass
            self.remove(self.view)
            self.view.destroy()
            self.view = None

        if home:
            geometry, _workarea = self._monitor_info()
            width, height = geometry[2], geometry[3]
            self.view = HomeView(self.app)
            self._compact = bool(self.view.dashboard.compact)
            self.add(self.view)
            self.set_size_request(width, height)
            self.resize(width, height)
            self.view.show_all()
            after_show = getattr(self.view, "after_show", None)
            if after_show is not None:
                after_show()
        else:
            width, height, compact = self._layout_spec(layout)
            self._compact = compact
            if layout == "dashboard":
                self.view = DashboardView(self.app, compact=compact)
            else:
                self.view = MiniView(self.app, layout)
            self.add(self.view)
            self.set_size_request(width, height)
            self.resize(width, height)
            self.view.show_all()
            after_show = getattr(self.view, "after_show", None)
            if after_show is not None:
                after_show()
        self._schedule_place()
        if visible_before and not self.get_visible():
            self.show()

    def _schedule_place(self):
        if self._pending_place_id is not None:
            GLib.source_remove(self._pending_place_id)
        self._pending_place_id = GLib.idle_add(self._place_idle)

    def _place_idle(self):
        self._pending_place_id = None
        if self.get_realized():
            self._place_window()
        return False

    def _place_window(self):
        layout = self._layout or "dashboard"
        geometry, workarea = self._monitor_info()
        if self.home_mode:
            self.move(int(geometry[0]), int(geometry[1]))
            self.resize(int(geometry[2]), int(geometry[3]))
            return
        # Use the intended size for this layout: resize() is asynchronous, so
        # get_size() may still report the previous layout's dimensions here.
        width, height = self._layout_spec(layout)[:2]
        saved = self.app.store.get("positions.%s" % layout)
        if isinstance(saved, dict) and "dx" in saved and "dy" in saved:
            try:
                x = geometry[0] + int(saved["dx"])
                y = geometry[1] + int(saved["dy"])
            except (TypeError, ValueError):
                saved = None
        if not isinstance(saved, dict) or "dx" not in saved:
            if layout == "dashboard":
                x = workarea[0] + (workarea[2] - width) // 2
                y = workarea[1] + (workarea[3] - height) // 2
            else:
                x = workarea[0] + workarea[2] - width - 24
                y = workarea[1] + 24
        x = max(workarea[0] - width + 120, min(x, workarea[0] + workarea[2] - 120))
        y = max(workarea[1], min(y, workarea[1] + workarea[3] - 80))
        self.move(int(x), int(y))

    def _on_screen_changed(self, *_args):
        if self._screen_rebuild_id is not None:
            return
        self._screen_rebuild_id = GLib.idle_add(self._screen_rebuild_idle)

    def _screen_rebuild_idle(self):
        self._screen_rebuild_id = None
        if self.get_visible():
            self.rebuild_view()
        return False

    # -- show / hide --------------------------------------------------------
    def show_dashboard(self):
        if self.view is None:
            self.rebuild_view()
        self.show()
        if not self.home_mode:
            self.deiconify()
            self.present()
        self._schedule_place()
        self.update_status()

    def hide_to_tray(self):
        self.hide()

    def _on_delete_event(self, *_args):
        if self.app.tray is not None and self.app.tray.active:
            self.hide_to_tray()
            return True
        return False

    def _on_key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide_to_tray()
            return True
        return False

    # -- dragging -----------------------------------------------------------
    def begin_drag(self, x_root, y_root):
        if self.is_dragging or self.home_mode:
            return
        x, y = self.get_position()
        self._drag_window_pos = (x, y)
        self._drag_start = (x_root, y_root)
        self.is_dragging = True

    def drag_to(self, x_root, y_root):
        if not self.is_dragging:
            return
        nx = int(self._drag_window_pos[0] + (x_root - self._drag_start[0]))
        ny = int(self._drag_window_pos[1] + (y_root - self._drag_start[1]))
        self.move(nx, ny)

    def end_drag(self):
        if not self.is_dragging or self.home_mode:
            self.is_dragging = False
            return
        self.is_dragging = False
        layout = self._layout or "dashboard"
        x, y = self.get_position()
        width, height = self.get_size()
        geometry, _work = self._monitor_info()
        display = self.get_display() or Gdk.Display.get_default()
        if display is not None:
            try:
                monitor = display.get_monitor_at_point(int(x + width / 2), int(y + height / 2))
                if monitor is not None:
                    g = monitor.get_geometry()
                    geometry = (g.x, g.y, g.width, g.height)
            except Exception:  # noqa: BLE001
                pass
        self.app.store.set("positions.%s" % layout, {"dx": int(x - geometry[0]), "dy": int(y - geometry[1])})

    # -- context menu -------------------------------------------------------
    def popup_main_menu(self, event):
        app = self.app
        menu = Gtk.Menu()
        menu.get_style_context().add_class("manzar-menu")

        layouts = Gtk.MenuItem(label="Layout")
        submenu = Gtk.Menu()
        group = None
        current = app.store.get("layout", "dashboard")
        for key, label in (
            ("dashboard", "Full dashboard"),
            ("panorama", "Panorama (570 × 232)"),
            ("portrait", "Portrait (348 × 420)"),
            ("compact", "Compact (320 × 150)"),
        ):
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = group or item
            item.set_active(key == current)
            item.connect("activate", lambda _item, k=key: app.set_layout(k))
            submenu.append(item)
        layouts.set_submenu(submenu)
        menu.append(layouts)

        settings = Gtk.MenuItem(label="Settings and widgets…")
        settings.connect("activate", lambda *_: app.open_settings("widgets"))
        menu.append(settings)

        refresh = Gtk.MenuItem(label="Refresh data")
        refresh.connect("activate", lambda *_: app.refresh_data())
        menu.append(refresh)

        home = Gtk.CheckMenuItem(label="Home screen mode (replace wallpaper)")
        home.set_active(bool(app.store.get("home_screen", False)))
        home.connect("toggled", lambda item: app.store.set("home_screen", bool(item.get_active())))
        menu.append(home)

        keep = Gtk.CheckMenuItem(label="Always on top")
        keep.set_active(bool(app.store.get("always_on_top", False)))
        keep.set_sensitive(not self.home_mode)
        keep.connect("toggled", lambda item: app.store.set("always_on_top", bool(item.get_active())))
        menu.append(keep)

        menu.append(Gtk.SeparatorMenuItem())

        hide = Gtk.MenuItem(label="Hide (Esc)")
        hide.connect("activate", lambda *_: app.hide_dashboard())
        menu.append(hide)

        quit_item = Gtk.MenuItem(label="Quit Manzar")
        quit_item.connect("activate", lambda *_: app.quit_app())
        menu.append(quit_item)

        menu.show_all()
        menu.attach_to_widget(self, None)
        self._popup_menu = menu

        def on_deactivate(_menu):
            def destroy():
                try:
                    menu.destroy()
                except Exception:  # noqa: BLE001
                    pass
                if self._popup_menu is menu:
                    self._popup_menu = None
                return False

            GLib.idle_add(destroy)

        menu.connect("deactivate", on_deactivate)
        menu.popup_at_pointer(event)

    # -- ticking and status -------------------------------------------------
    def _tick(self):
        if self.view is not None:
            self.view.tick()
        return True

    def update_status(self, *_args):
        setter = getattr(self.view, "set_status", None)
        if setter is None:
            return
        data = self.app.prayer.data
        tz = self.app.store.get("location.timezone")
        info = None
        try:
            info = next_prayer(data, tz)
        except Exception:  # noqa: BLE001
            info = None
        if info is not None:
            text = "Next: %s in %s" % (info["name"], format_remaining(info.get("remaining", 0)))
        elif data and data.get("timings"):
            text = "Today's prayers complete"
        elif self.app.prayer.error:
            text = "Prayer times unavailable"
        else:
            text = "Preparing your day…"
        setter(text)

    def shutdown(self):
        if self._tick_id is not None:
            GLib.source_remove(self._tick_id)
            self._tick_id = None
        if self._pending_place_id is not None:
            GLib.source_remove(self._pending_place_id)
            self._pending_place_id = None
        if self._screen_rebuild_id is not None:
            GLib.source_remove(self._screen_rebuild_id)
            self._screen_rebuild_id = None
        if self.view is not None:
            cleanup = getattr(self.view, "cleanup", None)
            if cleanup is not None:
                try:
                    cleanup()
                except Exception:  # noqa: BLE001
                    pass
        if self._popup_menu is not None:
            try:
                self._popup_menu.destroy()
            except Exception:  # noqa: BLE001
                pass
            self._popup_menu = None


class ManzarApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.store = None
        self.window = None
        self.tray = None
        self.settings_dialog = None
        self.media = None
        self.weather = None
        self.prayer = None
        self.mail = None
        self.screentime = None
        self.sites = None
        self.usage = None
        self.css_provider = None
        self._quitting = False

    # -- startup ------------------------------------------------------------
    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        GLib.set_prgname("manzar")
        icon_root = APP_DIR / "assets" / "icons"
        if icon_root.is_dir():
            theme = Gtk.IconTheme.get_default()
            if theme is not None:
                theme.append_search_path(str(icon_root))
        Gtk.Window.set_default_icon_name("manzar")

        self.store = config.SettingsStore()
        self.store.connect("changed", self._on_setting_changed)

        self.media = MediaService()
        self.weather = WeatherService(self.store)
        self.prayer = PrayerService(self.store)
        self.mail = MailService(self.store)
        self.screentime = ScreenTimeService(self.store)
        self.sites = SitesService(self.store)

        self.reload_css()

        from .tray import Tray

        self.tray = Tray(self)
        try:
            for signum in (signal.SIGINT, signal.SIGTERM):
                GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signum, self._signal_quit)
        except Exception:  # noqa: BLE001
            pass

    def _signal_quit(self, *_args):
        GLib.idle_add(self.quit_app)
        return False

    # -- command line / activation ------------------------------------------
    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        ns = parse_cli(args)
        if self.window is None:
            self.window = MainWindow(self)
        if ns.layout and self.store.get("layout") != ns.layout:
            self.store.set("layout", ns.layout)
        if ns.home:
            if self.store.get("layout", "dashboard") != "dashboard":
                self.store.set("layout", "dashboard")
            self.store.set("home_screen", True)
        if ns.window:
            self.store.set("home_screen", False)
        if ns.hide:
            self.window.hide_to_tray()
        else:
            self.window.show_dashboard()
        if ns.settings:
            self.open_settings(ns.tab)
        if self.tray is not None:
            self.tray.update()
        return 0

    # -- settings reactions -------------------------------------------------
    def _on_setting_changed(self, store, key):
        if key in ("theme", "colors", "opacity"):
            self.reload_css()
        elif key == "widgets":
            if self.window is not None:
                self.window.rebuild_view()
        elif key == "layout":
            layout = self.store.get("layout", "dashboard")
            if layout in MINI_LAYOUTS and self.store.get("home_screen"):
                # Mini layouts float on the desktop, so leave home-screen mode.
                if self.store.set("home_screen", False):
                    return
            if self.window is not None:
                self.window.rebuild_view()
            if self.tray is not None:
                self.tray.update()
        elif key == "home_screen":
            if self.store.get("home_screen") and self.store.get("layout", "dashboard") != "dashboard":
                if self.store.set("layout", "dashboard"):
                    return
            if self.window is not None:
                self.window.rebuild_view()
            if self.tray is not None:
                self.tray.update()
        elif key == "always_on_top":
            if self.window is not None and not self.window.home_mode:
                self.window.set_keep_above(bool(store.get("always_on_top", False)))
        elif key == "start_with_login":
            config.apply_autostart(bool(store.get("start_with_login", False)))
        elif key == "display":
            if self.window is not None:
                self.window.rebuild_view()

    def reload_css(self):
        css = build_css(self.store.data)
        if self.css_provider is None:
            self.css_provider = Gtk.CssProvider()
            screen = Gdk.Screen.get_default()
            if screen is not None:
                Gtk.StyleContext.add_provider_for_screen(
                    screen, self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
                )
        try:
            self.css_provider.load_from_data(css.encode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            print("Manzar: CSS error: %s" % exc)
        try:
            gtk_settings = Gtk.Settings.get_default()
            if gtk_settings is not None:
                gtk_settings.set_property("gtk-application-prefer-dark-theme", self.store.get("theme", "dark") == "dark")
        except Exception:  # noqa: BLE001
            pass
        if self.window is not None:
            redraw_tree(self.window)
        if self.settings_dialog is not None:
            redraw_tree(self.settings_dialog)
            sync = getattr(self.settings_dialog, "_sync_color_buttons", None)
            if sync is not None:
                sync()

    # -- drawing helpers ----------------------------------------------------
    def fg_alpha(self):
        try:
            raw = self.store.get("opacity.foreground", 100)
            value = 100.0 if raw is None else float(raw)
        except (TypeError, ValueError):
            value = 100.0
        return clamp(value / 100.0, 0.1, 1.0)

    def rgba(self, key, fg=False):
        pal = palette_for(self.store.data)
        color = pal.get(key) or pal["ink"]
        return rgba_tuple(color, self.fg_alpha() if fg else 1.0)

    # -- actions ------------------------------------------------------------
    def set_layout(self, layout):
        if layout in LAYOUT_CHOICES and self.store.get("layout") != layout:
            self.store.set("layout", layout)

    def show_dashboard(self):
        if self.window is None:
            return
        self.window.show_dashboard()
        if self.tray is not None:
            self.tray.update()

    def hide_dashboard(self):
        if self.window is not None:
            self.window.hide_to_tray()
        if self.tray is not None:
            self.tray.update()

    def toggle_dashboard(self):
        if self.window is not None and self.window.get_visible():
            self.hide_dashboard()
        else:
            self.show_dashboard()

    def refresh_data(self):
        for service in (self.weather, self.prayer, self.sites, self.mail):
            try:
                if service in (self.weather, self.prayer):
                    service.refresh(force=True)
                else:
                    service.refresh()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.screentime.save()
        except Exception:  # noqa: BLE001
            pass

    def open_settings(self, tab=None):
        if self.settings_dialog is None:
            from .dialogs.settings import SettingsDialog

            self.settings_dialog = SettingsDialog(self)
        self.settings_dialog.show_tab(tab)

    def pick_card_color(self, card_id):
        store = self.store
        pal = palette_for(store.data)
        current = resolved_colors(store.data).get(card_id)
        if not current:
            current = pal["clock_top"] if card_id == "clock" else pal["card"]
        dialog = Gtk.ColorChooserDialog("Choose a color", self.window)
        dialog.get_style_context().add_class("settings-window")
        dialog.set_modal(True)
        dialog.set_use_alpha(False)
        rgba = Gdk.RGBA()
        if rgba.parse(current):
            dialog.set_rgba(rgba)
        dialog.add_button("Use theme default", 1)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Apply color", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            chosen = dialog.get_rgba()
            color = rgb_to_hex((chosen.red * 255.0, chosen.green * 255.0, chosen.blue * 255.0))
            store.set("colors.%s" % card_id, color)
        elif response == 1:
            store.set("colors.%s" % card_id, None)
        dialog.destroy()

    def quit_app(self):
        if self._quitting:
            return False
        self._quitting = True
        try:
            self.store.save()
        except Exception:  # noqa: BLE001
            pass
        self.quit()
        return False

    # -- shutdown -----------------------------------------------------------
    def do_shutdown(self):
        if self.settings_dialog is not None:
            try:
                self.settings_dialog.destroy()
            except Exception:  # noqa: BLE001
                pass
            self.settings_dialog = None
        if self.window is not None:
            try:
                self.window.shutdown()
            except Exception:  # noqa: BLE001
                pass
            self.window = None
        for service in (self.screentime, self.sites, self.mail, self.media, self.weather, self.prayer):
            shutdown = getattr(service, "shutdown", None)
            if shutdown is not None:
                try:
                    shutdown()
                except Exception:  # noqa: BLE001
                    pass
        if self.css_provider is not None:
            try:
                Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), self.css_provider)
            except Exception:  # noqa: BLE001
                pass
            self.css_provider = None
        Gtk.Application.do_shutdown(self)


def run(argv=None):
    import sys

    app = ManzarApp()
    return app.run(sys.argv if argv is None else argv)


if __name__ == "__main__":
    raise SystemExit(run())
