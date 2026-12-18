"""Unit tests for Manzar Dashboard (non-GUI; safe to run headless)."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from manzar_dashboard import config, theme  # noqa: E402
from manzar_dashboard.services import apps, screentime, sites  # noqa: E402
from manzar_dashboard.views import (  # noqa: E402
    CARD_HEIGHTS, DashboardView, HomeView, MINI_LAYOUTS, MINI_SIZES, compute_dashboard_spec, home_insets,
)


class FakeStore:
    def __init__(self, data=None):
        self.data = json.loads(json.dumps(data or {}))

    def get(self, dotted, default=None):
        node = self.data
        for part in dotted.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return default
        return node


class ConfigTests(unittest.TestCase):
    def test_defaults_have_new_keys(self):
        self.assertIs(config.DEFAULTS["home_screen"], False)
        self.assertEqual(config.DEFAULTS["custom_apps"], [])
        self.assertEqual(config.DEFAULTS["custom_sites"], [])
        self.assertIn("topapps", config.WIDGET_KEYS)
        self.assertIn("topsites", config.WIDGET_KEYS)
        for old in ("codex", "claude", "grok"):
            self.assertNotIn(old, config.WIDGET_KEYS)
            self.assertNotIn(old, config.DEFAULTS["widgets"])
            self.assertNotIn(old, config.DEFAULTS["colors"])
        for key in ("topapps", "topsites"):
            self.assertIn(key, config.DEFAULTS["widgets"])
            self.assertIn(key, config.DEFAULTS["colors"])

    def test_deep_merge(self):
        merged = config.deep_merge(config.DEFAULTS, {
            "home_screen": True,
            "layout": "compact",
            "custom_sites": [{"name": "Example", "url": "https://example.com/"}],
            "widgets": {"topapps": False, "bogus": True},
            "colors": {"topapps": "#112233", "codex": "#ffffff"},
            "opacity": {"dashboard": 80, "bogus": 3},
        })
        self.assertTrue(merged["home_screen"])
        self.assertEqual(merged["layout"], "compact")
        self.assertEqual(merged["custom_sites"], [{"name": "Example", "url": "https://example.com/"}])
        self.assertFalse(merged["widgets"]["topapps"])
        self.assertTrue(merged["widgets"]["topsites"])
        # Unknown keys from older configs are retained harmlessly.
        self.assertTrue(merged["widgets"]["bogus"])
        self.assertEqual(merged["colors"]["topapps"], "#112233")
        self.assertEqual(merged["colors"]["codex"], "#ffffff")
        self.assertEqual(merged["opacity"]["dashboard"], 80)
        # Wrong types fall back to the default.
        bad = config.deep_merge(config.DEFAULTS, {"home_screen": "yes", "custom_apps": "nope"})
        self.assertIs(bad["home_screen"], False)
        self.assertEqual(bad["custom_apps"], [])

    def test_focus_minute_settings(self):
        self.assertEqual(config.DEFAULTS["focus"], {"focus_minutes": 25, "break_minutes": 5})
        cases = [
            ({"focus": {"focus_minutes": 0}}, "focus_minutes", 5),
            ({"focus": {"focus_minutes": 999}}, "focus_minutes", 120),
            ({"focus": {"focus_minutes": "abc"}}, "focus_minutes", 25),
            ({"focus": {"focus_minutes": 12.6}}, "focus_minutes", 13),
            ({"focus": {"break_minutes": 0}}, "break_minutes", 1),
            ({"focus": {"break_minutes": 90}}, "break_minutes", 60),
            ({}, "break_minutes", 5),
        ]
        for data, key, expected in cases:
            self.assertEqual(config.focus_minutes(FakeStore(data), key), expected, (data, key))
        with tempfile.TemporaryDirectory() as tmp:
            store = config.SettingsStore(tmp)
            self.assertTrue(config.set_focus_minutes(store, "focus_minutes", 45))
            self.assertFalse(config.set_focus_minutes(store, "focus_minutes", 45))
            self.assertEqual(store.get("focus.focus_minutes"), 45)
            config.set_focus_minutes(store, "break_minutes", 999)
            self.assertEqual(store.get("focus.break_minutes"), 60)
            reloaded = config.SettingsStore(tmp)
            self.assertEqual(reloaded.get("focus.focus_minutes"), 45)
            self.assertEqual(reloaded.get("focus.break_minutes"), 60)

    def test_store_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = config.SettingsStore(tmp)
            self.assertTrue(store.first_run)
            self.assertTrue(store.set("home_screen", True))
            self.assertFalse(store.set("home_screen", True))
            self.assertTrue(store.set("custom_sites", [{"name": "A", "url": "https://a.com/"}]))
            reloaded = config.SettingsStore(tmp)
            self.assertIs(reloaded.first_run, False)
            self.assertTrue(reloaded.get("home_screen"))
            self.assertEqual(reloaded.get("custom_sites")[0]["name"], "A")
            self.assertEqual(reloaded.get("widgets.topapps"), True)
            self.assertEqual(reloaded.get("layout"), "dashboard")

    def test_desktop_exec_quoting(self):
        self.assertEqual(config._desktop_exec_arg("/usr/bin/true"), "/usr/bin/true")
        self.assertEqual(
            config._desktop_exec_arg("/home/me/My Apps/manzar"),
            '"/home/me/My Apps/manzar"',
        )
        self.assertEqual(config._desktop_exec_arg("50% done"), '"50%% done"')
        self.assertEqual(config._desktop_exec_arg('a"b'), '"a\\"b"')

    def test_apply_autostart(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"XDG_CONFIG_HOME": tmp}
            with mock.patch.dict(os.environ, env, clear=False):
                target = config.autostart_path()
                self.assertEqual(target, Path(tmp) / "autostart" / "manzar-dashboard.desktop")
                self.assertTrue(config.apply_autostart(True))
                text = target.read_text(encoding="utf-8")
                self.assertIn("[Desktop Entry]", text)
                self.assertIn("Type=Application", text)
                self.assertIn("Name=Manzar Dashboard", text)
                self.assertIn("Exec=", text)
                exec_line = next(line for line in text.splitlines() if line.startswith("Exec="))
                self.assertEqual(exec_line[5:], config._desktop_exec_arg(config.autostart_command()))
                self.assertIn(str(config.APP_DIR), text)
                self.assertTrue(config.apply_autostart(False))
                self.assertFalse(target.exists())


class ScreenTimeTests(unittest.TestCase):
    def test_parse_xprop(self):
        text = (
            'WM_CLASS(STRING) = "Navigator", "firefox"\n'
            '_NET_WM_NAME(UTF8_STRING) = "Example page — Mozilla Firefox"\n'
            'WM_NAME(STRING) = "ignored"\n'
        )
        cls, title = screentime.parse_xprop_output(text)
        self.assertEqual(cls, "firefox")
        self.assertEqual(title, "Example page — Mozilla Firefox")
        self.assertEqual(screentime.parse_xprop_output('WM_CLASS(STRING) = "a", "B"\n'), ("B", ""))

    def test_tracked_classes(self):
        self.assertFalse(screentime.is_tracked_class(""))
        self.assertFalse(screentime.is_tracked_class("Manzar"))
        self.assertFalse(screentime.is_tracked_class("nemo-desktop"))
        self.assertFalse(screentime.is_tracked_class("csd-power"))
        self.assertFalse(screentime.is_tracked_class("csd-whatever"))
        self.assertTrue(screentime.is_tracked_class("firefox"))
        self.assertTrue(screentime.is_tracked_class("ai.opencode.desktop"))
        self.assertTrue(screentime.is_tracked_class("org.gnome.Nautilus"))

    def test_clean_apps(self):
        raw = {
            "firefox": {"name": "Firefox", "seconds": 12.5, "icon": "firefox", "exec_argv": ["firefox"]},
            "Manzar": {"name": "Manzar", "seconds": 100},
            "nemo-desktop": {"name": "Desktop", "seconds": 50},
            "zero": {"name": "Zero", "seconds": -3},
            "bad": "not a dict",
            "code": {"name": "VS Code", "seconds": "30", "exec_argv": "nope"},
        }
        cleaned = screentime.clean_apps(raw)
        self.assertEqual(set(cleaned), {"firefox", "code"})
        self.assertEqual(cleaned["firefox"]["seconds"], 12.5)
        self.assertEqual(cleaned["firefox"]["exec_argv"], ["firefox"])
        self.assertEqual(cleaned["code"]["seconds"], 30.0)
        self.assertEqual(cleaned["code"]["exec_argv"], [])
        self.assertEqual(screentime.clean_apps(None), {})
        self.assertEqual(screentime.clean_apps([]), {})

    def test_record_usage_and_totals(self):
        fake_self = SimpleNamespace(apps={})
        fake_info = {
            "key": "firefox", "wm_class": "firefox", "name": "Firefox",
            "icon": "firefox", "desktop_id": "firefox.desktop",
            "desktop_path": "/usr/share/applications/firefox.desktop", "exec_argv": ["firefox"],
        }
        with mock.patch.object(apps, "resolve", return_value=fake_info):
            screentime.ScreenTimeService.record_usage(fake_self, "firefox", 4.0)
            screentime.ScreenTimeService.record_usage(fake_self, "Firefox", 6.5)
            screentime.ScreenTimeService.record_usage(fake_self, "nemo-desktop", 99.0)
        self.assertEqual(set(fake_self.apps), {"firefox"})
        self.assertEqual(fake_self.apps["firefox"]["seconds"], 10.5)
        self.assertEqual(screentime.ScreenTimeService.top_apps(fake_self, 5)[0]["seconds"], 10.5)
        self.assertEqual(screentime.ScreenTimeService.app_seconds.fget(fake_self), 10)

    def test_top_apps_sorting_and_limit(self):
        fake_self = SimpleNamespace(apps={
            "a": {"name": "A", "seconds": 5.0},
            "b": {"name": "B", "seconds": 30},
            "c": {"name": "C", "seconds": 0},
            "d": {"name": "D", "seconds": 12.0},
        })
        rows = screentime.ScreenTimeService.top_apps(fake_self, 2)
        self.assertEqual([row["key"] for row in rows], ["b", "d"])
        self.assertEqual(rows[0]["seconds"], 30.0)
        fake_self.top_apps = lambda limit=5: screentime.ScreenTimeService.top_apps(fake_self, limit)
        self.assertEqual(screentime.ScreenTimeService.top_app(fake_self)["key"], "b")
        self.assertEqual(screentime.ScreenTimeService.app_seconds.fget(fake_self), 47)
        self.assertEqual(screentime.ScreenTimeService.top_apps(SimpleNamespace(apps={}), 3), [])


class SitesTests(unittest.TestCase):
    def test_normalize_site_url(self):
        self.assertEqual(sites.normalize_site_url("youtube.com"), "https://youtube.com/")
        self.assertEqual(sites.normalize_site_url("  Example.COM/path?q=1#frag "), "https://example.com/path?q=1")
        self.assertEqual(sites.normalize_site_url("http://example.com:80"), "http://example.com/")
        self.assertEqual(sites.normalize_site_url("https://example.com:443/a"), "https://example.com/a")
        self.assertEqual(sites.normalize_site_url("https://example.com:8443/a"), "https://example.com:8443/a")
        self.assertEqual(sites.normalize_site_url("http://localhost:8000/x"), "http://localhost:8000/x")
        self.assertEqual(sites.normalize_site_url("https://www.bbc.com/urdu"), "https://www.bbc.com/urdu")
        for bad in ("", "   ", "not a url", "ftp://example.com", "javascript:alert(1)", "http://",
                    "example", "https://.com", "mailto:user@example.com"):
            self.assertEqual(sites.normalize_site_url(bad), "", bad)

    def test_custom_sites(self):
        items, entry, err = sites.add_custom_site([], "  YouTube ", "youtube.com")
        self.assertEqual(err, "")
        self.assertEqual(entry, {"name": "YouTube", "url": "https://youtube.com/"})
        self.assertEqual(items, [entry])
        # Name defaults to the host.
        items, entry, err = sites.add_custom_site(items, "", "https://www.GitHub.com/org/repo")
        self.assertEqual(entry["name"], "github.com")
        self.assertEqual(entry["url"], "https://www.github.com/org/repo")
        # Duplicate rejected.
        items2, added, err = sites.add_custom_site(items, "Again", "youtube.com")
        self.assertIsNone(added)
        self.assertIn("already", err)
        self.assertEqual(len(items2), 2)
        # Invalid rejected.
        _, added, err = sites.add_custom_site(items, "Bad", "not a url")
        self.assertIsNone(added)
        self.assertTrue(err)
        _, added, err = sites.add_custom_site(items, "Empty", "")
        self.assertIsNone(added)
        self.assertIn("Enter", err)
        # Cleaning filters and dedupes raw stored data.
        cleaned = sites.clean_custom_sites([
            "example.com", {"name": "Dup", "url": "https://example.com/"}, {"name": "x", "url": "bad"}, 5,
            {"name": "News", "url": "https://news.example.org/"}, "https://www.youtube.com/",
        ])
        self.assertEqual([item["url"] for item in cleaned], [
            "https://example.com/", "https://news.example.org/", "https://www.youtube.com/",
        ])
        self.assertEqual(cleaned[2]["name"], "youtube.com")
        # Limit enforced.
        many = []
        for index in range(sites.MAX_CUSTOM_SITES + 3):
            many, added, err = sites.add_custom_site(many, "Site %d" % index, "site%d.example.com" % index)
            if index >= sites.MAX_CUSTOM_SITES:
                self.assertIsNone(added)
                self.assertIn("up to", err)
        self.assertEqual(len(many), sites.MAX_CUSTOM_SITES)
        # Removal.
        removed = sites.remove_custom_site(items, "https://youtube.com/")
        self.assertEqual([item["url"] for item in removed], ["https://www.github.com/org/repo"])

    def test_collect_top_sites_from_browsers(self):
        now = 1_800_000_000.0
        start = now - 3600
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            # Firefox history
            ff_dir = home / ".mozilla" / "firefox" / "test.default"
            ff_dir.mkdir(parents=True)
            con = sqlite3.connect(ff_dir / "places.sqlite")
            con.execute("CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
            con.execute("CREATE TABLE moz_historyvisits (place_id INTEGER, visit_date INTEGER)")
            con.executemany("INSERT INTO moz_places VALUES (?, ?, ?)", [
                (1, "https://example.com/", "Example — Home"),
                (2, "https://example.com/old", "Old page"),
                (3, "http://localhost:3000/", "Local app"),
                (4, "https://news.example.org/a", "News"),
            ])
            us = lambda epoch: int(epoch * 1_000_000)  # noqa: E731
            con.executemany("INSERT INTO moz_historyvisits VALUES (?, ?)", [
                (1, us(now - 100)), (1, us(now - 50)), (1, us(now - 20)),
                (2, us(start - 600)), (3, us(now - 30)), (3, us(now - 20)),
                (4, us(now - 200)),
            ])
            con.commit()
            con.close()
            # Chromium history
            ch_dir = home / ".config" / "google-chrome" / "Default"
            ch_dir.mkdir(parents=True)
            con = sqlite3.connect(ch_dir / "History")
            con.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
            con.execute("CREATE TABLE visits (url INTEGER, visit_time INTEGER)")
            wk = lambda epoch: int((epoch + sites.WEBKIT_EPOCH_DELTA) * 1_000_000)  # noqa: E731
            con.executemany("INSERT INTO urls VALUES (?, ?, ?)", [
                (1, "https://example.com/", "Example"),
                (2, "https://video.example.net/watch?v=1", "Video"),
            ])
            con.executemany("INSERT INTO visits VALUES (?, ?)", [
                (1, wk(now - 10)), (1, wk(start - 100)), (2, wk(now - 15)),
            ])
            con.commit()
            con.close()

            top = sites.collect_top_sites(start, home=home, limit=10)
            by_url = {item["url"]: item for item in top}
            self.assertEqual(top[0]["url"], "https://example.com/")
            self.assertEqual(by_url["https://example.com/"]["visits"], 4)
            self.assertEqual(sorted(by_url["https://example.com/"]["sources"]), ["Chrome", "Firefox"])
            self.assertEqual(by_url["https://example.com/"]["host"], "example.com")
            self.assertNotIn("https://example.com/old", by_url)
            self.assertNotIn("http://localhost:3000/", by_url)
            self.assertEqual(by_url["https://news.example.org/a"]["visits"], 1)
            self.assertEqual(by_url["https://video.example.net/watch?v=1"]["visits"], 1)
            self.assertTrue(all(item["host"] != "localhost" for item in top))
            self.assertEqual(len(sites.collect_top_sites(start, home=home, limit=2)), 2)
            self.assertEqual(sites.clean_title(" \u200fHello\u202a  World\x00 "), "Hello World")


class AppsTests(unittest.TestCase):
    def test_parse_exec(self):
        self.assertEqual(apps._parse_exec("firefox %u"), ["firefox"])
        self.assertEqual(apps._parse_exec("env FOO=1 BAR=2 /usr/bin/myapp --flag %U"), ["/usr/bin/myapp", "--flag"])
        self.assertEqual(apps._parse_exec('"/opt/My App/run" --open "%f"'), ["/opt/My App/run", "--open"])
        self.assertEqual(apps._parse_exec(""), [])

    def test_class_matching(self):
        self.assertEqual(apps.normalize_class(" Firefox "), "firefox")
        self.assertEqual(apps.display_name_fallback("some-weird_app"), "Some Weird App")
        self.assertEqual(apps.display_name_fallback(""), "Application")
        self.assertTrue(apps.window_matches_class("firefox", "navigator.firefox"))
        self.assertTrue(apps.window_matches_class("firefox", "firefox"))
        self.assertTrue(apps.window_matches_class("ai.opencode.desktop", "ai.opencode.desktop.ai.opencode.desktop"))
        self.assertFalse(apps.window_matches_class("firefox", "navigator.firefox2"))
        self.assertFalse(apps.window_matches_class("", "navigator.firefox"))
        self.assertEqual(apps.focus_keys({"key": "firefox", "executable": "firefox", "wm_class": ""}), ["firefox"])

    def test_parse_wmctrl(self):
        text = (
            "0x02800003  0 nemo-desktop.Nemo-desktop  designer Desktop\n"
            "0x03a00003  0 Navigator.firefox     designer Title with spaces\n"
            "0x04000004  0 ai.opencode.desktop.ai.opencode.desktop  designer ‎Claude\n"
            "short line\n"
        )
        windows = apps.parse_wmctrl_windows(text)
        self.assertEqual(len(windows), 3)
        self.assertEqual(windows[0]["id"], "0x02800003")
        self.assertEqual(windows[1]["wm_class_token"], "navigator.firefox")
        self.assertEqual(windows[1]["title"], "Title with spaces")
        self.assertEqual(apps.find_window_ids.__name__, "find_window_ids")

    def test_custom_apps(self):
        ff = {"name": "Firefox", "icon": "firefox", "desktop_id": "firefox.desktop",
              "desktop_path": "/usr/share/applications/firefox.desktop", "stem": "firefox",
              "wm_class": "", "executable": "firefox", "exec_argv": ["firefox"]}
        calc = {"name": "Calculator", "icon": "org.gnome.Calculator", "desktop_id": "org.gnome.Calculator.desktop",
                "desktop_path": "/usr/share/applications/org.gnome.Calculator.desktop",
                "stem": "org.gnome.calculator", "wm_class": "gnome-calculator",
                "executable": "gnome-calculator", "exec_argv": ["gnome-calculator"]}
        items, added, err = apps.add_custom_app([], ff)
        self.assertEqual(err, "")
        self.assertEqual(added["key"], "firefox")
        self.assertEqual(apps.focus_keys(added), ["firefox"])
        items, added, err = apps.add_custom_app(items, calc)
        self.assertEqual(added["key"], "gnome-calculator")
        self.assertEqual(apps.focus_keys(added), ["gnome-calculator", "org.gnome.calculator"])
        self.assertEqual(len(items), 2)
        # Duplicate.
        _, added, err = apps.add_custom_app(items, ff)
        self.assertIsNone(added)
        self.assertIn("already", err)
        # Invalid.
        _, added, err = apps.add_custom_app(items, {"name": "", "desktop_id": "x.desktop"})
        self.assertIsNone(added)
        self.assertTrue(err)
        # Limit.
        many = list(items)
        for index in range(apps.MAX_CUSTOM_APPS):
            candidate = dict(ff)
            candidate["desktop_id"] = "app%d.desktop" % index
            candidate["name"] = "App %d" % index
            candidate["stem"] = "app%d" % index
            many, added, err = apps.add_custom_app(many, candidate)
            if len(many) >= apps.MAX_CUSTOM_APPS and index >= 1:
                break
        self.assertEqual(len(many), apps.MAX_CUSTOM_APPS)
        _, added, err = apps.add_custom_app(many, {"name": "Extra", "desktop_id": "extra.desktop", "stem": "extra",
                                                   "exec_argv": ["extra"]})
        self.assertIsNone(added)
        self.assertIn("up to", err)
        # Cleaning stored data.
        cleaned = apps.clean_custom_apps([
            {"name": "Firefox", "exec_argv": ["firefox"], "desktop_id": "firefox.desktop", "key": "firefox"},
            {"name": "Dup", "exec_argv": ["x"], "desktop_id": "firefox.desktop"},
            {"name": "", "exec_argv": ["y"], "desktop_id": "y.desktop"},
            "nope",
        ])
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned[0]["name"], "Firefox")
        # Removal matches by desktop id.
        remaining = apps.remove_custom_app(items, desktop_id="firefox.desktop")
        self.assertEqual([item["name"] for item in remaining], ["Calculator"])
        remaining = apps.remove_custom_app(items, key="firefox")
        self.assertEqual([item["name"] for item in remaining], ["Calculator"])


class ThemeAndLayoutTests(unittest.TestCase):
    def test_css_cards_and_new_styles(self):
        css = theme.build_css({"theme": "dark"})
        for token in (".card-topapps", ".card-topsites", ".clock-card", ".card-dayprogress",
                      ".home-root", ".btn-icon-card", ".btn-icon-header", ".site-row", ".app-row",
                      ".t-site-pin", ".badge-0", ".t-card-hint", ".btn-step", ".t-focus-duration"):
            self.assertIn(token, css, token)
        for old in (".card-codex", ".card-claude", ".card-grok", ".t-usage"):
            self.assertNotIn(old, css)
        self.assertIn("home-mode", css)
        light = theme.build_css({"theme": "light", "colors": {"topapps": "#123456"}})
        self.assertIn(".card-topapps { background-color: rgba(18, 52, 86, 1.0000); }", light)
        self.assertIn(".card-topsites { background-color: rgba(255, 255, 255, 1.0000); }", light)
        ids = theme.CARD_IDS
        self.assertIn("topapps", ids)
        self.assertIn("topsites", ids)
        self.assertNotIn("codex", ids)
        self.assertEqual(theme.CARD_IDS[0], "clock")

    def test_dashboard_opacity_can_be_zero(self):
        css = theme.build_css({"theme": "dark", "opacity": {"dashboard": 0}})
        root_rule = css.split(".home-root .manzar-root", 1)[1].split("\n.manzar-root {", 1)[1].split("}", 1)[0]
        self.assertRegex(root_rule, r"background-color: rgba\(\d+, \d+, \d+, 0\.0000\);")

    def test_dashboard_spec(self):
        self.assertEqual(compute_dashboard_spec((0, 0, 1920, 1050)), (1680, 945, False))
        width, height, compact = compute_dashboard_spec((0, 0, 1366, 728))
        self.assertEqual((width, height), (1342, 704))
        self.assertTrue(compact)
        width, height, compact = compute_dashboard_spec((0, 0, 1280, 800))
        self.assertTrue(compact)

    def test_home_insets(self):
        self.assertEqual(
            home_insets((0, 0, 1920, 1080), (0, 40, 1920, 1040)), (40, 0, 0, 0)
        )
        self.assertEqual(
            home_insets((0, 0, 1920, 1080), (0, 0, 1920, 1040)), (0, 40, 0, 0)
        )
        self.assertEqual(
            home_insets((1920, 0, 1920, 1080), (1920, 40, 1920, 1040)), (40, 0, 0, 0)
        )

    def test_layout_constants(self):
        self.assertEqual(MINI_LAYOUTS, ("panorama", "portrait", "compact"))
        self.assertEqual(MINI_SIZES["panorama"], (570, 232))
        for card_id in ("clock", "media", "screentime", "mail", "focus", "topapps", "topsites", "dayprogress"):
            self.assertIn(card_id, CARD_HEIGHTS)
        self.assertTrue(callable(DashboardView))
        self.assertTrue(callable(HomeView))

    def test_cli_parser(self):
        from manzar_dashboard.app import build_cli_parser

        ns = build_cli_parser().parse_args(["--layout", "panorama", "--home", "--settings", "--tab", "widgets"])
        self.assertEqual(ns.layout, "panorama")
        self.assertTrue(ns.home)
        self.assertFalse(ns.window)
        self.assertTrue(ns.settings)
        self.assertEqual(ns.tab, "widgets")
        ns = build_cli_parser().parse_args(["--window", "--hide"])
        self.assertTrue(ns.window)
        self.assertTrue(ns.hide)


if __name__ == "__main__":
    unittest.main(verbosity=2)
