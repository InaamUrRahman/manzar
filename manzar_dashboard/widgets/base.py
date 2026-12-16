"""Card base class and small GTK construction helpers."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..theme import palette_for, resolved_colors  # noqa: E402
from ..util import rgb_to_hex  # noqa: E402


def add_classes(widget, *classes):
    context = widget.get_style_context()
    for name in classes:
        if name:
            context.add_class(name)
    return widget


def make_label(text="", css=None, xalign=0.0, yalign=0.5, ellipsize=None, wrap=False,
               max_width_chars=-1, selectable=False, halign=None, valign=None):
    label = Gtk.Label(label=text)
    label.set_xalign(xalign)
    label.set_yalign(yalign)
    if css:
        for name in css.split():
            label.get_style_context().add_class(name)
    if ellipsize is not None:
        label.set_ellipsize(ellipsize)
    if wrap:
        label.set_line_wrap(True)
        label.set_line_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
    if max_width_chars > 0:
        label.set_max_width_chars(max_width_chars)
    if selectable:
        label.set_selectable(True)
    if halign is not None:
        label.set_halign(halign)
    if valign is not None:
        label.set_valign(valign)
    return label


def make_icon_button(icon_name, css_class, tooltip=None, size=16, click=None):
    button = Gtk.Button()
    add_classes(button, "btn", css_class)
    image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
    image.set_pixel_size(size)
    button.add(image)
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.set_can_focus(False)
    if tooltip:
        button.set_tooltip_text(tooltip)
    if click is not None:
        button.connect("clicked", lambda *_: click())
    return button


def make_button(label, css_class, click=None, tooltip=None, small=False):
    button = Gtk.Button(label=label)
    add_classes(button, "btn", css_class)
    if small:
        button.get_style_context().add_class("btn-small")
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.set_can_focus(False)
    if tooltip:
        button.set_tooltip_text(tooltip)
    if click is not None:
        button.connect("clicked", lambda *_: click())
    return button


class ManzarCard(Gtk.EventBox):
    """Transparent event box wrapping a rounded card; handles right-click menus."""

    def __init__(self, app, card_id, title=None, tag=None, tag_class="tag-accent", spacing=0):
        super().__init__(visible_window=True)
        self.get_style_context().add_class("card-wrap")
        self.set_hexpand(True)
        self.app = app
        self.card_id = card_id
        self._bindings = []
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        self.box.set_hexpand(True)
        self.box.set_vexpand(True)
        self.box.get_style_context().add_class("card")
        if card_id == "clock":
            self.box.get_style_context().add_class("clock-card")
        else:
            self.box.get_style_context().add_class("card-%s" % card_id)
        self.add(self.box)
        self.title_label = None
        self.tag_label = None
        self.header = None
        if title is not None:
            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.header = header
            self.title_label = make_label(title, "t-card", xalign=0.0, ellipsize=3)
            header.pack_start(self.title_label, True, True, 0)
            if tag:
                self.tag_label = make_label(tag.upper(), "t-tag " + tag_class, xalign=1.0, yalign=0.0)
                self.tag_label.set_valign(Gtk.Align.START)
                self.tag_label.set_margin_top(2)
                header.pack_end(self.tag_label, False, False, 0)
            self.box.pack_start(header, False, False, 0)
        self.connect("button-press-event", self._on_button_press)

    def add_header_action(self, icon_name, tooltip, click, size=13):
        """Place a small round icon button in the card header, before the tag."""
        if self.header is None:
            return None
        button = make_icon_button(icon_name, "btn-icon-card", tooltip, size, click)
        self.header.pack_start(button, False, False, 0)
        return button

    # -- signal helpers -----------------------------------------------------
    def bind(self, obj, signal, handler):
        handler_id = obj.connect(signal, handler)
        self._bindings.append((obj, handler_id))
        return handler_id

    def cleanup(self):
        for obj, handler_id in self._bindings:
            try:
                obj.disconnect(handler_id)
            except Exception:  # noqa: BLE001
                pass
        self._bindings = []

    # -- context menu -------------------------------------------------------
    def _on_button_press(self, _widget, event):
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3:
            self._show_card_menu(event)
            return True
        return False

    def _show_card_menu(self, event):
        app = self.app
        menu = Gtk.Menu()
        item = Gtk.MenuItem(label="Change card color…")
        item.connect("activate", lambda *_: app.pick_card_color(self.card_id))
        menu.append(item)
        if app.store.get("colors.%s" % self.card_id):
            reset = Gtk.MenuItem(label="Use shared color")
            reset.connect("activate", lambda *_: app.store.set("colors.%s" % self.card_id, None))
            menu.append(reset)
        self.extend_card_menu(menu)
        menu.append(Gtk.SeparatorMenuItem())
        refresh = Gtk.MenuItem(label="Refresh data")
        refresh.connect("activate", lambda *_: app.refresh_data())
        menu.append(refresh)
        settings = Gtk.MenuItem(label="Settings and widgets…")
        settings.connect("activate", lambda *_: app.open_settings())
        menu.append(settings)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.connect("deactivate", lambda m: _deferred_destroy(m))
        menu.popup_at_pointer(event)

    def extend_card_menu(self, menu):
        """Hook for cards to append their own context menu items."""

    def tick(self, _now=None):
        """Called once per second while the view is visible."""


def _deferred_destroy(menu):
    from gi.repository import GLib

    def destroy():
        try:
            menu.destroy()
        except Exception:  # noqa: BLE001
            pass
        return False

    GLib.idle_add(destroy)
