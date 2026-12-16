"""Dashboard composition (header, columns and cards)."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .widgets.base import make_icon_button, make_label
from .widgets.clock import ClockCard
from .widgets.common import Logo
from .widgets.dayprogress import DayProgressCard
from .widgets.focus import FocusCard
from .widgets.mail import MailCard
from .widgets.media import MediaCard
from .widgets.mini import MINI_SIZES, MiniView  # noqa: F401
from .widgets.screentime import ScreenTimeCard
from .widgets.topapps import TopAppsCard
from .widgets.topsites import TopSitesCard

LEFT_WIDTH = 350
RIGHT_WIDTH = 370
COLUMN_SPACING = 18
MINI_LAYOUTS = ("panorama", "portrait", "compact")


def compute_dashboard_spec(workarea):
    """Return (width, height, compact) for the full dashboard in a work area."""
    width = min(1680, max(640, workarea[2] - 24))
    height = min(945, max(560, workarea[3] - 24))
    compact = height < 880 or width < 1500
    return width, height, compact


def home_insets(geometry, workarea):
    """Margins (top, bottom, left, right) of the work area inside a monitor."""
    gx, gy, gw, gh = geometry
    wx, wy, ww, wh = workarea
    return (
        max(0, wy - gy),
        max(0, gh - (wy - gy) - wh),
        max(0, wx - gx),
        max(0, gw - (wx - gx) - ww),
    )

# card id -> (normal height, compact height)
CARD_HEIGHTS = {
    "media": (236, 206),
    "screentime": (270, 236),
    "mail": (300, 258),
    "clock": (596, 520),
    "focus": (184, 160),
    "topapps": (330, 282),
    "topsites": (262, 226),
    "dayprogress": (184, 158),
}


def redraw_tree(widget):
    widget.queue_draw()
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            redraw_tree(child)


class DashboardView(Gtk.Box):
    def __init__(self, app, compact=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.app = app
        self.compact = compact
        self.cards = []
        self._last_status = None
        self.get_style_context().add_class("manzar-root")
        if compact:
            self.get_style_context().add_class("compact")

        self.header = self._build_header()
        self.box_header = self.header
        self.pack_start(self.header, False, False, 0)

        self.body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=COLUMN_SPACING)
        self.body.set_margin_top(10 if compact else 12)
        self.pack_start(self.body, True, True, 0)
        self._build_columns()
        self.tick()

    # -- header -------------------------------------------------------------
    def _build_header(self):
        header = Gtk.EventBox(visible_window=True)
        header.get_style_context().add_class("manzar-header")
        header.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK
                          | Gdk.EventMask.BUTTON_RELEASE_MASK)
        header.connect("button-press-event", self._on_header_press)
        header.connect("motion-notify-event", self._on_header_motion)
        header.connect("button-release-event", self._on_header_release)

        overlay = Gtk.Overlay()
        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        inner.set_size_request(-1, 36)

        brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        brand.set_valign(Gtk.Align.CENTER)
        brand.pack_start(Logo(self.app, 34), False, False, 0)
        brand.pack_start(make_label("Manzar.", "brand-title"), False, False, 0)
        inner.pack_start(brand, False, False, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        right.set_valign(Gtk.Align.CENTER)
        gear = make_icon_button("emblem-system-symbolic", "btn-icon-header", "Setup, widgets and appearance", 16,
                                lambda: self.app.open_settings("widgets"))
        minimize = make_icon_button("window-minimize-symbolic", "btn-icon-header", "Hide to tray (Esc)", 15,
                                    self.app.hide_dashboard)
        right.pack_start(gear, False, False, 0)
        right.pack_start(minimize, False, False, 0)
        inner.pack_end(right, False, False, 0)
        overlay.add(inner)

        self.status_label = make_label("", "t-status", xalign=0.5, halign=Gtk.Align.CENTER, ellipsize=3)
        self.status_label.set_valign(Gtk.Align.CENTER)
        overlay.add_overlay(self.status_label)
        header.add(overlay)
        return header

    def _on_header_press(self, _widget, event):
        if event.button == 3 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.app.window.popup_main_menu(event)
            return True
        if event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            if getattr(self.app.window, "home_mode", False):
                return False
            self.app.window.begin_drag(event.x_root, event.y_root)
            return True
        return False

    def _on_header_motion(self, _widget, event):
        if self.app.window.is_dragging:
            self.app.window.drag_to(event.x_root, event.y_root)
            return True
        return False

    def _on_header_release(self, _widget, _event):
        if self.app.window.is_dragging:
            self.app.window.end_drag()
            return True
        return False

    # -- cards --------------------------------------------------------------
    def _build_columns(self):
        widgets = dict(self.app.store.get("widgets", {}))
        compact = self.compact

        def height(card_id):
            normal, small = CARD_HEIGHTS[card_id]
            return small if compact else normal

        def add_card(column, card, expands=False):
            card.set_size_request(-1, height(card.card_id))
            card.set_vexpand(expands)
            card.set_valign(Gtk.Align.FILL)
            column.pack_start(card, True, True, 0)
            self.cards.append(card)

        # ----- left column -----
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=COLUMN_SPACING)
        left.set_size_request(LEFT_WIDTH, -1)
        if widgets.get("media"):
            add_card(left, MediaCard(self.app))
        if widgets.get("screentime"):
            add_card(left, ScreenTimeCard(self.app))
        if widgets.get("mail"):
            add_card(left, MailCard(self.app), expands=True)
        left_visible = bool(left.get_children())

        # ----- centre column -----
        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=COLUMN_SPACING)
        center.set_hexpand(True)
        add_card(center, ClockCard(self.app), expands=True)
        if widgets.get("focus"):
            add_card(center, FocusCard(self.app))

        # ----- right column -----
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=COLUMN_SPACING)
        right.set_size_request(RIGHT_WIDTH, -1)
        if widgets.get("topapps", True):
            add_card(right, TopAppsCard(self.app, compact=compact))
        if widgets.get("topsites", True):
            add_card(right, TopSitesCard(self.app, compact=compact))
        if widgets.get("dayprogress"):
            add_card(right, DayProgressCard(self.app), expands=True)
        right_visible = bool(right.get_children())

        if left_visible:
            self.body.pack_start(left, False, False, 0)
        self.body.pack_start(center, True, True, 0)
        if right_visible:
            self.body.pack_start(right, False, False, 0)

    # -- ticking and status -------------------------------------------------
    def after_show(self):
        """Re-apply per-card visibility after the window's show_all pass."""
        for card in self.cards:
            fix = getattr(card, "after_show", None)
            if fix is not None:
                fix()
        self.tick()

    def tick(self, now=None):
        for card in self.cards:
            card.tick(now)
        if self.app.window is not None:
            self.app.window.update_status()

    def cleanup(self):
        for card in self.cards:
            card.cleanup()

    def set_status(self, text):
        if text != self._last_status:
            self._last_status = text
            self.status_label.set_text(text)


