# Asad Dashboard

**Asad** is a calm, customizable desktop dashboard for Linux Mint Cinnamon, built with Python 3 and GTK 3. It can run as a normal floating dashboard or as a desktop-layer home screen behind your application windows.

اسد لینکس منٹ Cinnamon کے لیے ایک قابلِ تخصیص ڈیسک ٹاپ ڈیش بورڈ ہے۔ اسے عام فلوٹنگ ونڈو یا ڈیسک ٹاپ وال پیپر کی جگہ پس منظر میں چلنے والی ہوم اسکرین کے طور پر استعمال کیا جا سکتا ہے۔

## Features / خصوصیات

- Clock, date, weather and seven-day forecast.
- Prayer times (AlAdhan), configurable city and calculation method.
- Today's screen time by foreground app, plus a **Top apps** list.
- Today's browser history from Firefox and Chromium-family browsers in **Top websites**.
- Pin up to **6 daily-use apps**. Click a row to focus its running window or launch it.
- Add up to **5 custom websites**. Click a row to open it in your default browser.
- Media controls, focus timer, day progress, optional email widget, colors and dark/light themes.
- Full dashboard and three small layouts: panorama, portrait and compact.
- Optional home-screen mode and Cinnamon login autostart.
- App shortcuts and websites are stored locally in the user's Asad settings file.

## Requirements

- Linux Mint 22.x / Cinnamon (or another GTK 3 desktop session)
- Python 3.10+ and PyGObject for GTK 3
- `wmctrl` for foreground-app tracking/window focusing
- Optional: Ayatana AppIndicator for the tray icon; a Secret Service keyring for secure email-password storage

On Linux Mint, install the runtime packages if needed:

```sh
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 wmctrl
# Optional tray support:
sudo apt install gir1.2-ayatanaappindicator3-0.1
```

Asad uses Python's standard library and GTK bindings; it does not require pip packages. GTK, wmctrl, and Cinnamon components are supplied by the operating system.

## Install for your user

From this project folder:

```sh
./install.sh
```

This creates `~/.local/bin/asad`, installs the app icon and menu entry under `~/.local/share`, and does not require root. If `~/.local/bin` is not on `PATH`, launch the project file directly or add that directory to `PATH`.

```sh
asad                 # open the dashboard
asad --home          # enable home-screen mode
asad --window        # return to the floating dashboard
asad --hide          # hide it to the tray (if tray support is available)
asad --settings --tab widgets
asad --version
```

You can also run `./asad` directly from the project directory. A right-click on the dashboard opens its menu; Settings are also available from the tray icon when supported.

### Home screen and login startup

Open **Settings → Appearance** and enable **Home screen mode** to put Asad on the desktop layer behind normal windows. Enable **Start with login** to start it automatically in your Cinnamon session. The command-line equivalent for home-screen mode is `asad --home`. Mini layouts are floating windows and therefore turn home-screen mode off.

Home-screen mode replaces the visible wallpaper area with the Asad dashboard. It does not remove or change your wallpaper settings; disabling home-screen mode reveals the wallpaper again.

## Pin daily-use apps and websites

Open **Settings → Widgets** or use the **+** button on the relevant card:

- **Pinned app shortcuts:** search the installed-app list and add up to six apps. A click opens the app or focuses its existing window. Pinned apps appear before tracked apps in **Top apps**.
- **Custom websites:** enter a name (optional) and address, for example `youtube.com`. Asad adds `https://` when no scheme is given and accepts only HTTP(S) addresses. Up to five sites can be pinned; they appear before browser-history sites in **Top websites**.
- Remove or manage entries from the same Widgets settings section. Right-click a card for its add/manage shortcuts.

Screen-time information and browser history are read locally. Asad does not upload app usage or browser history. The weather and prayer-time widgets make requests to their respective public services when they refresh.

## Settings and data locations

- Settings: `~/.config/asad-dashboard/settings.json`
- App usage data: `~/.local/share/asad-dashboard/`
- Cache: `~/.cache/asad-dashboard/`
- Login autostart entry: `~/.config/autostart/asad-dashboard.desktop`

The `ASAD_CONFIG_DIR`, `ASAD_DATA_DIR` and `ASAD_CACHE_DIR` environment variables can override the corresponding app directories, which is useful for isolated testing.

## Uninstall

```sh
./uninstall.sh          # remove launcher, menu entry, icons and autostart; keep settings/data
./uninstall.sh --purge  # also remove Asad settings, data and cache
```

The uninstall script leaves the project directory intact. It only removes the Asad-specific desktop entry, icons and symlink created by the installer.

## Development and tests

Run the unit tests without a display:

```sh
env -u DISPLAY python3 -m unittest discover -s tests -v
python3 -m compileall -q asad_dashboard
```

The GUI uses GTK 3 / PyGObject. The code is organized under `asad_dashboard/` with UI widgets, dialogs, services and configuration separated into modules.

## License

Asad Dashboard is distributed under the MIT License. See [`LICENSE`](LICENSE) for the full text.
