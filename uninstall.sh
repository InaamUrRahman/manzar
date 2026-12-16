#!/usr/bin/env bash
# Remove the per-user installation created by install.sh.
#
#   ./uninstall.sh          remove launcher, menu entry, icons and autostart
#   ./uninstall.sh --purge  also delete settings, data and cache
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PURGE=0
for arg in "$@"; do
    case "${arg}" in
        --purge) PURGE=1 ;;
        -h|--help)
            cat <<'EOF'
Remove the per-user installation created by install.sh.

  ./uninstall.sh          remove launcher, menu entry, icons and autostart
  ./uninstall.sh --purge  also delete settings, data and cache
EOF
            exit 0
            ;;
        *)
            echo "Unknown option: ${arg} (try --help)" >&2
            exit 2
            ;;
    esac
done

BIN_DIR="${HOME}/.local/bin"
DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-${HOME}/.config}"
CACHE_HOME="${XDG_CACHE_HOME:-${HOME}/.cache}"
APPS_DIR="${DATA_HOME}/applications"
ICONS_DIR="${DATA_HOME}/icons/hicolor"
DESKTOP_FILE="${APPS_DIR}/asad-dashboard.desktop"
LAUNCHER_LINK="${BIN_DIR}/asad"

# 1. Launcher symlink — only remove it if it points at this project.
if [ -L "${LAUNCHER_LINK}" ]; then
    target="$(readlink "${LAUNCHER_LINK}" || true)"
    case "${target}" in
        *"/asad-dashboard/asad")
            rm -f "${LAUNCHER_LINK}"
            echo "Removed launcher: ${LAUNCHER_LINK}"
            ;;
        *)
            echo "Left ${LAUNCHER_LINK} alone (it points to ${target})."
            ;;
    esac
fi

# 2. Menu entry and icons.
rm -f "${DESKTOP_FILE}"
for size in 22 24 32 48 64 128 256; do
    rm -f "${ICONS_DIR}/${size}x${size}/apps/asad.png"
done
echo "Removed menu entry and icons."

# 3. Autostart entry written by Settings → Start with login.
rm -f "${CONFIG_HOME}/autostart/asad-dashboard.desktop"
echo "Removed autostart entry (if present)."

# 4. Settings, data and cache.
if [ "${PURGE}" -eq 1 ]; then
    rm -rf "${CONFIG_HOME}/asad-dashboard" "${DATA_HOME}/asad-dashboard" "${CACHE_HOME}/asad-dashboard"
    echo "Purged settings, data and cache."
else
    echo "Kept settings in ${CONFIG_HOME}/asad-dashboard (use --purge to delete them)."
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "${APPS_DIR}" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t "${ICONS_DIR}" 2>/dev/null || true
fi

echo "Done. The project folder (${PROJECT_DIR}) was not touched."
