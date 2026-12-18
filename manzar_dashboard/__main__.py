"""Entry point: ``python3 -m manzar_dashboard`` or the ``manzar`` launcher."""
from __future__ import annotations

import argparse
import sys

from . import __version__
from .app import LAYOUT_CHOICES, TAB_CHOICES, run
from .util import APP_NAME


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="manzar",
        description="Manzar — a calm desktop dashboard for Linux (GTK 3).",
    )
    parser.add_argument("--layout", choices=LAYOUT_CHOICES, help="switch to a layout and show it")
    parser.add_argument("--settings", action="store_true", help="open the settings dialog")
    parser.add_argument("--tab", choices=TAB_CHOICES, help="settings tab to open with --settings")
    parser.add_argument("--hide", action="store_true", help="hide the dashboard (keeps running in the tray)")
    parser.add_argument("--home", action="store_true", help="enable Home screen mode (replaces the desktop wallpaper)")
    parser.add_argument("--window", action="store_true", help="disable Home screen mode and show the floating dashboard")
    parser.add_argument("--version", action="version", version="%s %s" % (APP_NAME, __version__))
    args = parser.parse_args(argv)
    argv_out = [sys.argv[0]]
    if args.layout:
        argv_out += ["--layout", args.layout]
    if args.settings:
        argv_out.append("--settings")
    if args.tab:
        argv_out += ["--tab", args.tab]
    if args.hide:
        argv_out.append("--hide")
    if args.home:
        argv_out.append("--home")
    if args.window:
        argv_out.append("--window")
    return run(argv_out)


if __name__ == "__main__":
    raise SystemExit(main())
