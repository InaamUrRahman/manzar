"""Priority inbox card (IMAP)."""
from __future__ import annotations

import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..util import now_in
from .base import ManzarCard, make_button, make_icon_button, make_label


class MailCard(ManzarCard):
    def __init__(self, app):
        super().__init__(app, "mail", title="Mail", tag="Priority", tag_class="tag-blue")
        self.subtitle = make_label("Flagged or high-priority unread", "t-note", ellipsize=3)
        self.subtitle.set_margin_top(2)
        self.box.pack_start(self.subtitle, False, False, 0)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.content.set_margin_top(10)
        self.box.pack_start(self.content, True, True, 0)
        self.bind(app.mail, "changed", self._on_mail_changed)
        self.rebuild()

    def _on_mail_changed(self, *_args):
        self.rebuild()

    def _clear(self):
        for child in self.content.get_children():
            child.destroy()

    def _add_centered(self, title, text, button_label=None, button_class="btn-view", button_action=None):
        spacer_top = Gtk.Box()
        spacer_top.set_vexpand(True)
        self.content.pack_start(spacer_top, True, True, 0)
        title_label = make_label(title, "t-empty-title", wrap=True)
        self.content.pack_start(title_label, False, False, 0)
        if text:
            text_label = make_label(text, "t-empty-text", wrap=True)
            text_label.set_margin_top(2)
            self.content.pack_start(text_label, False, False, 0)
        spacer_bottom = Gtk.Box()
        spacer_bottom.set_vexpand(True)
        self.content.pack_start(spacer_bottom, True, True, 0)
        if button_label:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            button = make_button(button_label, button_class, button_action)
            row.pack_start(button, False, False, 0)
            self.content.pack_start(row, False, False, 0)

    def _open_settings(self):
        self.app.open_settings("integrations")

    def _footer(self, text):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.set_margin_top(2)
        label = make_label(text, "t-note", ellipsize=3)
        row.pack_start(label, True, True, 0)
        refresh = make_icon_button("view-refresh-symbolic", "btn-round", "Check mail now", 26, self.app.mail.refresh)
        row.pack_end(refresh, False, False, 0)
        self.content.pack_end(row, False, False, 0)

    def rebuild(self):
        self._clear()
        service = self.app.mail
        status = service.status
        if status == "disabled":
            self._add_centered(
                "Connect your email account",
                "Only message headers are requested.",
                "Connect email", "btn-view", self._open_settings,
            )
        elif status == "unconfigured":
            self._add_centered(
                "Finish email setup",
                service.error or "Add your IMAP server and app password in Settings.",
                "Open settings", "btn-soft", self._open_settings,
            )
        elif status == "connecting":
            spinner = Gtk.Spinner()
            spinner.start()
            spinner.set_halign(Gtk.Align.CENTER)
            self.content.pack_start(Gtk.Box(vexpand=True), True, True, 0)
            self.content.pack_start(spinner, False, False, 0)
            label = make_label("Checking your inbox…", "t-empty-text", xalign=0.5, halign=Gtk.Align.CENTER)
            label.set_margin_top(6)
            self.content.pack_start(label, False, False, 0)
            self.content.pack_start(Gtk.Box(vexpand=True), True, True, 0)
        elif status == "error":
            self._add_centered(
                "Couldn't check mail",
                service.error or "The mail server could not be reached.",
                "Retry", "btn-soft", service.refresh,
            )
            tz = self.app.store.get("location.timezone")
            if service.last_checked:
                stamp = time.strftime("%H:%M", time.localtime(service.last_checked))
                self._footer("Last checked %s" % stamp)
        elif status == "ok":
            messages = service.messages
            if not messages:
                self._add_centered(
                    "No priority messages",
                    "Flagged or high-priority unread mail will appear here.",
                )
            else:
                for message in messages[:3]:
                    self.content.pack_start(self._message_row(message), False, False, 0)
            tz = self.app.store.get("location.timezone")
            if service.last_checked:
                stamp = now_in(tz)
                from datetime import datetime as _dt

                stamp = _dt.fromtimestamp(service.last_checked, stamp.tzinfo)
                self._footer("Checked %s" % stamp.strftime("%H:%M"))
            else:
                self._footer("Waiting for messages")
        self.content.show_all()

    def _message_row(self, message):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon_name = "mail-mark-important-symbolic" if message.get("flagged") else "mail-unread-symbolic"
        icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
        icon.set_pixel_size(15)
        icon.set_valign(Gtk.Align.START)
        icon.set_margin_top(1)
        icon.get_style_context().add_class("amber" if message.get("flagged") else "blue")
        row.pack_start(icon, False, False, 0)
        text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_col.set_hexpand(True)
        sender = make_label(message.get("sender") or "Unknown sender", "t-mail-sender", ellipsize=3, max_width_chars=26)
        subject = make_label(message.get("subject") or "(no subject)", "t-mail-subject", ellipsize=3, max_width_chars=30)
        text_col.pack_start(sender, False, False, 0)
        text_col.pack_start(subject, False, False, 0)
        tooltip = "%s\n%s" % (message.get("sender") or "", message.get("subject") or "")
        row.set_tooltip_text(tooltip.strip())
        row.pack_start(text_col, True, True, 0)
        return row
