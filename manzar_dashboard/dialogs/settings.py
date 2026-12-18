"""Settings dialog with four tabs: Location & Azan, Widgets, Appearance, Integrations."""
from __future__ import annotations

import threading
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from ..config import (  # noqa: E402
    FOCUS_LIMITS, FOCUS_STEPS, WIDGET_KEYS, focus_minutes, set_focus_minutes,
)
from ..services import secrets  # noqa: E402
from ..services.apps import MAX_CUSTOM_APPS, clean_custom_apps, remove_custom_app  # noqa: E402
from ..services.location import describe_place, search_cities  # noqa: E402
from ..services.prayer import METHODS, SCHOOLS  # noqa: E402
from ..services.sites import (  # noqa: E402
    MAX_CUSTOM_SITES, add_custom_site, clean_custom_sites, display_host, remove_custom_site,
)
from ..theme import palette_for, resolved_colors  # noqa: E402
from ..util import rgb_to_hex  # noqa: E402
from ..widgets.topapps import app_icon_image  # noqa: E402

TABS = [
    ("location", "Location & Azan"),
    ("widgets", "Widgets"),
    ("appearance", "Appearance"),
    ("integrations", "Integrations"),
]

WIDGET_INFO = [
    ("weather", "Weather & forecast", "Current conditions and the seven-day outlook on the clock card."),
    ("prayer", "Azan times", "Daily prayer timetable from AlAdhan on the clock card."),
    ("focus", "Focus timer", "Adjustable focus sessions and breaks with desktop notifications."),
    ("dayprogress", "Day progress", "How much of today has passed in your city, with a reset countdown."),
    ("media", "Media controls", "Now playing information and playback buttons through MPRIS."),
    ("screentime", "Screen time", "Local active time and foreground app time, reset at midnight."),
    ("mail", "Priority mail", "Flagged or high-importance unread messages over IMAP."),
    ("topapps", "Top apps", "Today's most used applications with time spent. Click a row to open or focus that app."),
    ("topsites", "Top websites", "Today's most visited sites from local Firefox and Chrome history. Click to open."),
]

COLOR_ROWS = [
    ("shared", "Shared card color", "Used by every card without its own color."),
    ("clock", "Clock card", "Theme gradient by default."),
    ("media", "Media card", ""),
    ("screentime", "Screen time card", ""),
    ("mail", "Mail card", ""),
    ("focus", "Focus timer card", ""),
    ("topapps", "Top apps card", ""),
    ("topsites", "Top websites card", ""),
    ("dayprogress", "Day progress card", ""),
]


def _label(text="", css=None, xalign=0.0, wrap=False, selectable=False, max_chars=-1, ellipsize=None):
    label = Gtk.Label(label=text)
    label.set_xalign(xalign)
    if css:
        context = label.get_style_context()
        for name in css.split():
            context.add_class(name)
    if wrap:
        label.set_line_wrap(True)
        label.set_line_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
    if selectable:
        label.set_selectable(True)
    if ellipsize is not None:
        label.set_ellipsize(ellipsize)
    if max_chars > 0:
        label.set_max_width_chars(max_chars)
    return label


def _button(text, click, suggested=False, tooltip=None):
    button = Gtk.Button(label=text)
    button.set_relief(Gtk.ReliefStyle.NONE)
    button.set_can_focus(False)
    context = button.get_style_context()
    context.add_class("btn")
    context.add_class("suggested-action" if suggested else "btn-soft")
    if tooltip:
        button.set_tooltip_text(tooltip)
    button.connect("clicked", lambda *_: click())
    return button


def _switch(active, on_state_set=None):
    switch = Gtk.Switch()
    switch.set_active(bool(active))
    switch.set_valign(Gtk.Align.CENTER)
    if on_state_set is not None:
        switch.connect("state-set", on_state_set)
    return switch


