"""Dialog for adding a custom website shortcut to the Top websites card."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..services.sites import add_custom_site, clean_custom_sites  # noqa: E402


def _label(text="", css=None, wrap=False, max_chars=-1):
    label = Gtk.Label(label=text)
    label.set_xalign(0.0)
    if css:
        for name in css.split():
            label.get_style_context().add_class(name)
    if wrap:
        label.set_line_wrap(True)
        label.set_line_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
    if max_chars > 0:
        label.set_max_width_chars(max_chars)
    return label


class AddSiteDialog(Gtk.Dialog):
    """Small form: optional name plus website address."""

    def __init__(self, app, parent=None):
        super().__init__(title="Add custom website")
        self.app = app
        self.set_modal(True)
        self.set_default_size(460, -1)
        self.set_resizable(False)
        home_mode = bool(parent is not None and getattr(parent, "home_mode", False))
        if parent is not None and not home_mode:
            try:
                self.set_transient_for(parent)
            except Exception:  # noqa: BLE001
                pass
        self.set_position(
            Gtk.WindowPosition.CENTER if home_mode else Gtk.WindowPosition.CENTER_ON_PARENT
        )
        self.get_style_context().add_class("settings-window")
        self.connect("response", self._on_response)

        content = self.get_content_area()
        content.set_spacing(0)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        body.set_margin_top(18)
        body.set_margin_bottom(8)
        body.set_margin_start(22)
        body.set_margin_end(22)
        body.pack_start(_label("Add a custom website", "settings-title"), False, False, 0)
        body.pack_start(
            _label(
                "Custom websites appear first in the Top websites card; clicking one opens it in your browser.",
                "settings-sub",
                wrap=True,
                max_chars=62,
            ),
            False,
            False,
            0,
        )

        existing = clean_custom_sites(app.store.get("custom_sites", []))
        if existing:
            body.pack_start(
                _label(
                    "Your websites: %s" % ", ".join(item["name"] for item in existing),
                    "settings-sub",
                    wrap=True,
                    max_chars=62,
                ),
                False,
                False,
                0,
            )

        body.pack_start(_label("Name (optional)", "row-title"), False, False, 4)
        self.name_entry = Gtk.Entry()
        self.name_entry.set_placeholder_text("e.g. YouTube")
        self.name_entry.set_activates_default(True)
        body.pack_start(self.name_entry, False, False, 0)

        body.pack_start(_label("Website address", "row-title"), False, False, 4)
        self.url_entry = Gtk.Entry()
        self.url_entry.set_placeholder_text("e.g. youtube.com")
        self.url_entry.set_activates_default(True)
        body.pack_start(self.url_entry, False, False, 0)

        self.status = _label("", "settings-sub", wrap=True, max_chars=62)
        body.pack_start(self.status, False, False, 0)
        content.pack_start(body, True, True, 0)

        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        add_btn = self.add_button("Add website", Gtk.ResponseType.OK)
        add_btn.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)

        self.show_all()
        self.url_entry.grab_focus()

    def _on_response(self, _dialog, response):
        if response == Gtk.ResponseType.OK:
            existing = self.app.store.get("custom_sites", [])
            updated, added, error = add_custom_site(
                existing, self.name_entry.get_text(), self.url_entry.get_text()
            )
            if error:
                self.status.set_text(error)
                if not self.url_entry.get_text().strip():
                    self.url_entry.grab_focus()
                else:
                    self.url_entry.select_region(0, -1)
                return
            self.app.store.set("custom_sites", updated)
            if added:
                self.status.set_text("Added %s." % added["name"])
            self.destroy()
            return
        self.destroy()
