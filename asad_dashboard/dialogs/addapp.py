"""Dialog for pinning an installed application to the Top apps card."""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..services import apps  # noqa: E402
from ..widgets.topapps import app_icon_image  # noqa: E402


def _label(text="", css=None, wrap=False, max_chars=-1, ellipsize=None):
    label = Gtk.Label(label=text)
    label.set_xalign(0.0)
    if css:
        for name in css.split():
            label.get_style_context().add_class(name)
    if wrap:
        label.set_line_wrap(True)
        label.set_line_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
    if ellipsize is not None:
        label.set_ellipsize(ellipsize)
    if max_chars > 0:
        label.set_max_width_chars(max_chars)
    return label


class AddAppDialog(Gtk.Dialog):
    """Searchable picker for installed desktop applications."""

    def __init__(self, app, parent=None):
        super().__init__(title="Add app shortcut")
        self.app = app
        self._entries = []
        self._rows = []
        self._selected = None
        self._already = {
            str(item.get("desktop_id") or "").lower()
            for item in apps.clean_custom_apps(app.store.get("custom_apps", []))
            if item.get("desktop_id")
        }
        self._already_keys = {
            item.get("key") for item in apps.clean_custom_apps(app.store.get("custom_apps", []))
        }

        self.set_modal(True)
        self.set_default_size(500, 560)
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
        body.pack_start(_label("Pin a daily-use app", "settings-title"), False, False, 0)
        body.pack_start(
            _label(
                "Pinned apps appear first in the Top apps card. Clicking the row opens or focuses the app.",
                "settings-sub",
                wrap=True,
                max_chars=70,
            ),
            False,
            False,
            0,
        )

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search apps…")
        self.search.set_margin_top(4)
        self.search.connect("search-changed", self._on_search_changed)
        self.search.connect("activate", self._on_search_activate)
        body.pack_start(self.search, False, False, 0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_shadow_type(Gtk.ShadowType.NONE)
        scrolled.set_vexpand(True)
        scrolled.set_min_content_height(330)
        scrolled.get_style_context().add_class("settings-scroll")
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(False)
        self.listbox.connect("row-selected", self._on_row_selected)
        self.listbox.connect("row-activated", self._on_row_activated)
        scrolled.add(self.listbox)
        body.pack_start(scrolled, True, True, 0)

        self.status = _label("", "settings-sub", wrap=True, max_chars=70)
        body.pack_start(self.status, False, False, 0)
        content.pack_start(body, True, True, 0)

        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_btn = self.add_button("Add app", Gtk.ResponseType.OK)
        self.add_btn.get_style_context().add_class("suggested-action")
        self.add_btn.set_sensitive(False)
        self.set_default_response(Gtk.ResponseType.OK)

        self._all_entries = apps.list_applications()
        self._populate("")
        self.show_all()
        self.search.grab_focus()

    # -- list management ----------------------------------------------------
    def _is_already(self, entry):
        desktop_id = str(entry.get("desktop_id") or "").lower()
        if desktop_id and desktop_id in self._already:
            return True
        candidate = apps._stored_app_from_entry(entry)
        return candidate.get("key") in self._already_keys

    def _populate(self, query):
        for row in self._rows:
            self.listbox.remove(row)
        self._rows = []
        self._selected = None
        self._entries = []
        self.add_btn.set_sensitive(False)
        terms = [part for part in str(query or "").lower().split() if part]
        shown = 0
        for entry in self._all_entries:
            haystack = " ".join([
                str(entry.get("name") or ""),
                str(entry.get("desktop_id") or ""),
                str(entry.get("stem") or ""),
                str(entry.get("executable") or ""),
            ]).lower()
            if terms and not all(term in haystack for term in terms):
                continue
            row = Gtk.ListBoxRow()
            row.entry = entry
            row.already = self._is_already(entry)
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            box.set_margin_top(5)
            box.set_margin_bottom(5)
            box.set_margin_start(8)
            box.set_margin_end(8)
            box.pack_start(app_icon_image(entry.get("icon"), 24), False, False, 0)
            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text_col.set_hexpand(True)
            text_col.set_valign(Gtk.Align.CENTER)
            name_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            name_row.pack_start(_label(entry.get("name") or entry.get("desktop_id") or "App", "row-title",
                                       ellipsize=3), False, False, 0)
            if row.already:
                name_row.pack_start(_label("Added", "settings-sub"), False, False, 0)
            text_col.pack_start(name_row, False, False, 0)
            sub = entry.get("desktop_id") or entry.get("executable") or ""
            text_col.pack_start(_label(sub, "settings-sub", ellipsize=3), False, False, 0)
            box.pack_start(text_col, True, True, 0)
            row.add(box)
            self.listbox.add(row)
            self._rows.append(row)
            self._entries.append(entry)
            shown += 1
        self.listbox.show_all()
        if not shown:
            self.status.set_text("No apps matched your search.")
        elif not self.status.get_text().startswith("That app") and not self.status.get_text().startswith("Choose"):
            self.status.set_text(
                "%d app%s shown · select one and press Add app" % (shown, "" if shown == 1 else "s")
            )

    def _on_search_changed(self, entry):
        self.status.set_text("")
        self._populate(entry.get_text())

    def _on_row_selected(self, _listbox, row):
        if row is None:
            self._selected = None
            self.add_btn.set_sensitive(False)
            return
        self._selected = row
        if getattr(row, "already", False):
            self.add_btn.set_sensitive(False)
            self.status.set_text("This app is already pinned in your shortcuts.")
        else:
            self.add_btn.set_sensitive(True)
            self.status.set_text("")

    def _on_row_activated(self, _listbox, row):
        if row is None or getattr(row, "already", False):
            return
        self._selected = row
        self._add_selected()

    def _on_search_activate(self, _entry):
        visible = [row for row in self._rows if not getattr(row, "already", False)]
        if len(visible) == 1:
            self._selected = visible[0]
            self._add_selected()
        elif visible:
            self.listbox.select_row(visible[0])
            self.add_btn.grab_focus()

    def _add_selected(self):
        row = self._selected
        if row is None or getattr(row, "already", False):
            self.status.set_text("Choose an app from the list first." if row is None else "This app is already pinned in your shortcuts.")
            return False
        entry = getattr(row, "entry", None)
        items = self.app.store.get("custom_apps", [])
        updated, added, error = apps.add_custom_app(items, entry)
        if error:
            self.status.set_text(error)
            return False
        if self.app.store.set("custom_apps", updated):
            name = added.get("name") if added else "App"
            self.status.set_text("Added %s." % name)
        self.destroy()
        return True

    def _on_response(self, _dialog, response):
        if response == Gtk.ResponseType.OK:
            if self._add_selected():
                return
            return
        self.destroy()
