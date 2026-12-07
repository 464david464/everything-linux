#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/everything-linux"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
BIN_DIR="$HOME/.local/bin"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/everything-linux"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

echo "==> Uninstalling Everything Linux..."

rm -rf "$INSTALL_DIR" "$CACHE_DIR"
rm -f "$BIN_DIR/everything-linux"
rm -f "$APPS_DIR/everything-linux.desktop"
rm -f "$DESKTOP_DIR/everything-linux.desktop"
update-desktop-database "$APPS_DIR" 2>/dev/null || true

echo "==> Everything Linux has been removed."
