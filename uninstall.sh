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
DESKTOP_FILE="${APPS_DIR}/manzar-dashboard.desktop"
LAUNCHER_LINK="${BIN_DIR}/manzar"

# 1. Launcher symlink — only remove it if it resolves to this project's launcher.
if [ -L "${LAUNCHER_LINK}" ]; then
    target="$(readlink -f "${LAUNCHER_LINK}" 2>/dev/null || true)"
    expected="$(readlink -f "${PROJECT_DIR}/manzar" 2>/dev/null || true)"
    if [ -n "${target}" ] && [ "${target}" = "${expected}" ]; then
        rm -f "${LAUNCHER_LINK}"
        echo "Removed launcher: ${LAUNCHER_LINK}"
    else
        echo "Left ${LAUNCHER_LINK} alone (it points to ${target:-an unknown target})."
    fi
fi

# 2. Menu entry and icons.
rm -f "${DESKTOP_FILE}"
for size in 22 24 32 48 64 128 256; do
    rm -f "${ICONS_DIR}/${size}x${size}/apps/manzar.png"
done
echo "Removed menu entry and icons."

# 3. Autostart entry written by Settings → Start with login.
rm -f "${CONFIG_HOME}/autostart/manzar-dashboard.desktop"
echo "Removed autostart entry (if present)."

# 4. Settings, data and cache.
if [ "${PURGE}" -eq 1 ]; then
    rm -rf "${CONFIG_HOME}/manzar-dashboard" "${DATA_HOME}/manzar-dashboard" "${CACHE_HOME}/manzar-dashboard"
    echo "Purged settings, data and cache."
else
    echo "Kept settings in ${CONFIG_HOME}/manzar-dashboard (use --purge to delete them)."
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "${APPS_DIR}" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t "${ICONS_DIR}" 2>/dev/null || true
fi

echo "Done. The project folder (${PROJECT_DIR}) was not touched."