class SettingsDialog(Gtk.Dialog):
    def __init__(self, app):
        super().__init__(title="Manzar Settings")
        self.app = app
        self._shown_all = False
        self._search_generation = 0
        self._city_rows = {}
        self._color_buttons = {}
        self._widget_switches = {}
        self._focus_value_labels = {}
        self._focus_buttons = {}
        self._closing = False

        self.set_default_size(860, 800)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_modal(False)
        self.set_destroy_with_parent(False)
        self.get_style_context().add_class("settings-window")
        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key_press)

        content = self.get_content_area()
        content.set_spacing(0)
        content.set_border_width(0)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header.set_margin_top(18)
        header.set_margin_bottom(10)
        header.set_margin_start(22)
        header.set_margin_end(22)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        titles.set_hexpand(True)
        titles.pack_start(_label("Manzar Settings", "settings-title"), False, False, 0)
        titles.pack_start(_label("Changes apply to your dashboard right away.", "settings-sub"), False, False, 0)
        header.pack_start(titles, True, True, 0)
        close_btn = _button("Close", self.hide, suggested=False)
        close_btn.set_valign(Gtk.Align.CENTER)
        header.pack_end(close_btn, False, False, 0)
        content.pack_start(header, False, False, 0)

        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.set_show_border(False)
        self.notebook.set_margin_bottom(14)
        content.pack_start(self.notebook, True, True, 0)

        self._tab_index = {}
        builders = {
            "location": self._build_location_page,
            "widgets": self._build_widgets_page,
            "appearance": self._build_appearance_page,
            "integrations": self._build_integrations_page,
        }
        for key, title in TABS:
            self._tab_index[key] = len(self._tab_index)
            page = builders[key]()
            self.notebook.append_page(self._scrolled(page), Gtk.Label(label=title))
        self.notebook.show_all()
        self.app.store.connect("changed", self._on_store_changed)
        self._refresh_custom_apps()
        self._refresh_custom_sites()

    def _on_store_changed(self, store, key):
        if key == "layout" and getattr(self, "layout_combo", None) is not None:
            wanted = store.get("layout", "dashboard") or "dashboard"
            if self.layout_combo.get_active_id() != wanted:
                self.layout_combo.handler_block(self._layout_handler)
                try:
                    self.layout_combo.set_active_id(wanted)
                finally:
                    self.layout_combo.handler_unblock(self._layout_handler)
        elif key == "home_screen" and getattr(self, "home_switch", None) is not None:
            wanted = bool(store.get("home_screen", False))
            if bool(self.home_switch.get_active()) != wanted:
                self.home_switch.handler_block(self._home_handler)
                try:
                    self.home_switch.set_active(wanted)
                finally:
                    self.home_switch.handler_unblock(self._home_handler)
        elif key == "custom_apps":
            self._refresh_custom_apps()
        elif key == "custom_sites":
            self._refresh_custom_sites()
        elif key == "focus":
            self._sync_focus_controls()

    # -- window behaviour ---------------------------------------------------
    def _on_delete(self, *_args):
        self.hide()
        return True

    def _on_key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def show_tab(self, tab=None):
        if tab:
            key = str(tab).strip().lower()
            aliases = {"appearance": "appearance", "theme": "appearance", "colors": "appearance",
                       "location": "location", "prayer": "location", "azan": "location",
                       "widgets": "widgets", "integrations": "integrations", "mail": "integrations",
                       "usage": "integrations"}
            key = aliases.get(key, key)
            if key in self._tab_index:
                self.notebook.set_current_page(self._tab_index[key])
        if not self._shown_all:
            self.show_all()
            self._shown_all = True
            self.result_scroll.set_visible(bool(self._city_rows))
            self._sync_color_buttons()
        self.deiconify()
        self.present()

    # -- common builders ----------------------------------------------------
    def _scrolled(self, box):
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.get_style_context().add_class("settings-scroll")
        scrolled.add(box)
        return scrolled

    @staticmethod
    def _page():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(14)
        box.set_margin_bottom(18)
        box.set_margin_start(24)
        box.set_margin_end(24)
        return box

    @staticmethod
    def _section(box, title, top=14):
        label = _label(title, "section-title")
        label.set_halign(Gtk.Align.START)
        label.set_margin_top(top)
        box.pack_start(label, False, False, 0)
        return label

    @staticmethod
    def _hint(box, text, top=0):
        label = _label(text, "settings-sub", wrap=True, max_chars=78)
        label.set_margin_top(top)
        box.pack_start(label, False, False, 0)
        return label

    @staticmethod
    def _control_row(title, hint, control):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        row.set_margin_top(4)
        text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_col.set_hexpand(True)
        text_col.pack_start(_label(title, "row-title"), False, False, 0)
        if hint:
            text_col.pack_start(_label(hint, "settings-sub", wrap=True, max_chars=56), False, False, 0)
        control.set_valign(Gtk.Align.CENTER)
        row.pack_start(text_col, True, True, 0)
        row.pack_end(control, False, False, 0)
        return row

    @staticmethod
    def _field_row(title, control, hint=None):
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        holder.set_margin_top(4)
        holder.pack_start(_label(title, "row-title"), False, False, 0)
        holder.pack_start(control, False, False, 0)
        if hint:
            holder.pack_start(_label(hint, "settings-sub", wrap=True, max_chars=78), False, False, 0)
        return holder

    # ======================================================================
    # Tab 1: Location & Azan
    # ======================================================================
    def _build_location_page(self):
        box = self._page()
        store = self.app.store

        self._section(box, "City", top=4)
        self.location_label = _label("", "location-current")
        box.pack_start(self.location_label, False, False, 0)
        self._hint(box, "The clock, weather, prayer times and day progress all follow this city.")

        search_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_row.set_margin_top(6)
        self.city_entry = Gtk.Entry()
        self.city_entry.set_placeholder_text("Search for a city, e.g. Lahore")
        self.city_entry.set_hexpand(True)
        self.city_entry.connect("activate", lambda *_: self._search_city())
        self.city_search_btn = _button("Search", self._search_city, suggested=True)
        self.city_search_btn.set_valign(Gtk.Align.CENTER)
        search_row.pack_start(self.city_entry, True, True, 0)
        search_row.pack_end(self.city_search_btn, False, False, 0)
        box.pack_start(search_row, False, False, 0)

        self.result_scroll = Gtk.ScrolledWindow()
        self.result_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.result_scroll.set_size_request(-1, 138)
        self.result_scroll.set_margin_top(6)
        self.result_scroll.get_style_context().add_class("results-scroll")
        self.result_list = Gtk.ListBox()
        self.result_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.result_list.set_activate_on_single_click(False)
        self.result_list.connect("row-activated", self._on_city_activated)
        self.result_scroll.add(self.result_list)
        box.pack_start(self.result_scroll, False, False, 0)

        use_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        use_row.set_margin_top(2)
        self.search_status = _label("", "settings-sub", wrap=True, max_chars=60)
        self.search_status.set_hexpand(True)
        self.use_city_btn = _button("Use selected city", self._use_selected_city)
        use_row.pack_start(self.search_status, True, True, 0)
        use_row.pack_end(self.use_city_btn, False, False, 0)
        box.pack_start(use_row, False, False, 0)

        self._section(box, "Clock and Azan")
        time24_switch = _switch(bool(store.get("time24", False)), lambda _sw, state: self._set("time24", bool(state)))
        box.pack_start(
            self._control_row("24-hour clock", "Show times as 14:35 instead of 2:35 PM.", time24_switch),
            False, False, 0,
        )

        method = int(store.get("prayer.method", 1) or 1)
        self.method_combo = Gtk.ComboBoxText()
        for value, name, short in METHODS:
            self.method_combo.append(str(value), "%s — %s" % (short, name))
        self.method_combo.set_active_id(str(method))
        if self.method_combo.get_active() < 0:
            self.method_combo.set_active_id("1")
        self.method_combo.set_size_request(300, -1)
        self.method_combo.connect("changed", self._on_method_changed)
        box.pack_start(
            self._control_row("Calculation method", "Used for Fajr and Isha angles.", self.method_combo),
            False, False, 0,
        )

        school = int(store.get("prayer.school", 1) or 0)
        self.school_combo = Gtk.ComboBoxText()
        for value, label in SCHOOLS:
            self.school_combo.append(str(value), label)
        self.school_combo.set_active_id(str(school))
        if self.school_combo.get_active() < 0:
            self.school_combo.set_active_id("1")
        self.school_combo.set_size_request(300, -1)
        self.school_combo.connect("changed", self._on_school_changed)
        box.pack_start(
            self._control_row("Asr calculation", "Hanafi uses the later Asr time.", self.school_combo),
            False, False, 0,
        )
        self._hint(
            box,
            "Prayer times come from the AlAdhan API and refresh automatically at midnight in the selected city.",
            top=8,
        )
        self._update_location_label()
        return box

    def _set(self, key, value):
        self.app.store.set(key, value)

    def _update_location_label(self):
        location = self.app.store.get("location", {})
        place = describe_place(location) or "No city selected"
        tz = location.get("timezone") or ""
        self.location_label.set_text("%s  ·  %s" % (place, tz) if tz else place)

    def _on_method_changed(self, combo):
        active = combo.get_active_id()
        if active:
            self.app.store.set("prayer.method", int(active))

    def _on_school_changed(self, combo):
        active = combo.get_active_id()
        if active:
            self.app.store.set("prayer.school", int(active))

    # -- city search --------------------------------------------------------
    def _search_city(self):
        query = self.city_entry.get_text().strip()
        if not query:
            self.search_status.set_text("Type a city name first.")
            return
        self._search_generation += 1
        generation = self._search_generation
        self.city_search_btn.set_sensitive(False)
        self.search_status.set_text("Searching for “%s”…" % query)
        threading.Thread(target=self._search_worker, args=(generation, query), daemon=True).start()

    def _search_worker(self, generation, query):
        try:
            results = search_cities(query, count=8)
            GLib.idle_add(self._search_done, generation, query, results, None)
        except Exception as exc:  # noqa: BLE001
            GLib.idle_add(self._search_done, generation, query, None, str(exc) or "Search failed")

    @staticmethod
    def _clear_listbox(listbox):
        for child in listbox.get_children():
            listbox.remove(child)
            child.destroy()

    def _search_done(self, generation, query, results, error):
        if generation != self._search_generation:
            return False
        self.city_search_btn.set_sensitive(True)
        self._clear_listbox(self.result_list)
        self._city_rows = {}
        if error:
            self.result_scroll.set_visible(False)
            self.search_status.set_text("Could not search cities. Check your internet connection and try again.")
            return False
        if not results:
            self.result_scroll.set_visible(False)
            self.search_status.set_text("No cities found for “%s”." % query)
            return False
        for place in results:
            row = Gtk.ListBoxRow()
            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            title = describe_place(place)
            sub_parts = ["%.2f, %.2f" % (place["latitude"], place["longitude"])]
            if place.get("timezone"):
                sub_parts.append(place["timezone"])
            text_col.pack_start(_label(title, "row-title"), False, False, 0)
            name_label = text_col.get_children()[0]
            name_label.set_ellipsize(3)  # Pango.EllipsizeMode.END
            text_col.pack_start(_label(" · ".join(sub_parts), "settings-sub"), False, False, 0)
            row.add(text_col)
            row.place = place
            self.result_list.add(row)
            self._city_rows[title] = row
        self.result_list.show_all()
        self.result_scroll.show_all()
        self.result_scroll.set_visible(True)
        self.search_status.set_text("Select a city and choose “Use selected city” (or double-click it).")
        return False

    def _on_city_activated(self, _listbox, row):
        place = getattr(row, "place", None)
        if place:
            self._use_city(place)

    def _use_selected_city(self):
        row = self.result_list.get_selected_row()
        place = getattr(row, "place", None) if row is not None else None
        if not place:
            self.search_status.set_text("Select a city from the list first.")
            return
        self._use_city(place)

    def _use_city(self, place):
        current_tz = self.app.store.get("location.timezone", "UTC") or "UTC"
        tz = place.get("timezone") or ""
        if not tz or tz == "auto":
            tz = current_tz
        location = {
            "name": place.get("name") or "Unknown",
            "admin1": place.get("admin1") or "",
            "country": place.get("country") or "",
            "latitude": float(place["latitude"]),
            "longitude": float(place["longitude"]),
            "timezone": tz,
        }
        self.app.store.set("location", location)
        self._update_location_label()
        self.search_status.set_text("Location changed to %s. Weather and Azan times are updating…" % location["name"])

    # ======================================================================
    # Tab 2: Widgets
    # ======================================================================
    def _build_widgets_page(self):
        box = self._page()
        widgets = self.app.store.get("widgets", {})
        self._section(box, "Cards and widgets", top=4)
        self._hint(
            box,
            "Switch any widget off to remove its card from the dashboard. Changes appear immediately.",
        )
        for key in WIDGET_KEYS:
            title, hint = next((t, h) for k, t, h in WIDGET_INFO if k == key)
            switch = _switch(bool(widgets.get(key, True)), self._on_widget_switch)
            switch.key = key
            self._widget_switches[key] = switch
            box.pack_start(self._control_row(title, hint, switch), False, False, 0)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.set_margin_top(12)
        self._widgets_status = _label("", "settings-sub")
        self._widgets_status.set_hexpand(True)
        row.pack_start(self._widgets_status, True, True, 0)
        row.pack_end(_button("Show all widgets", self._show_all_widgets), False, False, 0)
        box.pack_start(row, False, False, 0)

        self._section(box, "Focus timer lengths")
        self._hint(
            box,
            "Set how long focus sessions and breaks last. The − and + buttons on the Focus timer card also "
            "adjust the active mode, in %d- and %d-minute steps."
            % (FOCUS_STEPS["focus_minutes"], FOCUS_STEPS["break_minutes"]),
        )
        self._focus_minutes_row(box, "focus_minutes", "Focus length", "Length of a focus session.")
        self._focus_minutes_row(box, "break_minutes", "Break length", "Length of a break between sessions.")

        self._section(box, "Pinned app shortcuts")
        self._hint(
            box,
            "Pin the apps you use every day (up to %d). They appear first in the Top apps card and open or focus "
            "the app when clicked; today's most-used apps fill any remaining rows." % MAX_CUSTOM_APPS,
        )
        self._custom_apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._custom_apps_box.set_margin_top(2)
        box.pack_start(self._custom_apps_box, False, False, 0)
        apps_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        apps_row.set_margin_top(4)
        apps_row.pack_start(_button("Add app…", self._open_add_app), False, False, 0)
        self._custom_apps_status = _label("", "settings-sub")
        self._custom_apps_status.set_hexpand(True)
        self._custom_apps_status.set_xalign(1.0)
        apps_row.pack_start(self._custom_apps_status, True, True, 0)
        box.pack_start(apps_row, False, False, 0)

        self._section(box, "Custom websites")
        self._hint(
            box,
            "Add websites you visit every day (up to %d). They appear first in the Top websites card and open in "
            "your default browser when clicked; today's browser history fills any remaining rows." % MAX_CUSTOM_SITES,
        )
        self._custom_sites_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._custom_sites_box.set_margin_top(2)
        box.pack_start(self._custom_sites_box, False, False, 0)
        site_form = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        site_form.set_margin_top(4)
        self._site_name_entry = Gtk.Entry()
        self._site_name_entry.set_placeholder_text("Name (optional)")
        self._site_name_entry.set_size_request(150, -1)
        self._site_name_entry.set_activates_default(True)
        self._site_url_entry = Gtk.Entry()
        self._site_url_entry.set_placeholder_text("Website address — e.g. youtube.com")
        self._site_url_entry.set_hexpand(True)
        self._site_url_entry.set_activates_default(True)
        self._site_url_entry.connect("activate", lambda *_: self._add_custom_site())
        site_form.pack_start(self._site_name_entry, False, False, 0)
        site_form.pack_start(self._site_url_entry, True, True, 0)
        site_form.pack_start(_button("Add website", self._add_custom_site), False, False, 0)
        box.pack_start(site_form, False, False, 0)
        self._custom_sites_status = _label("", "settings-sub", wrap=True, max_chars=78)
        box.pack_start(self._custom_sites_status, False, False, 0)
        return box

    # -- focus timer lengths -------------------------------------------------
    def _focus_minutes_row(self, box, key, title, hint):
        low, high = FOCUS_LIMITS[key]
        step = FOCUS_STEPS[key]
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        row.set_margin_top(4)
        text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_col.set_hexpand(True)
        text_col.pack_start(_label(title, "row-title"), False, False, 0)
        text_col.pack_start(
            _label("%s Range: %d–%d minutes." % (hint, low, high), "settings-sub", wrap=True, max_chars=56),
            False, False, 0,
        )
        row.pack_start(text_col, True, True, 0)
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        controls.set_valign(Gtk.Align.CENTER)
        name = "focus" if key == "focus_minutes" else "break"
        minus = _button("−", lambda k=key: self._step_focus_minutes(k, -1),
                        tooltip="Decrease %s length by %d min" % (name, step))
        value = _label("", "value-label", xalign=0.5)
        value.set_size_request(58, -1)
        plus = _button("+", lambda k=key: self._step_focus_minutes(k, 1),
                       tooltip="Increase %s length by %d min" % (name, step))
        controls.pack_start(minus, False, False, 0)
        controls.pack_start(value, False, False, 0)
        controls.pack_start(plus, False, False, 0)
        row.pack_end(controls, False, False, 0)
        self._focus_value_labels[key] = value
        self._focus_buttons[key] = (minus, plus)
        box.pack_start(row, False, False, 0)
        self._sync_focus_controls()

    def _step_focus_minutes(self, key, direction):
        low, high = FOCUS_LIMITS[key]
        step = FOCUS_STEPS[key]
        current = focus_minutes(self.app.store, key)
        new = max(low, min(high, current + direction * step))
        if new != current:
            set_focus_minutes(self.app.store, key, new)
        self._sync_focus_controls()

    def _sync_focus_controls(self):
        if not self._focus_value_labels:
            return
        for key, value_label in self._focus_value_labels.items():
            low, high = FOCUS_LIMITS[key]
            current = focus_minutes(self.app.store, key)
            value_label.set_text("%d min" % current)
            minus, plus = self._focus_buttons.get(key, (None, None))
            if minus is not None:
                minus.set_sensitive(current > low)
            if plus is not None:
                plus.set_sensitive(current < high)

    # -- custom shortcuts (pinned apps and websites) ------------------------
    def _refresh_custom_apps(self):
        box = getattr(self, "_custom_apps_box", None)
        if box is None:
            return
        for child in box.get_children():
            child.destroy()
        items = clean_custom_apps(self.app.store.get("custom_apps", []))
        if not items:
            box.pack_start(
                _label("No pinned apps yet. Use Add app… to keep a daily-use app on the Top apps card.",
                       "settings-sub", wrap=True, max_chars=78),
                False, False, 0,
            )
        for item in items:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.set_margin_top(2)
            row.pack_start(app_icon_image(item.get("icon"), 22), False, False, 0)
            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text_col.set_hexpand(True)
            name = str(item.get("name") or item.get("key") or "App")
            text_col.pack_start(_label(name, "row-title", ellipsize=3), False, False, 0)
            sub = item.get("desktop_id") or " ".join(item.get("exec_argv") or [])
            text_col.pack_start(_label(sub, "settings-sub", ellipsize=3), False, False, 0)
            row.pack_start(text_col, True, True, 0)
            remove = _button(
                "Remove",
                lambda did=item.get("desktop_id", ""), k=item.get("key", ""), nm=name: self._remove_custom_app(did, k, nm),
            )
            remove.set_valign(Gtk.Align.CENTER)
            row.pack_end(remove, False, False, 0)
            box.pack_start(row, False, False, 0)
        box.show_all()
        self._custom_apps_status.set_text("%d of %d pinned" % (len(items), MAX_CUSTOM_APPS))

    def _open_add_app(self):
        from .addapp import AddAppDialog

        dialog = AddAppDialog(self.app, self)
        dialog.run()
        dialog.destroy()

    def _remove_custom_app(self, desktop_id, key, name):
        updated = remove_custom_app(self.app.store.get("custom_apps", []), desktop_id=desktop_id, key=key)
        if self.app.store.set("custom_apps", updated):
            self._custom_apps_status.set_text("Removed %s." % name)

    def _refresh_custom_sites(self):
        box = getattr(self, "_custom_sites_box", None)
        if box is None:
            return
        for child in box.get_children():
            child.destroy()
        items = clean_custom_sites(self.app.store.get("custom_sites", []))
        if not items:
            box.pack_start(
                _label("No custom websites yet. Add one below using its address.",
                       "settings-sub", wrap=True, max_chars=78),
                False, False, 0,
            )
        for item in items:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.set_margin_top(2)
            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text_col.set_hexpand(True)
            text_col.pack_start(_label(item["name"], "row-title", ellipsize=3), False, False, 0)
            text_col.pack_start(
                _label("%s · %s" % (display_host(item["url"]), item["url"]), "settings-sub", ellipsize=3),
                False, False, 0,
            )
            row.pack_start(text_col, True, True, 0)
            remove = _button(
                "Remove",
                lambda url=item["url"], nm=item["name"]: self._remove_custom_site(url, nm),
            )
            remove.set_valign(Gtk.Align.CENTER)
            row.pack_end(remove, False, False, 0)
            box.pack_start(row, False, False, 0)
        box.show_all()
        self._custom_sites_status.set_text("%d of %d added" % (len(items), MAX_CUSTOM_SITES))

    def _add_custom_site(self):
        existing = self.app.store.get("custom_sites", [])
        updated, added, error = add_custom_site(
            existing, self._site_name_entry.get_text(), self._site_url_entry.get_text()
        )
        if error:
            self._custom_sites_status.set_text(error)
            return
        if self.app.store.set("custom_sites", updated):
            self._site_name_entry.set_text("")
            self._site_url_entry.set_text("")
            self._custom_sites_status.set_text("Added %s." % added["name"])

    def _remove_custom_site(self, url, name):
        updated = remove_custom_site(self.app.store.get("custom_sites", []), url)
        if self.app.store.set("custom_sites", updated):
            self._custom_sites_status.set_text("Removed %s." % name)

    def _on_widget_switch(self, switch, state):
        key = switch.key
        self.app.store.set("widgets.%s" % key, bool(state))
        self._widgets_status.set_text("Showing all widgets" if all(
            sw.get_active() for sw in self._widget_switches.values()
        ) else "Dashboard updated")
        return False

    def _show_all_widgets(self):
        for key, switch in self._widget_switches.items():
            switch.set_active(True)
        for key in WIDGET_KEYS:
            self.app.store.set("widgets.%s" % key, True)
        self._widgets_status.set_text("All widgets are visible.")

    # ======================================================================
    # Tab 3: Appearance
    # ======================================================================
    def _build_appearance_page(self):
        box = self._page()
        store = self.app.store

        self._section(box, "Layout and theme", top=4)
        self.layout_combo = Gtk.ComboBoxText()
        for key, label in (
            ("dashboard", "Full dashboard — three columns"),
            ("panorama", "Panorama — 570 × 232"),
            ("portrait", "Portrait — 348 × 420"),
            ("compact", "Compact — 320 × 150"),
        ):
            self.layout_combo.append(key, label)
        current_layout = store.get("layout", "dashboard") or "dashboard"
        self.layout_combo.set_active_id(current_layout)
        if self.layout_combo.get_active() < 0:
            self.layout_combo.set_active_id("dashboard")
        self.layout_combo.set_size_request(280, -1)
        self._layout_handler = self.layout_combo.connect("changed", self._on_layout_changed)
        box.pack_start(self._control_row("Dashboard layout", "Mini layouts float on the desktop; selecting one leaves Home screen mode.", self.layout_combo), False, False, 0)

        self.theme_combo = Gtk.ComboBoxText()
        self.theme_combo.append("dark", "Dark — midnight navy")
        self.theme_combo.append("light", "Light — soft daylight")
        self.theme_combo.set_active_id(store.get("theme", "dark") or "dark")
        if self.theme_combo.get_active() < 0:
            self.theme_combo.set_active_id("dark")
        self.theme_combo.set_size_request(280, -1)
        self.theme_combo.connect("changed", self._on_theme_changed)
        box.pack_start(self._control_row("Theme", "Switches the whole dashboard between dark and light.", self.theme_combo), False, False, 0)

        top_switch = _switch(bool(store.get("always_on_top", False)),
                             lambda _sw, state: self._set("always_on_top", bool(state)))
        box.pack_start(self._control_row("Always on top", "Keep Manzar above other windows (ignored in Home screen mode).", top_switch), False, False, 0)

        self.home_switch = _switch(bool(store.get("home_screen", False)))
        self._home_handler = self.home_switch.connect(
            "state-set", lambda _sw, state: self._set("home_screen", bool(state))
        )
        box.pack_start(
            self._control_row(
                "Home screen mode",
                "Replace the desktop wallpaper with Manzar. It sits on the desktop layer behind your windows and opens on every workspace.",
                self.home_switch,
            ),
            False, False, 0,
        )

        login_switch = _switch(bool(store.get("start_with_login", False)),
                               lambda _sw, state: self._set("start_with_login", bool(state)))
        box.pack_start(self._control_row("Start with login", "Launch Manzar automatically when you sign in to Cinnamon.", login_switch), False, False, 0)

        self._section(box, "Transparency")
        self._opacity_row(box, "dashboard", "Dashboard background", 0, 100)
        self._opacity_row(box, "card", "Cards", 25, 100)
        self._opacity_row(box, "foreground", "Text and icons", 50, 100)

        self._section(box, "Card colors")
        self._hint(box, "Pick a color for one card or for every card at once. Use Reset to return a card to the theme default.")
        colors_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        colors_box.set_margin_top(4)
        for card_id, title, hint in COLOR_ROWS:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            text_col.set_hexpand(True)
            text_col.pack_start(_label(title, "row-title"), False, False, 0)
            if hint:
                text_col.pack_start(_label(hint, "settings-sub"), False, False, 0)
            row.pack_start(text_col, True, True, 0)
            reset = Gtk.Button(label="Reset")
            reset.set_relief(Gtk.ReliefStyle.NONE)
            reset.set_can_focus(False)
            reset.set_valign(Gtk.Align.CENTER)
            reset.set_tooltip_text("Use the theme default for this card")
            reset.connect("clicked", lambda _b, cid=card_id: self._reset_color(cid))
            color_btn = Gtk.ColorButton()
            color_btn.set_use_alpha(False)
            color_btn.set_valign(Gtk.Align.CENTER)
            color_btn.set_tooltip_text("Choose a color")
            color_btn.connect("color-set", self._on_color_set, card_id)
            self._color_buttons[card_id] = color_btn
            row.pack_end(color_btn, False, False, 0)
            row.pack_end(reset, False, False, 0)
            colors_box.pack_start(row, False, False, 0)
        box.pack_start(colors_box, False, False, 0)
        reset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        reset_row.set_margin_top(6)
        reset_row.pack_end(_button("Reset all colors", self._reset_all_colors), False, False, 0)
        box.pack_start(reset_row, False, False, 0)
        return box

    def _on_layout_changed(self, combo):
        layout = combo.get_active_id()
        if layout and layout != self.app.store.get("layout"):
            self.app.store.set("layout", layout)

    def _on_theme_changed(self, combo):
        theme = combo.get_active_id()
        if theme and theme != self.app.store.get("theme"):
            self.app.store.set("theme", theme)

    def _opacity_value(self, key, default=100):
        value = self.app.store.get("opacity.%s" % key, default)
        if value is None:
            return default
        try:
            return int(round(float(value)))
        except (TypeError, ValueError):
            return default

    def _opacity_row(self, box, key, title, low, high):
        current = self._opacity_value(key)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_margin_top(2)
        label = _label(title, "row-title")
        label.set_size_request(170, -1)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
        scale.set_draw_value(False)
        scale.set_value(current)
        scale.set_hexpand(True)
        scale.set_can_focus(False)
        value_label = _label("%d%%" % current, "value-label", xalign=1.0)
        value_label.set_size_request(44, -1)
        row.pack_start(label, False, False, 0)
        row.pack_start(scale, True, True, 0)
        row.pack_start(value_label, False, False, 0)

        def on_change(_scale):
            value = int(round(scale.get_value()))
            value_label.set_text("%d%%" % value)
            if self._opacity_value(key) != value:
                self.app.store.set("opacity.%s" % key, value)

        scale.connect("value-changed", on_change)
        box.pack_start(row, False, False, 0)
        return scale

    # -- colors -------------------------------------------------------------
    def _effective_color(self, card_id):
        store = self.app.store
        pal = palette_for(store.data)
        colors = store.get("colors", {}) or {}
        if card_id == "shared":
            return colors.get("shared") or pal["card"]
        if card_id == "clock":
            return colors.get("clock") or pal["clock_top"]
        return resolved_colors(store.data).get(card_id) or pal["card"]

    def _sync_color_buttons(self):
        for card_id, button in self._color_buttons.items():
            color = self._effective_color(card_id)
            rgba = Gdk.RGBA()
            if rgba.parse(color):
                button.set_rgba(rgba)

    def _on_color_set(self, button, card_id):
        rgba = button.get_rgba()
        color = rgb_to_hex((rgba.red * 255.0, rgba.green * 255.0, rgba.blue * 255.0))
        self.app.store.set("colors.%s" % card_id, color)
        self._sync_color_buttons()

    def _reset_color(self, card_id):
        self.app.store.set("colors.%s" % card_id, None)
        self._sync_color_buttons()

    def _reset_all_colors(self):
        for card_id, _title, _hint in COLOR_ROWS:
            self.app.store.set("colors.%s" % card_id, None)
        self._sync_color_buttons()

    # ======================================================================
    # Tab 4: Integrations
    # ======================================================================
    def _build_integrations_page(self):
        box = self._page()
        store = self.app.store
        mail = store.get("mail", {})

        self._section(box, "Priority email (IMAP)", top=4)
        self._hint(
            box,
            "Manzar asks your mail server only for message headers, then shows flagged mail and unread high-importance "
            "messages. Use an app password from your provider. Outlook / Microsoft 365 accounts are not supported here.",
        )
        self.mail_enabled = _switch(bool(mail.get("enabled", False)))
        self.mail_address = Gtk.Entry()
        self.mail_address.set_placeholder_text("you@example.com")
        self.mail_address.set_text(str(mail.get("address", "") or ""))
        self.mail_address.set_size_request(340, -1)
        self.mail_host = Gtk.Entry()
        self.mail_host.set_placeholder_text("imap.gmail.com")
        self.mail_host.set_text(str(mail.get("imap_host", "") or ""))
        self.mail_host.set_size_request(340, -1)
        self.mail_port = Gtk.SpinButton.new_with_range(1, 65535, 1)
        try:
            port = int(mail.get("imap_port", 993) or 993)
        except (TypeError, ValueError):
            port = 993
        self.mail_port.set_value(port)
        self.mail_port.set_size_request(110, -1)
        self.mail_port.set_valign(Gtk.Align.CENTER)
        self.mail_ssl = _switch(bool(mail.get("use_ssl", True)))
        self.mail_password = Gtk.Entry()
        self.mail_password.set_visibility(False)
        self.mail_password.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.mail_password.set_placeholder_text("App password (saved in the system keyring)")
        self.mail_password.set_size_request(340, -1)

        grid = Gtk.Grid()
        grid.set_column_spacing(14)
        grid.set_row_spacing(8)
        grid.set_margin_top(6)
        row = 0
        grid.attach(self._control_row("Enable priority mail", "", self.mail_enabled), 0, row, 3, 1)
        row += 1
        grid.attach(self._field_row("Email address", self.mail_address), 0, row, 3, 1)
        row += 1
        grid.attach(self._field_row("IMAP server", self.mail_host), 0, row, 1, 1)
        grid.attach(self._field_row("Port", self.mail_port), 1, row, 1, 1)
        ssl_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ssl_col.set_margin_top(4)
        ssl_col.pack_start(_label("SSL / TLS", "row-title"), False, False, 0)
        self.mail_ssl.set_halign(Gtk.Align.START)
        ssl_col.pack_start(self.mail_ssl, False, False, 0)
        grid.attach(ssl_col, 2, row, 1, 1)
        row += 1
        grid.attach(self._field_row("App password", self.mail_password,
                                    "Leave blank to keep the password already saved for this address."), 0, row, 3, 1)
        row += 1
        box.pack_start(grid, False, False, 0)

        mail_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mail_buttons.set_margin_top(8)
        mail_buttons.pack_start(_button("Save and check mail", self._save_mail, suggested=True), False, False, 0)
        mail_buttons.pack_start(_button("Clear saved password", self._clear_mail_password), False, False, 0)
        box.pack_start(mail_buttons, False, False, 0)
        self.mail_status_label = _label("", "status-line", wrap=True, max_chars=78)
        self.mail_status_label.set_margin_top(4)
        box.pack_start(self.mail_status_label, False, False, 0)
        self._update_mail_hint()

        self._section(box, "Local app and website tracking")
        self._hint(
            box,
            "Top apps times the foreground window while Manzar runs; Top websites reads today's history from local "
            "Firefox and Chrome profiles. Everything stays on this computer, nothing is uploaded, and both cards "
            "can be switched off on the Widgets tab.",
        )
        return box

    def _set_mail_status(self, text, ok=True):
        self.mail_status_label.set_text(text)
        context = self.mail_status_label.get_style_context()
        if ok:
            context.add_class("status-ok")
            context.remove_class("status-error")
        else:
            context.add_class("status-error")
            context.remove_class("status-ok")

    def _update_mail_hint(self):
        address = self.mail_address.get_text().strip()
        if address and secrets.lookup_password(address) is not None:
            self._set_mail_status("A password is saved for %s." % address, ok=True)
        else:
            self.mail_status_label.set_text("")

    def _save_mail(self):
        enabled = self.mail_enabled.get_active()
        address = self.mail_address.get_text().strip()
        host = self.mail_host.get_text().strip()
        use_ssl = bool(self.mail_ssl.get_active())
        try:
            port = int(self.mail_port.get_value())
        except (TypeError, ValueError):
            port = 993
        password = self.mail_password.get_text()
        if enabled and (not address or "@" not in address):
            self._set_mail_status("Enter a valid email address before enabling priority mail.", ok=False)
            return
        if enabled and not host:
            self._set_mail_status("Enter the IMAP server name (for example imap.gmail.com).", ok=False)
            return
        if address and password:
            secrets.store_password(address, password)
            self.mail_password.set_text("")
        if enabled and secrets.lookup_password(address) is None:
            self._set_mail_status("Enter your app password. It is stored in the system keyring if available.", ok=False)
            return
        store = self.app.store
        store.set("mail.imap_host", host)
        store.set("mail.imap_port", port)
        store.set("mail.use_ssl", use_ssl)
        store.set("mail.address", address)
        store.set("mail.enabled", bool(enabled))
        # Always trigger a re-read so a changed password takes effect too.
        store.set("mail.updated", int(time.time()))
        self.app.mail.refresh()
        if enabled:
            self._set_mail_status("Saved. Checking your inbox now…", ok=True)
        else:
            self._set_mail_status("Saved. Priority mail is switched off.", ok=True)

    def _clear_mail_password(self):
        address = self.mail_address.get_text().strip()
        if not address:
            self._set_mail_status("Enter the email address whose password you want to clear.", ok=False)
            return
        secrets.clear_password(address)
        self.mail_password.set_text("")
        self._set_mail_status("Saved password cleared for %s." % address, ok=True)