class HomeView(Gtk.EventBox):
    """Opaque desktop-layer backdrop that replaces the wallpaper.

    Hosts the full dashboard centred inside the monitor work area so it stays
    clear of the Cinnamon panel. Empty backdrop areas open the main menu on
    right-click, just like the desktop.
    """

    def __init__(self, app):
        super().__init__(visible_window=True)
        self.app = app
        self.get_style_context().add_class("home-root")
        self.set_hexpand(True)
        self.set_vexpand(True)

        geometry, workarea = app.window._monitor_info()
        top, bottom, left, right = home_insets(geometry, workarea)
        width, height, compact = compute_dashboard_spec(workarea)
        self.dashboard = DashboardView(app, compact=compact)
        self.dashboard.set_hexpand(False)
        self.dashboard.set_vexpand(False)
        self.dashboard.set_halign(Gtk.Align.CENTER)
        self.dashboard.set_valign(Gtk.Align.CENTER)
        self.dashboard.set_size_request(width, height)
        self.cards = self.dashboard.cards

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)

        if top:
            spacer = Gtk.Box()
            spacer.set_size_request(-1, top)
            root.pack_start(spacer, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        row.set_hexpand(True)
        row.set_vexpand(True)
        if left:
            left_spacer = Gtk.Box()
            left_spacer.set_size_request(left, -1)
            row.pack_start(left_spacer, False, False, 0)
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        holder.set_hexpand(True)
        holder.set_vexpand(True)
        holder.set_halign(Gtk.Align.CENTER)
        holder.set_valign(Gtk.Align.CENTER)
        holder.pack_start(self.dashboard, False, False, 0)
        row.pack_start(holder, True, True, 0)
        if right:
            right_spacer = Gtk.Box()
            right_spacer.set_size_request(right, -1)
            row.pack_end(right_spacer, False, False, 0)
        root.pack_start(row, True, True, 0)

        if bottom:
            spacer = Gtk.Box()
            spacer.set_size_request(-1, bottom)
            root.pack_start(spacer, False, False, 0)

        self.add(root)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_backdrop_press)

    def _on_backdrop_press(self, _widget, event):
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3:
            self.app.window.popup_main_menu(event)
            return True
        return False

    # -- DashboardView-compatible surface ----------------------------------
    def after_show(self):
        self.dashboard.after_show()

    def tick(self, now=None):
        self.dashboard.tick(now)

    def cleanup(self):
        self.dashboard.cleanup()

    def set_status(self, text):
        self.dashboard.set_status(text)
