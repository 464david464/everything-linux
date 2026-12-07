#!/usr/bin/env bash
set -euo pipefail

REPO_RAW_BASE="https://raw.githubusercontent.com/464david464/everything-linux/main"
INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/everything-linux"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
BIN_DIR="$HOME/.local/bin"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/everything-linux"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

echo "==> Installing Everything Linux..."

# 1. Check dependencies (plocate + Python 3 + GTK3 + SVG loader)
NEED_PLOCATE=0
NEED_GTK=0
NEED_SVG=0

if ! command -v plocate >/dev/null 2>&1 || { ! command -v updatedb.plocate >/dev/null 2>&1 && ! command -v updatedb >/dev/null 2>&1; }; then
    NEED_PLOCATE=1
fi
if ! python3 -c "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" >/dev/null 2>&1; then
    NEED_GTK=1
fi
if ! python3 -c "import gi; gi.require_version('GdkPixbuf', '2.0'); from gi.repository import GdkPixbuf; l = GdkPixbuf.PixbufLoader.new_with_type('svg')" >/dev/null 2>&1; then
    NEED_SVG=1
fi

if [ "$NEED_PLOCATE" -eq 1 ] || [ "$NEED_GTK" -eq 1 ] || [ "$NEED_SVG" -eq 1 ]; then
    if command -v apt-get >/dev/null 2>&1; then
        PKGS=()
        [ "$NEED_PLOCATE" -eq 1 ] && PKGS+=("plocate")
        [ "$NEED_GTK" -eq 1 ] && PKGS+=("python3-gi" "gir1.2-gtk-3.0")
        [ "$NEED_SVG" -eq 1 ] && PKGS+=("librsvg2-common")
        echo "==> Installing missing packages via apt: ${PKGS[*]}"
        if [ -r /dev/tty ]; then
            sudo apt-get update && sudo apt-get install -y "${PKGS[@]}" </dev/tty
        else
            echo "Please install required packages first: sudo apt update && sudo apt install -y ${PKGS[*]}"
            exit 1
        fi
    elif command -v pacman >/dev/null 2>&1; then
        PKGS=()
        [ "$NEED_PLOCATE" -eq 1 ] && PKGS+=("plocate")
        [ "$NEED_GTK" -eq 1 ] && PKGS+=("python-gobject" "gtk3")
        [ "$NEED_SVG" -eq 1 ] && PKGS+=("librsvg")
        echo "==> Installing missing packages via pacman: ${PKGS[*]}"
        if [ -r /dev/tty ]; then
            sudo pacman -S --needed --noconfirm "${PKGS[@]}" </dev/tty
        else
            echo "Please install required packages first: sudo pacman -S --needed ${PKGS[*]}"
            exit 1
        fi
    elif command -v dnf >/dev/null 2>&1; then
        PKGS=()
        [ "$NEED_PLOCATE" -eq 1 ] && PKGS+=("plocate")
        [ "$NEED_GTK" -eq 1 ] && PKGS+=("python3-gobject" "gtk3")
        [ "$NEED_SVG" -eq 1 ] && PKGS+=("librsvg2")
        echo "==> Installing missing packages via dnf: ${PKGS[*]}"
        if [ -r /dev/tty ]; then
            sudo dnf install -y "${PKGS[@]}" </dev/tty
        else
            echo "Please install required packages first: sudo dnf install -y ${PKGS[*]}"
            exit 1
        fi
    else
        echo "Please install plocate, python-gobject (PyGObject), gtk3, and librsvg, then re-run."
        exit 1
    fi
fi

mkdir -p "$INSTALL_DIR" "$APPS_DIR" "$BIN_DIR" "$CACHE_DIR"

# 2. Copy from local repo if present, otherwise download from GitHub
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/everything.py" ]; then
    echo "==> Installing from local directory: $SCRIPT_DIR"
    cp -f "$SCRIPT_DIR/everything.py" "$INSTALL_DIR/everything.py"
    cp -f "$SCRIPT_DIR/everything-linux.png" "$INSTALL_DIR/everything-linux.png"
    cp -f "$SCRIPT_DIR/everything-linux.svg" "$INSTALL_DIR/everything-linux.svg"
    [ -f "$SCRIPT_DIR/uninstall.sh" ] && cp -f "$SCRIPT_DIR/uninstall.sh" "$INSTALL_DIR/uninstall.sh"
