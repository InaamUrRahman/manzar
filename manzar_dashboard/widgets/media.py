"""Media player card powered by MPRIS."""
from __future__ import annotations

import shutil

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .base import ManzarCard, make_icon_button, make_label
from .common import Artwork, rounded_pixbuf

ICON_SIZE = 16
ART_SIZE = 56


class MediaCard(ManzarCard):
    def __init__(self, app):
        super().__init__(app, "media", title="Media", tag="Player", tag_class="tag-green")
        self._art_loaded_for = None

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        body.set_margin_top(12)
        self.art = Artwork(app, ART_SIZE)
        text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        text_col.set_valign(Gtk.Align.CENTER)
        text_col.set_hexpand(True)
        self.title_lbl = make_label("Open a player to start", "t-media-title", ellipsize=3, max_width_chars=24)
        self.sub_lbl = make_label("Waiting for a playback session", "t-media-sub", ellipsize=3, max_width_chars=26)
        text_col.pack_start(self.title_lbl, False, False, 0)
        text_col.pack_start(self.sub_lbl, False, False, 0)
        body.pack_start(self.art, False, False, 0)
        body.pack_start(text_col, True, True, 0)
        self.box.pack_start(body, False, False, 0)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        self.box.pack_start(spacer, True, True, 0)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_margin_top(10)
        controls.set_margin_bottom(2)
        self.prev_btn = make_icon_button("media-skip-backward-symbolic", "btn-round", "Previous", ICON_SIZE * 2, app.media.previous_track)
        self.play_btn = make_icon_button("media-playback-start-symbolic", "btn-play", "Play or pause", ICON_SIZE * 2 + 2, app.media.play_pause)
        self.next_btn = make_icon_button("media-skip-forward-symbolic", "btn-round", "Next", ICON_SIZE * 2, app.media.next_track)
        controls.pack_start(self.prev_btn, False, False, 0)
        controls.pack_start(self.play_btn, False, False, 0)
        controls.pack_start(self.next_btn, False, False, 0)
        self.open_btn = None
        if shutil.which("spotify"):
            self.open_btn = Gtk.Button(label="Open Spotify")
            self.open_btn.get_style_context().add_class("btn")
            self.open_btn.get_style_context().add_class("btn-soft")
            self.open_btn.set_relief(Gtk.ReliefStyle.NONE)
            self.open_btn.set_can_focus(False)
            self.open_btn.connect("clicked", self._open_spotify)
            controls.pack_end(self.open_btn, False, False, 0)
        self.box.pack_start(controls, False, False, 0)

        self.bind(app.media, "changed", self._on_changed)
        self._update()

    def _open_spotify(self, *_args):
        import subprocess

        try:
            subprocess.Popen(["spotify"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    @staticmethod
    def _set_icon(button, icon_name, size):
        image = button.get_child()
        if isinstance(image, Gtk.Image):
            image.set_from_icon_name(icon_name, Gtk.IconSize.MENU)
            image.set_pixel_size(size)

    def _on_changed(self, *_args):
        self._update()

    def _update(self):
        service = self.app.media
        has_player = service.has_player
        title = service.friendly_name if has_player else "Media"
        if self.title_label is not None and self.title_label.get_text() != title:
            self.title_label.set_text(title)
        self.prev_btn.set_sensitive(has_player)
        self.next_btn.set_sensitive(has_player)
        self.play_btn.set_sensitive(has_player)
        if self.open_btn is not None:
            self.open_btn.set_visible(not has_player)
        if not has_player:
            self.title_lbl.set_text("Open a player to start")
            self.sub_lbl.set_text("Waiting for a playback session")
            self.title_lbl.set_tooltip_text(None)
            self.sub_lbl.set_tooltip_text(None)
            self._set_art(None)
            self._set_icon(self.play_btn, "media-playback-start-symbolic", ICON_SIZE * 2 + 2)
            return
        track = service.title or "Nothing playing"
        sub_parts = [part for part in (service.artist, service.album) if part]
        subtitle = " · ".join(sub_parts) if sub_parts else {
            "Playing": "Playing", "Paused": "Paused", "Stopped": "Stopped",
        }.get(service.status, service.status)
        self.title_lbl.set_text(track)
        self.sub_lbl.set_text(subtitle)
        self.title_lbl.set_tooltip_text(track)
        self.sub_lbl.set_tooltip_text(" · ".join(part for part in (service.artist, service.album) if part) or None)
        self._set_art(service.art_path)
        self._set_icon(
            self.play_btn,
            "media-playback-pause-symbolic" if service.is_playing else "media-playback-start-symbolic",
            ICON_SIZE * 2 + 2,
        )

    def after_show(self):
        self._update()

    def _set_art(self, path):
        if path == self._art_loaded_for:
            return
        self._art_loaded_for = path
        if path:
            pixbuf = rounded_pixbuf(path, ART_SIZE)
            if pixbuf is not None:
                self.art.set_pixbuf(pixbuf)
                return
        self.art.set_pixbuf(None)
