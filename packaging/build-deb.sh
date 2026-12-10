#!/usr/bin/env bash
# Build a Debian/Ubuntu/Linux Mint package: dist/everything-linux_<version>_all.deb
# Usage: packaging/build-deb.sh [version]   (default: 1.0.0, or $VERSION)
set -euo pipefail

VERSION="${1:-${VERSION:-1.0.0}}"
VERSION="${VERSION#v}"
PKG="everything-linux"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="$ROOT/dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
chmod 755 "$STAGE"
umask 022

APP="$STAGE/usr/share/$PKG"
install -d "$APP" "$STAGE/usr/bin" "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps" \
    "$STAGE/usr/share/icons/hicolor/256x256/apps" \
    "$STAGE/usr/share/doc/$PKG" "$STAGE/DEBIAN"

install -m 755 "$ROOT/everything.py" "$APP/everything.py"
install -m 644 "$ROOT/everything-linux.png" "$APP/everything-linux.png"
install -m 644 "$ROOT/everything-linux.svg" "$APP/everything-linux.svg"
install -m 644 "$ROOT/everything-linux.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/$PKG.svg"
install -m 644 "$ROOT/everything-linux.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/$PKG.png"
install -m 644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/$PKG/copyright"
ln -s "../share/$PKG/everything.py" "$STAGE/usr/bin/$PKG"

cat > "$STAGE/usr/share/applications/$PKG.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Everything
GenericName=Fast File Search
Comment=Instant file and folder search across all drives (powered by plocate)
Exec=/usr/bin/$PKG
Icon=$PKG
Terminal=false
Categories=Utility;Filesystem;Core;
StartupNotify=true
StartupWMClass=everything.py
Keywords=search;find;files;folders;everything;plocate;
EOF

SIZE_KB="$(du -sk "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.8), python3-gi, gir1.2-gtk-3.0, plocate, librsvg2-common
Installed-Size: $SIZE_KB
Maintainer: 464david464 <464david464@users.noreply.github.com>
Homepage: https://github.com/464david464/everything-linux
Description: Instant file and folder search across all drives
 A fast desktop search app for Linux in the spirit of voidtools Everything.
 Powered by plocate and built with Python + GTK3. English and Hebrew UI.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
exit 0
EOF
cp "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"

mkdir -p "$DIST"
OUT="$DIST/${PKG}_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT" >/dev/null
echo "Built: $OUT"