else
    echo "==> Downloading files from GitHub..."
    curl -fsSL "$REPO_RAW_BASE/everything.py" -o "$INSTALL_DIR/everything.py"
    curl -fsSL "$REPO_RAW_BASE/everything-linux.png" -o "$INSTALL_DIR/everything-linux.png"
    curl -fsSL "$REPO_RAW_BASE/everything-linux.svg" -o "$INSTALL_DIR/everything-linux.svg"
    curl -fsSL "$REPO_RAW_BASE/uninstall.sh" -o "$INSTALL_DIR/uninstall.sh" || true
fi

chmod +x "$INSTALL_DIR/everything.py"
[ -f "$INSTALL_DIR/uninstall.sh" ] && chmod +x "$INSTALL_DIR/uninstall.sh"
ln -sf "$INSTALL_DIR/everything.py" "$BIN_DIR/everything-linux"

# 3. Generate .desktop launcher dynamically for the current user
DESKTOP_CONTENT="[Desktop Entry]
Version=1.0
Type=Application
Name=Everything
GenericName=Fast File Search
Comment=Instant file and folder search across all drives (powered by plocate)
Exec=$INSTALL_DIR/everything.py
Icon=$INSTALL_DIR/everything-linux.png
Terminal=false
Categories=Utility;Filesystem;Core;
StartupNotify=true
StartupWMClass=everything.py
Keywords=search;find;files;folders;everything;plocate;
"

printf '%s' "$DESKTOP_CONTENT" > "$APPS_DIR/everything-linux.desktop"
chmod +x "$APPS_DIR/everything-linux.desktop"
update-desktop-database "$APPS_DIR" 2>/dev/null || true

if [ -d "$DESKTOP_DIR" ]; then
    printf '%s' "$DESKTOP_CONTENT" > "$DESKTOP_DIR/everything-linux.desktop"
    chmod +x "$DESKTOP_DIR/everything-linux.desktop"
    gio set "$DESKTOP_DIR/everything-linux.desktop" metadata::trusted true 2>/dev/null || true
fi

# 4. Build initial plocate database across all mounted drives
UPDATEDB_BIN="$(command -v updatedb.plocate || command -v updatedb || true)"
if [ -n "$UPDATEDB_BIN" ]; then
    PRUNE_FS="proc sysfs devtmpfs devpts tmpfs cgroup cgroup2 pstore securityfs debugfs tracefs hugetlbfs mqueue fusectl configfs binfmt_misc autofs rpc_pipefs nfs nfs4 cifs smbfs squashfs 9p drvfs"
    PRUNE_PATHS="/proc /sys /dev /run/lock /run/systemd /run/user /tmp /var/tmp /var/spool /var/cache /var/lib/docker /var/lib/containers /var/lib/os-prober /var/lib/ceph /home/.ecryptfs /var/lib/schroot /timeshift"
    PRUNE_NAMES=".git node_modules __pycache__ .cache .cargo .rustup .npm .gradle .venv"

    if [ -n "${WSL_DISTRO_NAME:-}" ] || [ -n "${WSL_INTEROP:-}" ] || grep -qiE "(microsoft|wsl)" /proc/version 2>/dev/null; then
        echo "==> WSL detected: skipping slow Windows /mnt mounts (9p/drvfs) for instant Linux indexing..."
        PRUNE_PATHS="$PRUNE_PATHS /mnt /mnt/wsl /mnt/wslg"
    else
        echo "==> Building initial file index (all mounted drives)..."
    fi

    "$UPDATEDB_BIN" -l no \
        --prune-bind-mounts no \
        --prunefs "$PRUNE_FS" \
        --prunepaths "$PRUNE_PATHS" \
        --prunenames "$PRUNE_NAMES" \
        -U / \
        -o "$CACHE_DIR/everything.db.tmp" && mv -f "$CACHE_DIR/everything.db.tmp" "$CACHE_DIR/everything.db"

    COUNT="$(plocate -d "$CACHE_DIR/everything.db" -c "" 2>/dev/null || echo "?")"
    echo "==> Indexed $COUNT files."
fi

echo ""
echo "Installation complete!"
echo "  - Desktop shortcut: $DESKTOP_DIR/everything-linux.desktop"
echo "  - App menu entry:   Everything"
echo "  - Terminal command: everything-linux"
