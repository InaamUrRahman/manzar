"""Top websites card: custom shortcuts plus today's browser history.

Custom websites are managed in Settings → Widgets (or with the + button /
right-click menu on the card). History is read locally from Firefox and
Chromium-family profiles. Clicking a row opens the site in the default browser.
"""
from __future__ import annotations

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..services.apps import open_url  # noqa: E402
from ..services.sites import clean_custom_sites, display_host  # noqa: E402
from .base import ManzarCard, make_label  # noqa: E402

BADGE_CLASSES = ["badge-0", "badge-1", "badge-2", "badge-3"]


class TopSitesCard(ManzarCard):
    def __init__(self, app, compact=False):
        super().__init__(app, "topsites", title="Top websites", tag="Today", tag_class="tag-blue")
        self.compact = bool(compact)
        self.limit = 4 if self.compact else 5
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.body.set_margin_top(8)
        self.box.pack_start(self.body, True, True, 0)
        self.hint = make_label("Click a site to open it", "t-card-hint", ellipsize=3)
        self.box.pack_end(self.hint, False, False, 0)

        self.add_header_action(
            "list-add-symbolic",
            "Add a custom website",
            lambda: self._open_add_dialog(),
        )
        self.bind(app.sites, "updated", self.rebuild)
        self.bind(app.store, "changed", self._on_store_changed)
        self.rebuild()

    # -- actions ------------------------------------------------------------
    def _open(self, site):
        if not open_url(site.get("url", ""), self.app.window):
            self.hint.set_text("Could not open the website")

    def _open_add_dialog(self):
        from ..dialogs.addsite import AddSiteDialog

        dialog = AddSiteDialog(self.app, self.app.window)
        dialog.run()
        dialog.destroy()

    def extend_card_menu(self, menu):
        menu.append(Gtk.SeparatorMenuItem())
        add_item = Gtk.MenuItem(label="Add website…")
        add_item.connect("activate", lambda *_: self._open_add_dialog())
        menu.append(add_item)
        manage = Gtk.MenuItem(label="Manage websites…")
        manage.connect("activate", lambda *_: self.app.open_settings("widgets"))
        menu.append(manage)

    def _on_store_changed(self, _store, key):
        if key == "custom_sites":
            self.rebuild()

    # -- data ---------------------------------------------------------------
    def _entries(self):
        custom = []
        for item in clean_custom_sites(self.app.store.get("custom_sites", [])):
            entry = dict(item)
            entry["custom"] = True
            entry["host"] = display_host(entry.get("url", ""))
            entry["visits"] = 0
            entry["title"] = entry.get("name") or entry["host"] or entry.get("url")
            custom.append(entry)
        custom = custom[: self.limit]
        custom_hosts = {entry["host"] for entry in custom if entry.get("host")}
        entries = list(custom)
        for site in self.app.sites.sites or []:
            if len(entries) >= self.limit:
                break
            url = site.get("url") or ""
            if not url:
                continue
            host = display_host(url)
            if host in custom_hosts:
                continue
            entry = dict(site)
            entry["custom"] = False
            entry["host"] = host or site.get("host") or ""
            entries.append(entry)
        return entries[: self.limit]

    def _clear(self):
        for child in self.body.get_children():
            child.destroy()

    # -- rendering ----------------------------------------------------------
    def rebuild(self, *_args):
        self._clear()
        entries = self._entries()
        if not entries:
            empty = make_label("No websites yet", "t-site-empty", xalign=0.5,
                               halign=Gtk.Align.CENTER, ellipsize=3)
            empty.set_margin_top(12)
            self.body.pack_start(empty, False, False, 0)
            self.hint.set_text("Use + to add your daily sites")
            self.body.show_all()
            return
        has_custom = any(entry.get("custom") for entry in entries)
        if has_custom:
            self.hint.set_text("Click to open · + adds websites")
        else:
            self.hint.set_text("Click a site to open it")
        for index, site in enumerate(entries):
            url = str(site.get("url") or "")
            host = str(site.get("host") or display_host(url))
            title_text = str(site.get("title") or host or url)
            is_custom = bool(site.get("custom"))
            visits = int(site.get("visits") or 0)
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_can_focus(False)
            button.get_style_context().add_class("site-row")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)

            badge = Gtk.Label(label=(host or title_text or "?").strip()[:1].upper() or "?")
            badge.get_style_context().add_class("site-badge")
            badge.get_style_context().add_class(BADGE_CLASSES[index % len(BADGE_CLASSES)])
            badge.set_size_request(26, 26)
            badge.set_halign(Gtk.Align.CENTER)
            badge.set_valign(Gtk.Align.CENTER)
            row.pack_start(badge, False, False, 0)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text_col.set_hexpand(True)
            text_col.set_valign(Gtk.Align.CENTER)
            title_label = make_label(title_text, "t-site-title", ellipsize=3)
            title_label.set_halign(Gtk.Align.START)
            host_label = make_label(host or title_text, "t-site-host", ellipsize=3)
            host_label.set_halign(Gtk.Align.START)
            text_col.pack_start(title_label, False, False, 0)
            text_col.pack_start(host_label, False, False, 0)
            row.pack_start(text_col, True, True, 0)

            if is_custom:
                visits_label = make_label("↗", "t-site-pin", xalign=1.0)
                tooltip = "Custom website\n%s\nClick to open" % url
            else:
                visits_label = make_label("%d×" % visits, "t-site-visits", xalign=1.0)
                tooltip = "%s\n%s\nVisited %d %s today" % (
                    title_text, url, visits, "time" if visits == 1 else "times"
                )
            visits_label.set_valign(Gtk.Align.CENTER)
            visits_label.set_size_request(34, -1)
            row.pack_end(visits_label, False, False, 0)

            button.add(row)
            button.set_tooltip_text(tooltip)
            button.connect("clicked", lambda _button, item=dict(site): self._open(item))
            self.body.pack_start(button, False, False, 0)
        self.body.show_all()
