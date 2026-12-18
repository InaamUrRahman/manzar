# Changelog

All notable changes to Manzar are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Adjustable focus timer: focus sessions from 5 to 120 minutes (5-minute steps) and breaks from 1 to 60 minutes (1-minute steps), adjustable from the card's − / + buttons or **Settings → Widgets**.
- GitHub Actions CI running unit tests, byte-compilation, shell syntax checks and desktop-entry validation.
- Issue templates, pull-request template, contributing guide, code of conduct and security policy.
- This changelog.

### Changed

- Dashboard background transparency now spans 0–100% (previously a minimum of 25%), and a stored value of `0` is applied correctly instead of falling back to 100%.
- `manzar --version` now reads the version from the package instead of duplicating it in the entry point.
- Expanded README requirements to cover optional GTK typelibs for notifications, keyring and tray support.

## [1.0.0] — 2026-12-16

### Added

- Desktop-layer home screen and floating dashboard modes for Linux Mint Cinnamon.
- Clock, date, weather with seven-day forecast, and prayer times.
- Today's screen time, top apps and top websites from local data.
- Up to six pinned apps and five custom websites.
- Media controls, focus timer, day progress and optional mail widget.
- Four layouts: dashboard, panorama, portrait and compact.
- Light/dark themes, accent colours and configurable widget visibility.
- Settings dialog, tray menu, CLI flags, user-level installer and uninstaller.
- English and Urdu interface text and documentation.

[Unreleased]: https://github.com/InaamUrRahman/manzar/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/InaamUrRahman/manzar/releases/tag/v1.0.0
