# Contributing to Manzar

Thanks for your interest in Manzar. Bug reports, feature ideas, translations, documentation fixes and code contributions are all welcome.

## Before you start

- Search [existing issues](https://github.com/InaamUrRahman/manzar/issues) to avoid duplicates.
- For a larger change, open an issue first so we can agree on the approach.
- Keep the app dependency-light: Python standard library plus PyGObject/GTK 3. Avoid adding pip-only runtime dependencies.

## Development setup

Manzar runs from the repository without building or installing:

```sh
git clone https://github.com/InaamUrRahman/manzar.git
cd manzar
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 wmctrl
./manzar
```

Optional integrations use `gir1.2-secret-1` (mail passwords in the keyring), `gir1.2-notify-0.7` (desktop notifications) and `gir1.2-ayatanaappindicator3-0.1` (tray icon).

Use isolated directories when testing so your real settings are untouched:

```sh
MANZAR_CONFIG_DIR=/tmp/manzar-config \
MANZAR_DATA_DIR=/tmp/manzar-data \
MANZAR_CACHE_DIR=/tmp/manzar-cache \
./manzar --window
```

## Tests

The unit tests do not need a display:

```sh
env -u DISPLAY python3 -m unittest discover -s tests -v
python3 -m compileall -q manzar_dashboard
bash -n install.sh uninstall.sh manzar
```

CI runs the same checks on every push and pull request. Please add a test for new configuration or service logic when practical.

## Code layout

- `manzar_dashboard/app.py` — application, window modes, settings integration
- `manzar_dashboard/config.py` — settings store, defaults, autostart
- `manzar_dashboard/widgets/` — dashboard cards and drawing helpers
- `manzar_dashboard/dialogs/` — settings, add-app and add-site dialogs
- `manzar_dashboard/services/` — local data readers (apps, sites, weather, prayer, mail, media, usage)
- `tests/` — non-GUI unit tests

Match the surrounding style: four-space indentation, type-light Python, GTK widgets built in code, user-facing strings in English with Urdu where the existing UI already does so.

## Pull requests

- Keep each pull request focused; separate refactors from behaviour changes.
- Describe what changed, why, and how you tested it.
- Update `README.md` and `CHANGELOG.md` for user-visible changes.
- Do not commit generated files (`__pycache__`, screenshots of your own desktop, personal settings).

## Reporting security issues

Please do not open a public issue for security problems. See [`SECURITY.md`](SECURITY.md).

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
