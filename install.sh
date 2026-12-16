#!/usr/bin/env bash
# Install Manzar Dashboard for the current user — no root required.
#
#   ./install.sh            install launcher, icons and application menu entry
#   ./install.sh --uninstall
#
# Everything is installed under ~/.local and can be removed with ./uninstall.sh.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "${1:-}" = "--uninstall" ] || [ "${1:-}" = "uninstall" ]; then
    exec "${PROJECT_DIR}/uninstall.sh"
fi
if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    cat <<'EOF'
Install Manzar Dashboard for the current user — no root required.

  ./install.sh            install launcher, icons and application menu entry
  ./install.sh --uninstall

Everything is installed under ~/.local and can be removed with ./uninstall.sh.
EOF
    exit 0
fi

LAUNCHER="${PROJECT_DIR}/manzar"
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
BIN_DIR="${HOME}/.local/bin"
APPS_DIR="${DATA_HOME}/applications"
ICONS_DIR="${DATA_HOME}/icons/hicolor"
DESKTOP_FILE="${APPS_DIR}/manzar-dashboard.desktop"

chmod +x "${LAUNCHER}" "${PROJECT_DIR}/install.sh" "${PROJECT_DIR}/uninstall.sh" 2>/dev/null || true

# 1. Launcher on PATH (symlink; the launcher resolves its own real path).
mkdir -p "${BIN_DIR}"
ln -sfn "${LAUNCHER}" "${BIN_DIR}/manzar"
echo "Launcher:      ${BIN_DIR}/manzar -> ${LAUNCHER}"

# 2. Application icons for the menu, tray and notifications.
for size in 22 24 32 48 64 128 256; do
    src="${PROJECT_DIR}/assets/icons/hicolor/${size}x${size}/apps/manzar.png"
    dst="${ICONS_DIR}/${size}x${size}/apps/manzar.png"
    if [ -f "${src}" ]; then
        mkdir -p "$(dirname "${dst}")"
        install -m 0644 "${src}" "${dst}"
    fi
done
echo "Icons:         ${ICONS_DIR}"

# 3. Application menu entry (Desktop Entry spec quoting for Exec=).
mkdir -p "${APPS_DIR}"
escaped_exec="$(printf '%s' "${LAUNCHER}" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/`/\\`/g' -e 's/\$/\\$/g' -e 's/%/%%/g')"
cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Manzar Dashboard
Name[ur]=منظر ڈیش بورڈ
GenericName=Desktop Dashboard
Comment=Calm desktop dashboard: clock, weather, prayer times, media, top apps and websites
Comment[ur]=پرسکون ڈیسک ٹاپ ڈیش بورڈ: گھڑی، موسم، اوقاتِ نماز، میڈیا، روزمرہ ایپس اور ویب سائٹس
Exec="${escaped_exec}"
Path=${PROJECT_DIR}
Icon=manzar
Terminal=false
Categories=Utility;
Keywords=dashboard;home screen;clock;weather;prayer;apps;websites;
StartupNotify=false
EOF
chmod 0644 "${DESKTOP_FILE}"
echo "Menu entry:    ${DESKTOP_FILE}"

# 4. Refresh desktop and icon caches when the tools are available.
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "${APPS_DIR}" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t "${ICONS_DIR}" 2>/dev/null || true
fi

case ":${PATH}:" in
    *":${BIN_DIR}:"*) ;;
    *)
        echo
        echo "Note: ${BIN_DIR} is not on your PATH. Either add it to PATH or run ${LAUNCHER} directly."
        ;;
esac

cat <<EOF

Manzar Dashboard is installed.

Start it:              manzar
Start on the desktop:  manzar --home     (home-screen mode, replaces the wallpaper)
Back to a window:      manzar --window
Hide to the tray:      manzar --hide

In the app: right-click the dashboard → Settings and widgets… (or tray icon → Settings…):
  • Widgets tab   → pin daily-use apps and add custom websites
  • Appearance    → enable "Home screen mode" and "Start with login"

To remove it later:    ${PROJECT_DIR}/uninstall.sh   (add --purge to delete your settings too)
EOF
