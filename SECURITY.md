# Security Policy

## Supported versions

Security fixes are applied to the latest release on the `main` branch.

## Reporting a vulnerability

Please **do not** open a public issue for a security problem.

Use GitHub's private reporting flow: go to the repository's **Security** tab and choose **Report a vulnerability**. If that is unavailable, contact the maintainer through the [GitHub profile](https://github.com/InaamUrRahman) and ask for a private channel.

Please include:

- A description of the issue and its impact.
- Steps to reproduce, or a minimal proof of concept.
- The Manzar version (`manzar --version`) and your distribution/desktop.

You can expect an initial response within about a week. Please allow time for a fix before disclosing the issue publicly.

## Scope

Manzar runs entirely as your user and stores settings under your home directory. Areas of particular interest:

- The email widget and password storage (libsecret, with a `0600` fallback file).
- URL handling for custom websites and app launching.
- Installer and uninstaller scripts.
- Any code that reads or writes files outside the documented Manzar directories.

## Data and privacy

App usage, screentime and browser history are processed locally and are not uploaded. Weather and prayer-time widgets contact their public APIs; email credentials are only used to connect to your configured mail server.
