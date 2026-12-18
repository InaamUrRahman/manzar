# Manzar Dashboard

[![CI](https://github.com/InaamUrRahman/manzar/actions/workflows/ci.yml/badge.svg)](https://github.com/InaamUrRahman/manzar/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

**Manzar** is a calm, customizable desktop dashboard for Linux Mint Cinnamon, built with Python 3 and GTK 3. It can run as a normal floating dashboard or as a desktop-layer home screen behind your application windows.

منظر لینکس منٹ Cinnamon کے لیے ایک قابلِ تخصیص ڈیسک ٹاپ ڈیش بورڈ ہے۔ اسے عام فلوٹنگ ونڈو یا ڈیسک ٹاپ وال پیپر کی جگہ پس منظر میں چلنے والی ہوم اسکرین کے طور پر استعمال کیا جا سکتا ہے۔

## Features / خصوصیات

- Clock, date, weather and seven-day forecast.
- Prayer times (AlAdhan), configurable city and calculation method.
- Today's screen time by foreground app, plus a **Top apps** list.
- Today's browser history from Firefox and Chromium-family browsers in **Top websites**.
- Pin up to **6 daily-use apps**. Click a row to focus its running window or launch it.
- Add up to **5 custom websites**. Click a row to open it in your default browser.
- Media controls, adjustable focus timer with notifications, day progress, optional email widget, colors and dark/light themes.
- Full dashboard and three small layouts: panorama, portrait and compact.
- Optional home-screen mode and Cinnamon login autostart.
- App shortcuts and websites are stored locally in the user's Manzar settings file.

## Requirements

- Linux Mint 22.x / Cinnamon (or another GTK 3 desktop session)
- Python 3.10+ and PyGObject for GTK 3
- `wmctrl` for foreground-app tracking/window focusing
- Optional: Ayatana AppIndicator for the tray icon; a Secret Service keyring for secure email-password storage

On Linux Mint, install the runtime packages if needed:

```sh
sudo apt update
sudo apt install python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 wmctrl
```

Optional packages enable extra widgets:

```sh
# Tray icon:
sudo apt install gir1.2-ayatanaappindicator3-0.1
# Desktop notifications for the focus timer:
sudo apt install gir1.2-notify-0.7
# Keyring storage for the optional email widget:
sudo apt install gir1.2-secret-1
```

Without the keyring, mail passwords fall back to a `0600` file under the Manzar data directory.

Manzar uses Python's standard library and GTK bindings; it does not require pip packages. GTK, wmctrl, and Cinnamon components are supplied by the operating system.

## Install for your user

Clone the repository and run the installer:

```sh
git clone https://github.com/InaamUrRahman/manzar.git
cd manzar
./install.sh
```

This creates `~/.local/bin/manzar`, installs the app icon and menu entry under `~/.local/share`, and does not require root. If `~/.local/bin` is not on `PATH`, launch the project file directly or add that directory to `PATH`.

```sh
manzar                 # open the dashboard
manzar --home          # enable home-screen mode
manzar --window        # return to the floating dashboard
manzar --hide          # hide it to the tray (if tray support is available)
manzar --settings --tab widgets
manzar --version
```

You can also run `./manzar` directly from the project directory. A right-click on the dashboard opens its menu; Settings are also available from the tray icon when supported.

### Home screen and login startup

Open **Settings → Appearance** and enable **Home screen mode** to put Manzar on the desktop layer behind normal windows. Enable **Start with login** to start it automatically in your Cinnamon session. The command-line equivalent for home-screen mode is `manzar --home`. Mini layouts are floating windows and therefore turn home-screen mode off.

Home-screen mode replaces the visible wallpaper area with the Manzar dashboard. It does not remove or change your wallpaper settings; disabling home-screen mode reveals the wallpaper again.

## Pin daily-use apps and websites

Open **Settings → Widgets** or use the **+** button on the relevant card:

- **Pinned app shortcuts:** search the installed-app list and add up to six apps. A click opens the app or focuses its existing window. Pinned apps appear before tracked apps in **Top apps**.
- **Custom websites:** enter a name (optional) and address, for example `youtube.com`. Manzar adds `https://` when no scheme is given and accepts only HTTP(S) addresses. Up to five sites can be pinned; they appear before browser-history sites in **Top websites**.
- Remove or manage entries from the same Widgets settings section. Right-click a card for its add/manage shortcuts.

Screen-time information and browser history are read locally. Manzar does not upload app usage or browser history. The weather and prayer-time widgets make requests to their respective public services when they refresh.

## Focus timer

The Focus timer card starts with a 25-minute focus session and a 5-minute break. Use the **−** and **+** buttons on the card, or **Settings → Widgets → Focus timer lengths**, to change the active length: focus sessions adjust in 5-minute steps from 5 to 120 minutes, and breaks in 1-minute steps from 1 to 60 minutes. Completed focus sessions are counted for today.

## Settings and data locations

- Settings: `~/.config/manzar-dashboard/settings.json`
- App usage data: `~/.local/share/manzar-dashboard/`
- Cache: `~/.cache/manzar-dashboard/`
- Login autostart entry: `~/.config/autostart/manzar-dashboard.desktop`

The `MANZAR_CONFIG_DIR`, `MANZAR_DATA_DIR` and `MANZAR_CACHE_DIR` environment variables can override the corresponding app directories, which is useful for isolated testing.

## Uninstall

```sh
./uninstall.sh          # remove launcher, menu entry, icons and autostart; keep settings/data
./uninstall.sh --purge  # also remove Manzar settings, data and cache
```

The uninstall script leaves the project directory intact. It only removes the Manzar-specific desktop entry, icons and symlink created by the installer.

## Development and tests

Run the unit tests without a display:

```sh
env -u DISPLAY python3 -m unittest discover -s tests -v
python3 -m compileall -q manzar_dashboard
```

The GUI uses GTK 3 / PyGObject. The code is organized under `manzar_dashboard/` with UI widgets, dialogs, services and configuration separated into modules.

CI runs the tests, byte-compiles the package, checks the shell scripts and validates the installed desktop entry on every push. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for development setup, and [`CHANGELOG.md`](CHANGELOG.md) for release history.

## License

Manzar Dashboard is distributed under the MIT License. See [`LICENSE`](LICENSE) for the full text.
