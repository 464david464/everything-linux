#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Everything Linux — Modern Utilitarian Instant File Search
Inspired by voidtools Everything, refined with Linear & Raycast craft.
Powered by plocate (millisecond search across millions of files on all drives).
"""

import datetime
import html
import json
import os
import re
import shutil
import stat as stat_mod
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

APP_ID = "io.github.everything_linux.SearchApp"
APP_DIR = Path(__file__).resolve().parent
ICON_PNG = APP_DIR / "everything-linux.png"
ICON_SVG = APP_DIR / "everything-linux.svg"

HOME_DIR = Path.home()
HOME_STR = str(HOME_DIR)
CACHE_DIR = HOME_DIR / ".cache" / "everything-linux"
DB_PATH = CACHE_DIR / "everything.db"
RECENT_PATH = CACHE_DIR / "recent_searches.json"

MAX_RESULTS = 500
MAX_RECENT = 10

# Prune virtual/system-internal paths, keeping /media, /mnt, /run/media for native Linux drives.
# 9p and drvfs are excluded to prevent multi-minute hangs on slow WSL Windows mounts.
PRUNE_FS = (
    "proc sysfs devtmpfs devpts tmpfs cgroup cgroup2 pstore securityfs "
    "debugfs tracefs hugetlbfs mqueue fusectl configfs binfmt_misc autofs "
    "rpc_pipefs nfs nfs4 cifs smbfs squashfs 9p drvfs"
)
PRUNE_PATHS = (
    "/proc /sys /dev /run/lock /run/systemd /run/user /tmp /var/tmp "
    "/var/spool /var/cache /var/lib/docker /var/lib/containers "
    "/var/lib/os-prober /var/lib/ceph /home/.ecryptfs /var/lib/schroot /timeshift"
)
PRUNE_NAMES = ".git node_modules __pycache__ .cache .cargo .rustup .npm .gradle .venv"


def is_wsl() -> bool:
    if os.environ.get("WSL_DISTRO_NAME") or os.environ.get("WSL_INTEROP"):
        return True
    try:
        ver = Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
        return "microsoft" in ver or "wsl" in ver
    except Exception:
        return False

# File type category definitions
CATEGORY_SPECS = [
    ("all", "הכל", None, "Alt+1"),
    ("folders", "תיקיות", None, "Alt+2"),
    ("files", "קבצים", None, "Alt+3"),
    (
        "docs",
        "מסמכים",
        {
            "pdf", "doc", "docx", "odt", "rtf", "txt", "md", "markdown",
            "xls", "xlsx", "ods", "csv", "tsv", "ppt", "pptx", "odp",
            "epub", "djvu", "tex", "org", "pages", "numbers",
        },
        "Alt+4",
    ),
    (
        "images",
        "תמונות",
        {
            "png", "jpg", "jpeg", "webp", "svg", "gif", "bmp", "tif", "tiff",
            "ico", "heic", "heif", "avif", "raw", "cr2", "nef", "arw", "dng",
            "psd", "xcf", "ai", "eps",
        },
        "Alt+5",
    ),
    (
        "video",
        "וידאו",
        {
            "mp4", "mkv", "avi", "mov", "webm", "flv", "wmv", "m4v", "mpg",
            "mpeg", "ts", "m2ts", "3gp", "ogv", "vob", "srt", "ass",
        },
        "Alt+6",
    ),
    (
        "audio",
        "אודיו",
        {
            "mp3", "flac", "wav", "ogg", "m4a", "aac", "opus", "wma", "aiff",
            "alac", "mid", "midi", "m3u", "m3u8",
        },
        "Alt+7",
    ),
    (
        "code",
        "קוד",
        {
            "py", "js", "ts", "tsx", "jsx", "html", "htm", "css", "scss",
            "sass", "less", "json", "yaml", "yml", "toml", "xml", "sql",
            "sh", "bash", "zsh", "fish", "c", "cpp", "cc", "h", "hpp",
            "rs", "go", "java", "kt", "swift", "rb", "php", "lua", "r",
            "cs", "dart", "vue", "svelte", "ini", "conf", "cfg", "env",
            "dockerfile", "makefile",
        },
        "Alt+8",
    ),
    (
        "archives",
        "ארכיונים",
        {
            "zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar", "zst",
            "lz4", "deb", "rpm", "appimage", "iso", "img", "dmg", "cab",
            "flatpak", "snap",
        },
        "Alt+9",
    ),
]

CATEGORY_MAP = {key: exts for key, _label, exts, _shortcut in CATEGORY_SPECS}
CATEGORY_LABELS = {key: label for key, label, _exts, _shortcut in CATEGORY_SPECS}

POPULAR_EXTENSIONS = [
    "pdf", "docx", "xlsx", "txt",
    "png", "jpg", "svg", "webp",
    "mp4", "mkv", "mp3", "flac",
    "py", "js", "json", "sh",
    "zip", "tar.gz", "deb", "AppImage",
]

# Extension -> (icon_name, category_color_hex)
EXT_ICON_MAP = {
    "pdf": ("application-pdf", "#F87171"),
    "doc": ("x-office-document", "#60A5FA"),
    "docx": ("x-office-document", "#60A5FA"),
    "odt": ("x-office-document", "#60A5FA"),
    "txt": ("text-x-generic", "#94A3B8"),
    "md": ("text-markdown", "#94A3B8"),
    "xls": ("x-office-spreadsheet", "#34D399"),
    "xlsx": ("x-office-spreadsheet", "#34D399"),
    "csv": ("x-office-spreadsheet", "#34D399"),
    "ppt": ("x-office-presentation", "#FB923C"),
    "pptx": ("x-office-presentation", "#FB923C"),
    "png": ("image-x-generic", "#34D399"),
    "jpg": ("image-x-generic", "#34D399"),
    "jpeg": ("image-x-generic", "#34D399"),
    "webp": ("image-x-generic", "#34D399"),
    "svg": ("image-svg+xml", "#34D399"),
    "gif": ("image-x-generic", "#34D399"),
    "mp4": ("video-x-generic", "#C084FC"),
    "mkv": ("video-x-generic", "#C084FC"),
    "avi": ("video-x-generic", "#C084FC"),
    "mov": ("video-x-generic", "#C084FC"),
    "webm": ("video-x-generic", "#C084FC"),
    "mp3": ("audio-x-generic", "#F472B6"),
    "flac": ("audio-x-generic", "#F472B6"),
    "wav": ("audio-x-generic", "#F472B6"),
    "ogg": ("audio-x-generic", "#F472B6"),
    "m4a": ("audio-x-generic", "#F472B6"),
    "py": ("text-x-python", "#38BDF8"),
    "js": ("text-x-javascript", "#FACC15"),
    "ts": ("text-x-typescript", "#38BDF8"),
    "tsx": ("text-x-typescript", "#38BDF8"),
    "jsx": ("text-x-javascript", "#FACC15"),
    "html": ("text-html", "#FB923C"),
    "css": ("text-css", "#38BDF8"),
    "json": ("application-json", "#FBBF24"),
    "sh": ("application-x-executable", "#4ADE80"),
    "zip": ("package-x-generic", "#FB7185"),
    "tar": ("package-x-generic", "#FB7185"),
    "gz": ("package-x-generic", "#FB7185"),
    "7z": ("package-x-generic", "#FB7185"),
    "rar": ("package-x-generic", "#FB7185"),
    "deb": ("application-x-deb", "#FB7185"),
    "iso": ("application-x-cd-image", "#FB7185"),
    "appimage": ("application-x-executable", "#FB923C"),
    "desktop": ("application-x-desktop", "#94A3B8"),
}

CSS = b"""
/* === Modern Utilitarian Theme (Everything x Linear x Raycast) === */
window, window.background {
    background-color: #0D0F13;
    color: #ECEFF4;
    font-family: "Ubuntu", "Arimo", "DejaVu Sans", sans-serif;
}

/* Integrated Obsidian HeaderBar */
headerbar.modern-header,
headerbar.modern-header:backdrop {
    background-image: none;
    background-color: #11141A;
    border-top: none;
    border-left: none;
    border-right: none;
    border-bottom: 1px solid #1E232D;
    box-shadow: none;
    min-height: 44px;
    padding: 0 12px;
    transition: none;
}
headerbar.modern-header button.titlebutton {
    background-image: none;
    background-color: transparent;
    border: none;
    box-shadow: none;
    color: #7D8796;
    min-width: 26px;
    min-height: 26px;
    border-radius: 6px;
    padding: 2px;
    transition: none;
}
headerbar.modern-header button.titlebutton:hover {
    background-color: rgba(255, 255, 255, 0.08);
    color: #F8FAFC;
}
headerbar.modern-header button.titlebutton.close:hover {
    background-color: rgba(239, 68, 68, 0.25);
    color: #FCA5A5;
}
.brand-title {
    color: #F8FAFC;
    font-weight: 700;
    font-size: 14px;
    letter-spacing: 0.2px;
}
.index-count-pill {
    background-color: rgba(255, 255, 255, 0.05);
    color: #8B95A5;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 999px;
    padding: 2px 10px;
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}
.header-tool-btn {
    background-image: none;
    background-color: #181C24;
    color: #CBD5E1;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 7px;
    padding: 4px 10px;
    min-height: 26px;
    font-size: 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
    transition: all 120ms ease;
}
.header-tool-btn:hover {
    background-color: #202632;
    border-color: rgba(255, 255, 255, 0.16);
    color: #FFFFFF;
}
.header-tool-btn.scope-active {
    background-color: rgba(249, 115, 22, 0.14);
    border-color: rgba(249, 115, 22, 0.45);
    color: #FDBA74;
}
.icon-only-btn {
    padding: 4px 8px;
}

/* Command Palette Search Deck */
.command-deck {
    background-color: #11141A;
    padding: 10px 14px 8px 14px;
}
.search-shell {
    background-color: #171B22;
    border: 1px solid #2A313E;
    border-radius: 10px;
    padding: 3px 10px;
    min-height: 40px;
    box-shadow: none;
    transition: none;
}
.search-shell.focused {
    border: 1px solid #EA6A12;
    box-shadow: none;
}
.search-icon {
    color: #6E7889;
    margin-left: 6px;
    margin-right: 4px;
}
.search-shell.focused .search-icon {
    color: #FB923C;
}
entry.command-entry,
entry.command-entry:focus,
entry.command-entry:backdrop,
entry.command-entry:disabled {
    background-image: none;
    background-color: #171B22;
    border: none;
    border-color: transparent;
    box-shadow: none;
    outline: none;
    color: #F8FAFC;
    font-size: 15.5px;
    caret-color: #FB923C;
    padding: 4px 4px;
    min-height: 30px;
    transition: none;
}
.search-placeholder {
    color: #647082;
    font-size: 14.5px;
    padding: 0 6px;
}
entry.command-entry selection {
    background-color: rgba(249, 115, 22, 0.35);
    color: #FFFFFF;
}
.search-clear-btn {
    background-image: none;
    background-color: transparent;
    border: none;
    box-shadow: none;
    color: #6E7889;
    padding: 2px 6px;
    min-height: 22px;
    min-width: 22px;
    border-radius: 6px;
    font-size: 13px;
}
.search-clear-btn:hover {
    background-color: rgba(255, 255, 255, 0.07);
    color: #F8FAFC;
}
.latency-badge {
    background-color: rgba(255, 255, 255, 0.05);
    color: #8B95A5;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 6px;
    padding: 2px 7px;
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}
.kbd-chip {
    background-color: #1E232D;
    color: #94A3B8;
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-bottom-width: 2px;
    border-radius: 5px;
    padding: 1px 6px;
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    font-size: 10.5px;
}

/* Precision Filter Toolbar */
.filter-strip {
    background-color: #11141A;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    padding: 4px 14px 10px 14px;
}
.filter-pill {
    background-image: none;
    background-color: transparent;
    color: #8E98A8;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 3px 10px;
    min-height: 26px;
    font-size: 12.5px;
    font-weight: 500;
    box-shadow: none;
    transition: all 100ms ease;
}
.filter-pill:hover {
    background-color: rgba(255, 255, 255, 0.05);
    color: #E2E8F0;
}
.filter-pill:checked, .filter-pill.active-pill {
    background-color: rgba(249, 115, 22, 0.15);
    border-color: rgba(249, 115, 22, 0.45);
    color: #FDBA74;
    font-weight: 700;
}
.filter-sep {
    background-color: rgba(255, 255, 255, 0.08);
    min-width: 1px;
    margin: 4px 4px;
}
.ext-btn {
    background-image: none;
    background-color: #171B22;
    color: #9AA4B4;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 7px;
    padding: 3px 10px;
    min-height: 26px;
    font-size: 12px;
    box-shadow: none;
}
.ext-btn:hover {
    background-color: #1F2530;
    color: #F8FAFC;
    border-color: rgba(255, 255, 255, 0.16);
}
.ext-btn.active-pill {
    background-color: rgba(249, 115, 22, 0.16);
    border-color: rgba(249, 115, 22, 0.50);
    color: #FDBA74;
    font-weight: 700;
}
.reset-filter-btn {
    background-image: none;
    background-color: rgba(239, 68, 68, 0.10);
    color: #FCA5A5;
    border: 1px solid rgba(239, 68, 68, 0.25);
    border-radius: 7px;
    padding: 2px 9px;
    min-height: 24px;
    font-size: 11.5px;
    box-shadow: none;
}
.reset-filter-btn:hover {
    background-color: rgba(239, 68, 68, 0.20);
    color: #FFFFFF;
}

/* Recent Searches Compact Strip */
.recent-strip {
    background-color: #0F1218;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
    padding: 5px 14px;
}
.recent-title {
    color: #647082;
    font-size: 11.5px;
    font-weight: 600;
}
.recent-chip {
    background-image: none;
    background-color: #161A22;
    color: #B4BECE;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 999px;
    padding: 1px 10px;
    min-height: 22px;
    font-size: 11.5px;
    box-shadow: none;
}
.recent-chip:hover {
    background-color: #1E2430;
    border-color: rgba(249, 115, 22, 0.42);
    color: #FFFFFF;
}
.subtle-link-btn {
    background-image: none;
    background-color: transparent;
    color: #647082;
    border: none;
    box-shadow: none;
    font-size: 11.5px;
    padding: 1px 6px;
    min-height: 20px;
}
.subtle-link-btn:hover {
    color: #F87171;
}

/* Dense Modern Utilitarian TreeView */
scrolledwindow {
    background-color: #0D0F13;
    border: none;
}
scrolledwindow undershoot.top,
scrolledwindow undershoot.bottom,
scrolledwindow undershoot.left,
scrolledwindow undershoot.right,
scrolledwindow overshoot.top,
scrolledwindow overshoot.bottom {
    background-image: none;
    background-color: transparent;
}
treeview.results-tree {
    background-color: #0D0F13;
    color: #E5E9F0;
    font-size: 13px;
    -GtkTreeView-horizontal-separator: 8;
    -GtkTreeView-vertical-separator: 3;
}
treeview.results-tree:selected {
    background-color: rgba(249, 115, 22, 0.18);
    color: #FFFFFF;
}
treeview.results-tree:selected:focus {
    background-color: rgba(249, 115, 22, 0.24);
    color: #FFFFFF;
}
treeview.results-tree header button {
    background-image: none;
    background-color: #12151C;
    color: #7D8796;
    font-size: 11.5px;
    font-weight: 700;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    border-left: 1px solid rgba(255, 255, 255, 0.04);
    padding: 6px 10px;
    box-shadow: none;
}
treeview.results-tree header button:hover {
    background-color: #181C25;
    color: #CBD5E1;
}

/* Scrollbar Refinement */
scrollbar {
    background-color: #0D0F13;
    border: none;
}
scrollbar slider {
    background-color: rgba(255, 255, 255, 0.12);
    border-radius: 999px;
    min-width: 6px;
    min-height: 32px;
    margin: 2px;
}
scrollbar slider:hover {
    background-color: rgba(255, 255, 255, 0.24);
}

/* Popover Surfaces (Linear / Raycast Glass Menu) */
popover.modern-popover {
    background-color: #161A22;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.60);
    padding: 8px;
}
.popover-heading {
    color: #7D8796;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 6px 6px 6px;
}
.popover-item {
    background-image: none;
    background-color: transparent;
    color: #D8DEE9;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 26px;
    font-size: 12.5px;
    box-shadow: none;
}
.popover-item:hover {
    background-color: rgba(255, 255, 255, 0.07);
    color: #FFFFFF;
}
.popover-item.selected-item {
    background-color: rgba(249, 115, 22, 0.16);
    border-color: rgba(249, 115, 22, 0.40);
    color: #FDBA74;
    font-weight: 700;
}
.ext-chip {
    background-image: none;
    background-color: #1D222C;
    color: #CBD5E1;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px;
    padding: 3px 8px;
    min-height: 24px;
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    font-size: 11.5px;
    box-shadow: none;
}
.ext-chip:hover {
    background-color: rgba(249, 115, 22, 0.18);
    border-color: rgba(249, 115, 22, 0.45);
    color: #FDBA74;
}
entry.popover-entry {
    background-image: none;
    background-color: #0E1117;
    color: #F8FAFC;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 7px;
    padding: 5px 9px;
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    font-size: 12.5px;
}
entry.popover-entry:focus {
    border-color: rgba(249, 115, 22, 0.70);
}

/* Welcome & Empty States */
.empty-state-box {
    background-color: #0D0F13;
    padding: 36px;
}
.welcome-card {
    background-color: #12151C;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 14px;
    padding: 24px 28px;
}
.welcome-title {
    color: #F8FAFC;
    font-size: 16px;
    font-weight: 700;
}
.welcome-sub {
    color: #7D8796;
    font-size: 12.5px;
}
.tip-pill {
    background-color: #181C24;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 8px;
    padding: 7px 12px;
    color: #CBD5E1;
    font-size: 12px;
}
.tip-code {
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    color: #FDBA74;
    font-size: 11.5px;
    font-weight: 700;
}

/* Context Menu */
menu.modern-menu {
    background-color: #161A22;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px;
    padding: 4px;
}
menu.modern-menu menuitem {
    color: #E2E8F0;
    padding: 6px 12px;
    border-radius: 5px;
    font-size: 12.5px;
}
menu.modern-menu menuitem:hover {
    background-color: rgba(249, 115, 22, 0.20);
    color: #FFFFFF;
}

/* Footer Status & Action Bar */
.footer-bar {
    background-color: #11141A;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
    padding: 6px 14px;
    min-height: 30px;
}
.footer-status {
    color: #8B95A5;
    font-size: 12px;
}
.footer-hint {
    color: #6E7889;
    font-size: 11.5px;
}
.status-dot-ok {
    color: #34D399;
    font-size: 10px;
}
.status-dot-busy {
    color: #FB923C;
    font-size: 10px;
}
"""


def format_size(num_bytes: int) -> str:
    if num_bytes < 0:
        return "—"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    val = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        val /= 1024.0
        if val < 1024.0:
            return f"{val:.1f} {unit}"
    return f"{val:.1f} PB"


def format_mtime(ts: float) -> str:
    if ts <= 0:
        return "—"
    try:
        dt = datetime.datetime.fromtimestamp(ts)
        now = datetime.datetime.now()
        if dt.date() == now.date():
            return f"היום {dt.strftime('%H:%M')}"
        if dt.date() == (now - datetime.timedelta(days=1)).date():
            return f"אתמול {dt.strftime('%H:%M')}"
        if dt.year == now.year:
            return dt.strftime("%d/%m %H:%M")
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return "—"


def format_count_compact(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M קבצים"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K קבצים"
    return f"{n} קבצים"


def shorten_home(path_str: str) -> str:
    if path_str == HOME_STR:
        return "~"
    if path_str.startswith(HOME_STR + "/"):
        return "~" + path_str[len(HOME_STR):]
    return path_str


def highlight_name_markup(filename: str, tokens: list) -> str:
    escaped = html.escape(filename)
    clean_tokens = [
        t.replace("*", "").strip()
        for t in tokens
        if t.replace("*", "").strip() and len(t.replace("*", "").strip()) >= 1
    ]
    if not clean_tokens:
        return f'<span foreground="#F1F5F9" weight="600">{escaped}</span>'

    # Sort longest first to avoid partial overlap
    clean_tokens.sort(key=len, reverse=True)
    pattern = "|".join(re.escape(t) for t in clean_tokens[:4])
    try:
        rx = re.compile(f"({pattern})", re.IGNORECASE)
        parts = rx.split(filename)
        out = []
        for idx, part in enumerate(parts):
            if not part:
                continue
            ep = html.escape(part)
            if idx % 2 == 1:
                out.append(
                    f'<span foreground="#FDBA74" background="#432312" weight="700">{ep}</span>'
                )
            else:
                out.append(f'<span foreground="#F1F5F9" weight="600">{ep}</span>')
        return "".join(out)
    except Exception:
        return f'<span foreground="#F1F5F9" weight="600">{escaped}</span>'


VALID_EXT_RE = re.compile(r"^[a-z0-9]{1,8}$")


def classify_file_visuals(name: str, is_dir: bool):
    """Returns (icon_name, type_badge_markup, type_sort_key)."""
    if is_dir:
        return (
            "folder-yellow",
            '<span foreground="#FBBF24" weight="600">תיקייה</span>',
            "0_folder",
        )
    lower = name.lower()
    if lower.endswith(".tar.gz"):
        ext = "tar.gz"
    elif "." in lower and not lower.startswith("."):
        cand = lower.rsplit(".", 1)[-1]
        ext = cand if VALID_EXT_RE.match(cand) else ""
    elif "." in lower[1:]:
        cand = lower.rsplit(".", 1)[-1]
        ext = cand if VALID_EXT_RE.match(cand) else ""
    else:
        ext = ""

    if not ext:
        return (
            "text-x-generic",
            '<span foreground="#64748B">קובץ</span>',
            "z_file",
        )

    icon_name, color = EXT_ICON_MAP.get(ext, ("text-x-generic", "#94A3B8"))
    label = ext.upper()[:8]
    return (
        icon_name,
        f'<span foreground="{color}" weight="600">{html.escape(label)}</span>',
        f"1_{ext}",
    )


def discover_scopes() -> list:
    """Returns list of (label, path_or_empty, icon_emoji)."""
    scopes = [
        ("כל הכוננים במחשב", "", "💻"),
        ("תיקיית הבית (~)", HOME_STR, "🏠"),
    ]
    std_dirs = [
        ("שולחן עבודה (Desktop)", HOME_DIR / "Desktop", "🖥️"),
        ("הורדות (Downloads)", HOME_DIR / "Downloads", "⬇️"),
        ("מסמכים (Documents)", HOME_DIR / "Documents", "📄"),
        ("תמונות (Pictures)", HOME_DIR / "Pictures", "🖼️"),
        ("סרטונים (Videos)", HOME_DIR / "Videos", "🎬"),
        ("מוזיקה (Music)", HOME_DIR / "Music", "🎵"),
    ]
    for label, p, icon in std_dirs:
        if p.exists() and p.is_dir():
            scopes.append((label, str(p), icon))

    # Detect mounted secondary/external drives under /media, /mnt, /run/media
    drive_roots = []
    for base in (Path("/media"), Path("/mnt"), Path("/run/media")):
        if not base.exists():
            continue
        try:
            for child in sorted(base.iterdir()):
                if not child.is_dir():
                    continue
                # /media/<user>/<drive>
                if child.name == os.getenv("USER", "") or child.name == HOME_DIR.name:
                    for sub in sorted(child.iterdir()):
                        if sub.is_dir():
                            drive_roots.append((f"כונן: {sub.name}", str(sub), "💾"))
                else:
                    drive_roots.append((f"כונן: {child.name}", str(child), "💾"))
        except PermissionError:
            pass

    scopes.extend(drive_roots)
    return scopes


class EverythingWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Everything")
        self.set_default_size(1120, 700)
        self.set_position(Gtk.WindowPosition.CENTER)

        # Crisp app icon
        icon_file = ICON_PNG if ICON_PNG.exists() else ICON_SVG
        if icon_file.exists():
            try:
                self.set_icon_from_file(str(icon_file))
            except Exception:
                pass

        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        # App State
        self.active_category = "all"
        self.active_ext = ""  # e.g., "pdf"
        self.active_scope_path = ""  # "" = all drives
        self.active_scope_label = "כל הכוננים"
        self.hide_hidden = False

        self.search_timer_id = None
        self.recent_save_timer_id = None
        self.current_search_seq = 0
        self.active_proc = None
        self.is_indexing = False
        self.recent_searches = self.load_recent_searches()
        self.category_buttons = {}
        self.context_path = ""

        self.apply_css()
        self.build_ui()
        self.refresh_recent_bar()

        self.connect("key-press-event", self.on_window_key_press)

        GLib.idle_add(self.load_db_stats_async)
        GLib.idle_add(self.check_and_update_index, False)

    def apply_css(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        if screen:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
            )

    # -------------------- UI Construction --------------------

    def build_ui(self):
        Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL)

        # Custom Integrated CSD HeaderBar
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.get_style_context().add_class("modern-header")
        self.set_titlebar(header)

        # Brand identity on Start side (Right in RTL)
        brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon_file = ICON_PNG if ICON_PNG.exists() else ICON_SVG
        if icon_file.exists():
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon_file), 22, 22, True)
                brand_box.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            except Exception:
                pass

        title_lbl = Gtk.Label(label="Everything")
        title_lbl.get_style_context().add_class("brand-title")
        brand_box.pack_start(title_lbl, False, False, 0)

        self.index_count_lbl = Gtk.Label(label="מנוע plocate")
        self.index_count_lbl.get_style_context().add_class("index-count-pill")
        self.index_count_lbl.set_valign(Gtk.Align.CENTER)
        brand_box.pack_start(self.index_count_lbl, False, False, 0)
        header.pack_start(brand_box)

        # Scope Selector + Index Refresh on End side (Left in RTL)
        self.scope_btn = Gtk.MenuButton()
        self.scope_btn.get_style_context().add_class("header-tool-btn")
        self.scope_btn_label = Gtk.Label(label="📁  כל הכוננים  ▾")
        self.scope_btn.add(self.scope_btn_label)
        self.scope_btn.set_tooltip_text("סינון לפי כונן או תיקיית מקור")
        self.scope_popover = self.build_scope_popover()
        self.scope_btn.set_popover(self.scope_popover)
        header.pack_end(self.scope_btn)

        self.index_btn = Gtk.Button()
        self.index_btn.get_style_context().add_class("header-tool-btn")
        self.index_btn.get_style_context().add_class("icon-only-btn")
        self.index_btn.set_image(
            Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        )
        self.index_btn.set_tooltip_text("סרוק מחדש ועדכן את אינדקס כל הכוננים")
        self.index_btn.connect("clicked", lambda _b: self.check_and_update_index(True))
        header.pack_end(self.index_btn)

        # Root container
        main_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(main_vbox)

        # === Command Palette Search Deck ===
        cmd_deck = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        cmd_deck.get_style_context().add_class("command-deck")

        self.search_shell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.search_shell.get_style_context().add_class("search-shell")

        search_icon = Gtk.Image.new_from_icon_name("edit-find-symbolic", Gtk.IconSize.MENU)
        search_icon.get_style_context().add_class("search-icon")
        self.search_shell.pack_start(search_icon, False, False, 2)

        search_overlay = Gtk.Overlay()

        self.search_entry = Gtk.Entry()
        self.search_entry.get_style_context().add_class("command-entry")
        self.search_entry.set_has_frame(False)
        self.search_entry.set_alignment(1.0)
        self.search_entry.connect("changed", self.on_search_changed)
        self.search_entry.connect("activate", self.on_search_activate)
        self.search_entry.connect("focus-in-event", self._on_search_focus_in)
        self.search_entry.connect("focus-out-event", self._on_search_focus_out)
        self.search_entry.connect("key-press-event", self.on_search_entry_key_press)
        search_overlay.add(self.search_entry)

        self.search_placeholder = Gtk.Label(
            label="חפש קבצים ותיקיות בכל הכוננים...  (למשל: דוח, *.pdf, ext:mp4, folder:)"
        )
        self.search_placeholder.get_style_context().add_class("search-placeholder")
        self.search_placeholder.set_halign(Gtk.Align.START)
        self.search_placeholder.set_valign(Gtk.Align.CENTER)
        search_overlay.add_overlay(self.search_placeholder)
        search_overlay.set_overlay_pass_through(self.search_placeholder, True)

        self.search_shell.pack_start(search_overlay, True, True, 0)

        self.latency_badge = Gtk.Label(label="")
        self.latency_badge.get_style_context().add_class("latency-badge")
        self.latency_badge.set_valign(Gtk.Align.CENTER)
        self.latency_badge.set_no_show_all(True)
        self.search_shell.pack_end(self.latency_badge, False, False, 2)

        self.clear_search_btn = Gtk.Button(label="✕")
        self.clear_search_btn.get_style_context().add_class("search-clear-btn")
        self.clear_search_btn.set_valign(Gtk.Align.CENTER)
        self.clear_search_btn.set_tooltip_text("נקה חיפוש (Esc)")
        self.clear_search_btn.set_no_show_all(True)
        self.clear_search_btn.connect("clicked", self._on_clear_search_clicked)
        self.search_shell.pack_end(self.clear_search_btn, False, False, 0)

        self.kbd_hint_lbl = Gtk.Label(label="Ctrl+F")
        self.kbd_hint_lbl.get_style_context().add_class("kbd-chip")
        self.kbd_hint_lbl.set_valign(Gtk.Align.CENTER)
        self.search_shell.pack_end(self.kbd_hint_lbl, False, False, 2)

        cmd_deck.pack_start(self.search_shell, False, False, 0)
        main_vbox.pack_start(cmd_deck, False, False, 0)

        # === Precision Filter Bar (File Type / Folder Type / Exact Extension) ===
        filter_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        filter_strip.get_style_context().add_class("filter-strip")

        first_radio = None
        for key, label, _exts, shortcut in CATEGORY_SPECS:
            btn = Gtk.RadioButton.new_with_label_from_widget(first_radio, label)
            if first_radio is None:
                first_radio = btn
            btn.set_mode(False)  # Render as sleek pill button, not radio circle
            btn.get_style_context().add_class("filter-pill")
            btn.set_tooltip_text(f"סנן: {label} ({shortcut})")
            btn.connect("toggled", self.on_category_toggled, key)
            self.category_buttons[key] = btn
            filter_strip.pack_start(btn, False, False, 0)

        # Hairline separator
        sep = Gtk.Box()
        sep.get_style_context().add_class("filter-sep")
        filter_strip.pack_start(sep, False, False, 4)

        # Exact Extension Popover Button
        self.ext_btn = Gtk.MenuButton()
        self.ext_btn.get_style_context().add_class("ext-btn")
        self.ext_btn_label = Gtk.Label(label="סיומת: הכל ▾")
        self.ext_btn.add(self.ext_btn_label)
        self.ext_btn.set_tooltip_text("סינון לפי סיומת קובץ ספציפית (למשל .pdf, .mp4, .py)")
        self.ext_popover = self.build_ext_popover()
        self.ext_btn.set_popover(self.ext_popover)
        filter_strip.pack_start(self.ext_btn, False, False, 0)

        # Hide Hidden Files/Folders Toggle
        self.hidden_toggle = Gtk.ToggleButton(label="הסתר מוסתרים")
        self.hidden_toggle.get_style_context().add_class("filter-pill")
        self.hidden_toggle.set_tooltip_text("הסתר תיקיות וקבצים מוסתרים (המתחילים בנקודה)")
        self.hidden_toggle.connect("toggled", self.on_hidden_toggled)
        filter_strip.pack_start(self.hidden_toggle, False, False, 2)

        # Reset Filters Button (visible only when filters are active)
        self.reset_filters_btn = Gtk.Button(label="✕ אפס סינון")
        self.reset_filters_btn.get_style_context().add_class("reset-filter-btn")
        self.reset_filters_btn.set_no_show_all(True)
        self.reset_filters_btn.connect("clicked", lambda _b: self.reset_all_filters())
        filter_strip.pack_end(self.reset_filters_btn, False, False, 0)

        main_vbox.pack_start(filter_strip, False, False, 0)

        # === Compact Recent Searches Strip ===
        self.recent_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.recent_strip.get_style_context().add_class("recent-strip")

        recent_lbl = Gtk.Label(label="אחרונים:")
        recent_lbl.get_style_context().add_class("recent-title")
        self.recent_strip.pack_start(recent_lbl, False, False, 0)

        self.recent_chips_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.recent_strip.pack_start(self.recent_chips_box, True, True, 0)

        self.clear_recent_btn = Gtk.Button(label="נקה")
        self.clear_recent_btn.get_style_context().add_class("subtle-link-btn")
        self.clear_recent_btn.connect("clicked", self.on_clear_recent)
        self.recent_strip.pack_end(self.clear_recent_btn, False, False, 0)

        main_vbox.pack_start(self.recent_strip, False, False, 0)

        # === Main Content Stack (Welcome / Results Tree / Empty State) ===
        self.content_stack = Gtk.Stack()
        self.content_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.content_stack.set_transition_duration(90)

        # Page 1: Dense Everything Results Table
        # Columns:
        # 0: icon_name (str)
        # 1: name_markup (str)
        # 2: name_raw (str, for sorting)
        # 3: type_markup (str)
        # 4: type_sort (str)
        # 5: display_path (str)
        # 6: size_str (str)
        # 7: size_bytes (int64, for sorting)
        # 8: mtime_str (str)
        # 9: mtime_raw (float, for sorting)
        # 10: full_path (str)
        # 11: is_dir (bool)
        self.store = Gtk.ListStore(
            str, str, str, str, str, str, str, int, str, float, str, bool
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        self.treeview = Gtk.TreeView(model=self.store)
        self.treeview.get_style_context().add_class("results-tree")
        self.treeview.set_headers_visible(True)
        self.treeview.set_headers_clickable(True)
        self.treeview.set_enable_search(False)
        self.treeview.set_fixed_height_mode(True)
        self.treeview.set_rules_hint(True)
        self.treeview.connect("row-activated", self.on_row_activated)
        self.treeview.connect("button-press-event", self.on_tree_button_press)
        self.treeview.connect("key-press-event", self.on_tree_key_press)

        # Column 1: Icon + Highlighted Name
        col_name = Gtk.TreeViewColumn("שם")
        col_name.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_name.set_fixed_width(310)
        col_name.set_resizable(True)
        col_name.set_sort_column_id(2)

        cell_icon = Gtk.CellRendererPixbuf()
        cell_icon.set_padding(6, 3)
        col_name.pack_start(cell_icon, False)
        col_name.add_attribute(cell_icon, "icon-name", 0)

        cell_name = Gtk.CellRendererText()
        cell_name.set_property("ellipsize", Pango.EllipsizeMode.END)
        cell_name.set_padding(4, 4)
        col_name.pack_start(cell_name, True)
        col_name.add_attribute(cell_name, "markup", 1)
        self.treeview.append_column(col_name)

        # Column 2: File/Folder Type Badge
        col_type = Gtk.TreeViewColumn("סוג")
        col_type.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_type.set_fixed_width(88)
        col_type.set_resizable(True)
        col_type.set_sort_column_id(4)

        cell_type = Gtk.CellRendererText()
        cell_type.set_property("font", "JetBrainsMono NF 9.5")
        cell_type.set_property("xalign", 0.5)
        cell_type.set_padding(4, 4)
        col_type.pack_start(cell_type, True)
        col_type.add_attribute(cell_type, "markup", 3)
        self.treeview.append_column(col_type)

        # Column 3: Parent Directory Path
        col_path = Gtk.TreeViewColumn("נתיב (תיקיית מקור)")
        col_path.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_path.set_fixed_width(450)
        col_path.set_resizable(True)
        col_path.set_expand(True)
        col_path.set_sort_column_id(5)

        cell_path = Gtk.CellRendererText()
        cell_path.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        cell_path.set_property("foreground", "#7D8796")
        cell_path.set_property("font", "JetBrainsMono NF 9.5")
        cell_path.set_padding(8, 4)
        col_path.pack_start(cell_path, True)
        col_path.add_attribute(cell_path, "text", 5)
        self.treeview.append_column(col_path)

        # Column 4: Size (Monospace Tabular)
        col_size = Gtk.TreeViewColumn("גודל")
        col_size.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_size.set_fixed_width(96)
        col_size.set_resizable(True)
        col_size.set_sort_column_id(7)

        cell_size = Gtk.CellRendererText()
        cell_size.set_property("foreground", "#A3B0C2")
        cell_size.set_property("font", "JetBrainsMono NF 9.5")
        cell_size.set_property("xalign", 1.0)
        cell_size.set_padding(8, 4)
        col_size.pack_start(cell_size, True)
        col_size.add_attribute(cell_size, "text", 6)
        self.treeview.append_column(col_size)

        # Column 5: Modified Date
        col_date = Gtk.TreeViewColumn("שונה")
        col_date.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_date.set_fixed_width(120)
        col_date.set_resizable(True)
        col_date.set_sort_column_id(9)

        cell_date = Gtk.CellRendererText()
        cell_date.set_property("foreground", "#7D8796")
        cell_date.set_property("font", "JetBrainsMono NF 9")
        cell_date.set_property("xalign", 1.0)
        cell_date.set_padding(8, 4)
        col_date.pack_start(cell_date, True)
        col_date.add_attribute(cell_date, "text", 8)
        self.treeview.append_column(col_date)

        scrolled.add(self.treeview)
        self.content_stack.add_named(scrolled, "results")

        # Page 2: Polished Welcome State
        self.content_stack.add_named(self.build_welcome_page(), "welcome")

        # Page 3: Polished No-Results State
        self.content_stack.add_named(self.build_empty_page(), "empty")

        self.content_stack.set_visible_child_name("welcome")
        main_vbox.pack_start(self.content_stack, True, True, 0)

        # === Right-Click Context Menu ===
        self.build_context_menu()

        # === Raycast-style Footer Bar ===
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.get_style_context().add_class("footer-bar")

        self.status_dot = Gtk.Label(label="●")
        self.status_dot.get_style_context().add_class("status-dot-ok")
        self.status_dot.set_valign(Gtk.Align.CENTER)
        footer.pack_start(self.status_dot, False, False, 0)

        self.status_label = Gtk.Label(label="מוכן לחיפוש מיידי בכל הכוננים")
        self.status_label.get_style_context().add_class("footer-status")
        self.status_label.set_halign(Gtk.Align.START)
        self.status_label.set_valign(Gtk.Align.CENTER)
        footer.pack_start(self.status_label, True, True, 0)

        # Subtle keyboard legend
        hints_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hints_box.set_valign(Gtk.Align.CENTER)
        for key_txt, desc_txt in [
            ("Enter", "פתח"),
            ("Ctrl+Enter", "תיקיית מקור"),
            ("קליק ימני", "תפריט"),
            ("Alt+1..9", "סינון"),
        ]:
            k = Gtk.Label(label=key_txt)
            k.get_style_context().add_class("kbd-chip")
            k.set_valign(Gtk.Align.CENTER)
            d = Gtk.Label(label=desc_txt)
            d.get_style_context().add_class("footer-hint")
            d.set_valign(Gtk.Align.CENTER)
            hints_box.pack_start(k, False, False, 0)
            hints_box.pack_start(d, False, False, 4)

        footer.pack_end(hints_box, False, False, 0)
        main_vbox.pack_start(footer, False, False, 0)

        self.show_all()
        self.content_stack.set_visible_child_name("welcome")
        self.search_entry.grab_focus()

    def build_welcome_page(self) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.get_style_context().add_class("empty-state-box")
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_halign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        card.get_style_context().add_class("welcome-card")
        card.set_size_request(560, -1)

        head_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head_box.set_halign(Gtk.Align.CENTER)
        icon_file = ICON_PNG if ICON_PNG.exists() else ICON_SVG
        if icon_file.exists():
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon_file), 42, 42, True)
                head_box.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            except Exception:
                pass

        title_v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t1 = Gtk.Label(label="חיפוש מיידי בכל הקבצים והתיקיות במחשב")
        t1.get_style_context().add_class("welcome-title")
        t1.set_halign(Gtk.Align.START)
        t2 = Gtk.Label(label="התחל להקליד למעלה, או בחר מסנן סוג קובץ / תיקייה להצגה מיידית")
        t2.get_style_context().add_class("welcome-sub")
        t2.set_halign(Gtk.Align.START)
        title_v.pack_start(t1, False, False, 0)
        title_v.pack_start(t2, False, False, 0)
        head_box.pack_start(title_v, False, False, 0)
        card.pack_start(head_box, False, False, 0)

        # Quick power-syntax tips grid
        tips_grid = Gtk.Grid()
        tips_grid.set_column_spacing(10)
        tips_grid.set_row_spacing(8)
        tips_grid.set_column_homogeneous(True)

        tips = [
            ("*.pdf", "כל קבצי ה-PDF במחשב"),
            ("folder: backup", "תיקיות בלבד עם המילה backup"),
            ("ext:mp4 2026", "סינון מהיר לפי סיומת ומילה"),
            ("Alt+2 / Alt+4", "מעבר מיידי לתיקיות או מסמכים"),
        ]
        for idx, (code_txt, desc_txt) in enumerate(tips):
            pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            pill.get_style_context().add_class("tip-pill")
            c_lbl = Gtk.Label(label=code_txt)
            c_lbl.get_style_context().add_class("tip-code")
            d_lbl = Gtk.Label(label=desc_txt)
            d_lbl.get_style_context().add_class("welcome-sub")
            d_lbl.set_halign(Gtk.Align.START)
            pill.pack_start(c_lbl, False, False, 0)
            pill.pack_start(d_lbl, True, True, 0)
            tips_grid.attach(pill, idx % 2, idx // 2, 1, 1)

        card.pack_start(tips_grid, False, False, 4)
        outer.pack_start(card, False, False, 0)
        return outer

    def build_empty_page(self) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.get_style_context().add_class("empty-state-box")
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_halign(Gtk.Align.CENTER)

        self.empty_title_lbl = Gtk.Label(label="לא נמצאו קבצים או תיקיות תואמים")
        self.empty_title_lbl.get_style_context().add_class("welcome-title")
        outer.pack_start(self.empty_title_lbl, False, False, 0)

        self.empty_sub_lbl = Gtk.Label(label="נסה לשנות מילות חיפוש או לנקות מסננים פעילים")
        self.empty_sub_lbl.get_style_context().add_class("welcome-sub")
        outer.pack_start(self.empty_sub_lbl, False, False, 0)

        reset_btn = Gtk.Button(label="אפס את כל המסננים")
        reset_btn.get_style_context().add_class("header-tool-btn")
        reset_btn.set_halign(Gtk.Align.CENTER)
        reset_btn.connect("clicked", lambda _b: self.reset_all_filters())
        outer.pack_start(reset_btn, False, False, 6)
        return outer

    def build_scope_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.get_style_context().add_class("modern-popover")

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        vbox.set_size_request(250, -1)

        heading = Gtk.Label(label="סנן לפי כונן או תיקייה")
        heading.get_style_context().add_class("popover-heading")
        heading.set_halign(Gtk.Align.START)
        vbox.pack_start(heading, False, False, 0)

        self.scope_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        vbox.pack_start(self.scope_list_box, False, False, 0)

        vbox.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)

        custom_btn = Gtk.Button(label="📂  בחר תיקייה מותאמת אישית...")
        custom_btn.get_style_context().add_class("popover-item")
        custom_btn.set_alignment(0.0, 0.5) if hasattr(custom_btn, "set_alignment") else None
        custom_btn.connect("clicked", self.on_choose_custom_scope)
        vbox.pack_start(custom_btn, False, False, 0)

        pop.add(vbox)
        self.populate_scope_items()
        vbox.show_all()
        return pop

    def populate_scope_items(self):
        for child in self.scope_list_box.get_children():
            self.scope_list_box.remove(child)

        for label, path_str, emoji in discover_scopes():
            btn = Gtk.Button()
            btn.get_style_context().add_class("popover-item")
            if path_str == self.active_scope_path:
                btn.get_style_context().add_class("selected-item")
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label=f"{emoji}  {label}")
            lbl.set_halign(Gtk.Align.START)
            row_box.pack_start(lbl, True, True, 0)
            btn.add(row_box)
            btn.connect("clicked", self.on_scope_selected, label, path_str)
            self.scope_list_box.pack_start(btn, False, False, 0)

        self.scope_list_box.show_all()

    def build_ext_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.get_style_context().add_class("modern-popover")

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vbox.set_size_request(270, -1)

        heading = Gtk.Label(label="סנן לפי סיומת מדויקת")
        heading.get_style_context().add_class("popover-heading")
        heading.set_halign(Gtk.Align.START)
        vbox.pack_start(heading, False, False, 0)

        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.ext_custom_entry = Gtk.Entry()
        self.ext_custom_entry.get_style_context().add_class("popover-entry")
        self.ext_custom_entry.set_placeholder_text("למשל: pdf, mkv, srt...")
        self.ext_custom_entry.connect("activate", self.on_custom_ext_apply)
        entry_row.pack_start(self.ext_custom_entry, True, True, 0)

        apply_btn = Gtk.Button(label="החל")
        apply_btn.get_style_context().add_class("header-tool-btn")
        apply_btn.connect("clicked", self.on_custom_ext_apply)
        entry_row.pack_end(apply_btn, False, False, 0)
        vbox.pack_start(entry_row, False, False, 0)

        grid = Gtk.Grid()
        grid.set_column_spacing(5)
        grid.set_row_spacing(5)
        grid.set_column_homogeneous(True)

        for idx, ext in enumerate(POPULAR_EXTENSIONS):
            b = Gtk.Button(label=f".{ext}")
            b.get_style_context().add_class("ext-chip")
            b.connect("clicked", lambda _b, e=ext: self.set_active_ext(e))
            grid.attach(b, idx % 4, idx // 4, 1, 1)

        vbox.pack_start(grid, False, False, 2)

        clear_ext_btn = Gtk.Button(label="נקה סיומת (הצג הכל)")
        clear_ext_btn.get_style_context().add_class("popover-item")
        clear_ext_btn.connect("clicked", lambda _b: self.set_active_ext(""))
        vbox.pack_start(clear_ext_btn, False, False, 0)

        pop.add(vbox)
        vbox.show_all()
        return pop

    def build_context_menu(self):
        self.context_menu = Gtk.Menu()
        self.context_menu.get_style_context().add_class("modern-menu")

        item_open_folder = Gtk.MenuItem(label="📂  פתח תיקיית מקור (והדגש קובץ)")
        item_open_folder.connect("activate", lambda _i: self.open_selected_source_folder())
        self.context_menu.append(item_open_folder)

        item_open_file = Gtk.MenuItem(label="📄  פתח קובץ / תיקייה")
        item_open_file.connect("activate", lambda _i: self.open_selected_file())
        self.context_menu.append(item_open_file)

        item_open_term = Gtk.MenuItem(label="💻  פתח בטרמינל כאן")
        item_open_term.connect("activate", lambda _i: self.open_selected_in_terminal())
        self.context_menu.append(item_open_term)

        self.context_menu.append(Gtk.SeparatorMenuItem())

        self.item_scope_here = Gtk.MenuItem(label="🔍  סנן חיפוש בתוך תיקייה זו")
        self.item_scope_here.connect("activate", lambda _i: self.scope_to_selected_folder())
        self.context_menu.append(self.item_scope_here)

        self.item_filter_ext = Gtk.MenuItem(label="🏷️  סנן לפי סוג קובץ זה")
        self.item_filter_ext.connect("activate", lambda _i: self.filter_by_selected_ext())
        self.context_menu.append(self.item_filter_ext)

        self.context_menu.append(Gtk.SeparatorMenuItem())

        item_copy_path = Gtk.MenuItem(label="📋  העתק נתיב מלא")
        item_copy_path.connect("activate", lambda _i: self.copy_selected_text(full=True))
        self.context_menu.append(item_copy_path)

        item_copy_name = Gtk.MenuItem(label="📝  העתק שם קובץ")
        item_copy_name.connect("activate", lambda _i: self.copy_selected_text(full=False))
        self.context_menu.append(item_copy_name)

        self.context_menu.show_all()

    # -------------------- Filter State Handlers --------------------

    def _on_search_focus_in(self, _w, _e):
        self.search_shell.get_style_context().add_class("focused")
        return False

    def _on_search_focus_out(self, _w, _e):
        self.search_shell.get_style_context().remove_class("focused")
        return False

    def _on_clear_search_clicked(self, _btn):
        self.search_entry.set_text("")
        self.search_entry.grab_focus()

    def has_active_filters(self) -> bool:
        return (
            self.active_category != "all"
            or bool(self.active_ext)
            or bool(self.active_scope_path)
            or self.hide_hidden
        )

    def update_filter_indicators(self):
        # Reset button visibility
        if self.has_active_filters():
            self.reset_filters_btn.show()
        else:
            self.reset_filters_btn.hide()

        # Scope button appearance
        if self.active_scope_path:
            short = self.active_scope_label
            if len(short) > 22:
                short = short[:20] + "…"
            self.scope_btn_label.set_text(f"📁  {short}  ▾")
            self.scope_btn.get_style_context().add_class("scope-active")
        else:
            self.scope_btn_label.set_text("📁  כל הכוננים  ▾")
            self.scope_btn.get_style_context().remove_class("scope-active")

        # Extension button appearance
        if self.active_ext:
            self.ext_btn_label.set_text(f".{self.active_ext}  ▾")
            self.ext_btn.get_style_context().add_class("active-pill")
        else:
            self.ext_btn_label.set_text("סיומת: הכל ▾")
            self.ext_btn.get_style_context().remove_class("active-pill")

    def on_category_toggled(self, btn: Gtk.RadioButton, cat_key: str):
        if not btn.get_active():
            return
        self.active_category = cat_key
        # If user switches to "folders", clear exact file extension so it doesn't conflict
        if cat_key == "folders" and self.active_ext:
            self.active_ext = ""
        self.update_filter_indicators()
        self.trigger_live_refresh()

    def set_active_ext(self, ext: str):
        clean = ext.strip().lstrip(".").lower()
        self.active_ext = clean
        if clean and self.active_category == "folders":
            self.category_buttons["all"].set_active(True)
        self.ext_custom_entry.set_text(clean)
        self.ext_popover.popdown()
        self.update_filter_indicators()
        self.trigger_live_refresh()

    def on_custom_ext_apply(self, _widget):
        self.set_active_ext(self.ext_custom_entry.get_text())

    def on_scope_selected(self, _btn, label: str, path_str: str):
        self.active_scope_path = path_str
        self.active_scope_label = label if path_str else "כל הכוננים"
        self.scope_popover.popdown()
        self.populate_scope_items()
        self.update_filter_indicators()
        self.trigger_live_refresh()

    def on_choose_custom_scope(self, _btn):
        self.scope_popover.popdown()
        dialog = Gtk.FileChooserDialog(
            title="בחר תיקייה לסינון חיפוש",
            parent=self,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            "בחר תיקייה", Gtk.ResponseType.OK,
        )
        if self.active_scope_path and os.path.isdir(self.active_scope_path):
            dialog.set_current_folder(self.active_scope_path)
        else:
            dialog.set_current_folder(HOME_STR)

        if dialog.run() == Gtk.ResponseType.OK:
            chosen = dialog.get_filename()
            if chosen:
                name = os.path.basename(chosen) or chosen
                self.active_scope_path = chosen
                self.active_scope_label = name
                self.populate_scope_items()
                self.update_filter_indicators()
                self.trigger_live_refresh()
        dialog.destroy()

    def on_hidden_toggled(self, btn: Gtk.ToggleButton):
        self.hide_hidden = btn.get_active()
        self.update_filter_indicators()
        self.trigger_live_refresh()

    def reset_all_filters(self):
        self.active_ext = ""
        self.active_scope_path = ""
        self.active_scope_label = "כל הכוננים"
        self.hide_hidden = False
        self.hidden_toggle.set_active(False)
        self.ext_custom_entry.set_text("")
        self.category_buttons["all"].set_active(True)
        self.populate_scope_items()
        self.update_filter_indicators()
        self.trigger_live_refresh()
        self.search_entry.grab_focus()

    def trigger_live_refresh(self):
        q = self.search_entry.get_text().strip()
        if q or self.has_active_filters():
            self.execute_search(q)
        else:
            self.current_search_seq += 1
            self.cancel_active_proc()
            self.store.clear()
            self.latency_badge.hide()
            self.content_stack.set_visible_child_name("welcome")
            self.status_label.set_text("מוכן לחיפוש מיידי בכל הכוננים")

    # -------------------- Recent Searches --------------------

    def load_recent_searches(self) -> list:
        try:
            if RECENT_PATH.exists():
                data = json.loads(RECENT_PATH.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [str(x) for x in data if str(x).strip()][:MAX_RECENT]
        except Exception:
            pass
        return []

    def save_recent_searches(self):
        try:
            RECENT_PATH.write_text(
                json.dumps(self.recent_searches[:MAX_RECENT], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def add_recent_search(self, query: str):
        q = query.strip()
        if len(q) < 2:
            return
        if self.recent_searches and (
            q.lower().startswith(self.recent_searches[0].lower())
            or self.recent_searches[0].lower().startswith(q.lower())
        ):
            self.recent_searches.pop(0)

        self.recent_searches = [
            item for item in self.recent_searches if item.lower() != q.lower()
        ]
        self.recent_searches.insert(0, q)
        self.recent_searches = self.recent_searches[:MAX_RECENT]
        self.save_recent_searches()
        self.refresh_recent_bar()

    def refresh_recent_bar(self):
        for child in self.recent_chips_box.get_children():
            self.recent_chips_box.remove(child)

        if not self.recent_searches:
            self.recent_strip.hide()
            return

        for term in self.recent_searches[:8]:
            btn = Gtk.Button(label=term)
            btn.get_style_context().add_class("recent-chip")
            btn.connect("clicked", self.on_recent_chip_clicked, term)
            self.recent_chips_box.pack_start(btn, False, False, 0)

        self.recent_strip.show_all()

    def on_recent_chip_clicked(self, _btn, term: str):
        self.search_entry.set_text(term)
        self.search_entry.set_position(-1)
        self.search_entry.grab_focus()
        self.trigger_search_immediately(term, record_recent=True)

    def on_clear_recent(self, _btn):
        self.recent_searches = []
        self.save_recent_searches()
        self.refresh_recent_bar()

    # -------------------- Search Engine (plocate + Smart Filters) --------------------

    def parse_query_operators(self, query: str):
        """
        Parses inline Everything-style operators:
          ext:pdf   -> extra extension filter
          folder:   -> folders only
          file:     -> files only
        Returns (search_tokens, inline_cat, inline_ext).
        """
        tokens = []
        inline_cat = None
        inline_ext = ""

        for raw in query.split():
            low = raw.lower()
            if low == "folder:" or low == "dir:":
                inline_cat = "folders"
                continue
            if low.startswith("folder:") and len(low) > 7:
                inline_cat = "folders"
                tokens.append(raw[7:])
                continue
            if low == "file:":
                inline_cat = "files"
                continue
            if low.startswith("file:") and len(low) > 5:
                inline_cat = "files"
                tokens.append(raw[5:])
                continue
            if low.startswith("ext:") and len(low) > 4:
                inline_ext = low[4:].lstrip(".")
                continue
            tokens.append(raw)

        return tokens, inline_cat, inline_ext

    def on_search_changed(self, entry: Gtk.Entry):
        if self.search_timer_id is not None:
            GLib.source_remove(self.search_timer_id)
            self.search_timer_id = None
        if self.recent_save_timer_id is not None:
            GLib.source_remove(self.recent_save_timer_id)
            self.recent_save_timer_id = None

        raw_text = entry.get_text()
        if raw_text:
            self.search_placeholder.hide()
        else:
            self.search_placeholder.show()

        query = raw_text.strip()
        if query:
            self.clear_search_btn.show()
            self.kbd_hint_lbl.hide()
        else:
            self.clear_search_btn.hide()
            self.kbd_hint_lbl.show()

        if not query and not self.has_active_filters():
            self.current_search_seq += 1
            self.cancel_active_proc()
            self.store.clear()
            self.latency_badge.hide()
            self.content_stack.set_visible_child_name("welcome")
            self.status_label.set_text("מוכן לחיפוש מיידי בכל הכוננים")
            return

        self.search_timer_id = GLib.timeout_add(45, self._run_debounced_search, query)

    def _run_debounced_search(self, query: str):
        self.search_timer_id = None
        self.execute_search(query)
        if len(query) >= 2:
            self.recent_save_timer_id = GLib.timeout_add(
                1400, self._commit_recent_after_pause, query
            )
        return False

    def _commit_recent_after_pause(self, query: str):
        self.recent_save_timer_id = None
        if self.search_entry.get_text().strip() == query and len(self.store) > 0:
            self.add_recent_search(query)
        return False

    def on_search_activate(self, entry: Gtk.Entry):
        query = entry.get_text().strip()
        if query:
            self.trigger_search_immediately(query, record_recent=True)
        elif len(self.store) > 0:
            self.focus_first_result()

    def trigger_search_immediately(self, query: str, record_recent: bool = False):
        if self.search_timer_id is not None:
            GLib.source_remove(self.search_timer_id)
            self.search_timer_id = None
        if record_recent:
            self.add_recent_search(query)
        self.execute_search(query)

    def cancel_active_proc(self):
        proc = self.active_proc
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
            self.active_proc = None

    def execute_search(self, query: str):
        self.current_search_seq += 1
        seq = self.current_search_seq
        self.cancel_active_proc()

        tokens, inline_cat, inline_ext = self.parse_query_operators(query)
        eff_cat = inline_cat or self.active_category
        eff_ext = inline_ext or self.active_ext
        eff_scope = self.active_scope_path
        eff_hide_hidden = self.hide_hidden

        # If user explicitly searches for a dotfile (e.g. ".bashrc"), don't hide dotfiles
        if any(t.startswith(".") for t in tokens):
            eff_hide_hidden = False

        # Build blazing-fast plocate command
        cmd = ["/usr/bin/plocate", "-i", "-N"]
        if DB_PATH.exists() and DB_PATH.stat().st_size > 0:
            cmd.extend(["-d", str(DB_PATH)])

        cat_exts = CATEGORY_MAP.get(eff_cat)
        use_regex = False
        patterns = list(tokens)

        if eff_scope:
            scope_clean = eff_scope.rstrip("/")
            if not patterns and not eff_ext and cat_exts:
                ext_rx = "|".join(re.escape(e) for e in sorted(cat_exts))
                use_regex = True
                patterns = [f"^{re.escape(scope_clean)}/.*\\.({ext_rx})$"]
            else:
                patterns.insert(0, f"{scope_clean}/*")
        elif not patterns and not eff_ext and cat_exts:
            # Empty search + category filter across all drives:
            # Prioritize non-hidden user files (Home + external drives in /media, /mnt)
            ext_rx = "|".join(re.escape(e) for e in sorted(cat_exts))
            use_regex = True
            home_esc = re.escape(HOME_STR)
            patterns = [f"^({home_esc}/[^.]|/media|/mnt|/run/media).*\\.({ext_rx})$"]
        elif not patterns and eff_ext and not eff_scope:
            # Empty search + exact extension across all drives: prioritize non-hidden user files & drives
            home_esc = re.escape(HOME_STR)
            use_regex = True
            patterns = [f"^({home_esc}/[^.]|/media|/mnt|/run/media).*\\.{re.escape(eff_ext)}$"]

        if eff_ext and not use_regex:
            patterns.append(f"*.{eff_ext}")

        # Determine fetch limit: fetch more candidates when post-filtering folders/categories/hidden
        if eff_cat == "folders":
            fetch_limit = 8000
        elif cat_exts and not use_regex:
            fetch_limit = 6000
        elif not patterns or use_regex:
            fetch_limit = 3500
        elif eff_hide_hidden or eff_cat == "files":
            fetch_limit = 2500
        else:
            fetch_limit = MAX_RESULTS * 2

        cmd.extend(["-l", str(fetch_limit)])
        if use_regex:
            cmd.append("--regex")

        if not patterns:
            # e.g. empty search + "folders" or "files" + all drives -> prefer user's home first
            patterns = [f"{HOME_STR}/*"]

        cmd.extend(patterns)

        def worker():
            t0 = time.perf_counter()
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                )
                self.active_proc = proc
                stdout, _stderr = proc.communicate(timeout=8)
            except Exception:
                return

            if seq != self.current_search_seq:
                return

            raw_lines = [line for line in stdout.splitlines() if line.strip()]

            # Pre-filter by extension/category/hidden/scope cheaply using string ops first
            filtered_paths = []
            scope_prefix = (eff_scope.rstrip("/") + "/") if eff_scope else ""

            for p in raw_lines:
                if scope_prefix and not (p.startswith(scope_prefix) or p == eff_scope.rstrip("/")):
                    continue
                if eff_hide_hidden:
                    # Check if any path component inside home/root starts with '.'
                    rel = p[len(HOME_STR) + 1:] if p.startswith(HOME_STR + "/") else p.lstrip("/")
                    if any(part.startswith(".") for part in rel.split("/")):
                        continue

                base_low = os.path.basename(p).lower()
                if eff_ext:
                    if not base_low.endswith("." + eff_ext):
                        continue

                if cat_exts is not None:
                    ext = base_low.rsplit(".", 1)[-1] if "." in base_low else ""
                    if ext not in cat_exts:
                        continue

                filtered_paths.append(p)

            # Relevance ranking: basename prefix > basename substring > user home > rest
            first_token = tokens[0].lower().replace("*", "") if tokens else ""

            def rank_key(path_str: str):
                base = os.path.basename(path_str).lower()
                in_home = 0 if path_str.startswith(HOME_STR + "/") else 1
                is_hidden_path = 1 if "/." in path_str else 0
                if first_token:
                    if base == first_token:
                        match_tier = 0
                    elif base.startswith(first_token):
                        match_tier = 1
                    elif first_token in base:
                        match_tier = 2
                    else:
                        match_tier = 3
                else:
                    match_tier = 0
                return (match_tier, is_hidden_path, in_home, len(path_str))

            filtered_paths.sort(key=rank_key)

            # Stat & final folder/file filtering
            rows = []
            total_matched = 0
            for p in filtered_paths:
                is_dir = False
                size_bytes = -1
                mtime_raw = 0.0
                try:
                    st = os.lstat(p)
                    is_dir = stat_mod.S_ISDIR(st.st_mode)
                    if not is_dir:
                        size_bytes = st.st_size
                    mtime_raw = st.st_mtime
                except OSError:
                    # Skip vanished files if filtering folders/files strictly
                    if eff_cat in ("folders", "files"):
                        continue

                if eff_cat == "folders" and not is_dir:
                    continue
                if eff_cat == "files" and is_dir:
                    continue
                if (cat_exts is not None or eff_ext) and is_dir:
                    continue

                total_matched += 1
                if len(rows) >= MAX_RESULTS:
                    continue

                name = os.path.basename(p) or p
                parent = os.path.dirname(p) or "/"
                display_parent = "\u200e" + shorten_home(parent)
                icon_name, type_markup, type_sort = classify_file_visuals(name, is_dir)
                name_markup = highlight_name_markup(name, tokens)
                size_str = "—" if is_dir else format_size(size_bytes)
                mtime_str = format_mtime(mtime_raw)

                rows.append((
                    icon_name,
                    name_markup,
                    name.lower(),
                    type_markup,
                    type_sort,
                    display_parent,
                    size_str,
                    size_bytes,
                    mtime_str,
                    mtime_raw,
                    p,
                    is_dir,
                ))

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            GLib.idle_add(
                self.update_results_ui,
                seq,
                query,
                rows,
                total_matched,
                elapsed_ms,
                eff_cat,
                eff_ext,
            )

        threading.Thread(target=worker, daemon=True).start()

    def update_results_ui(
        self,
        seq: int,
        query: str,
        rows: list,
        total_matched: int,
        elapsed_ms: float,
        eff_cat: str,
        eff_ext: str,
    ):
        if seq != self.current_search_seq:
            return False

        self.treeview.set_model(None)
        self.store.clear()
        for row in rows:
            self.store.append(row)
        self.treeview.set_model(self.store)

        self.latency_badge.set_text(f"{elapsed_ms:.1f}ms")
        self.latency_badge.show()

        if not rows:
            self.content_stack.set_visible_child_name("empty")
            self.status_label.set_text(f"0 תוצאות • {elapsed_ms:.1f}ms")
            return False

        self.content_stack.set_visible_child_name("results")

        # Build concise filter summary
        parts = []
        if eff_cat != "all":
            parts.append(CATEGORY_LABELS.get(eff_cat, eff_cat))
        if eff_ext:
            parts.append(f".{eff_ext}")
        if self.active_scope_path:
            parts.append(f"ב-{self.active_scope_label}")
        filter_txt = f" ({' · '.join(parts)})" if parts else ""

        count_txt = (
            f"{len(rows)} מתוך {total_matched}+ תוצאות"
            if total_matched > len(rows)
            else f"{len(rows)} תוצאות"
        )
        self.status_label.set_text(f"{count_txt}{filter_txt} • {elapsed_ms:.1f}ms")
        return False

    # -------------------- Navigation & Actions --------------------

    def focus_first_result(self):
        if len(self.store) > 0:
            self.treeview.grab_focus()
            self.treeview.set_cursor(Gtk.TreePath.new_first(), None, False)

    def on_search_entry_key_press(self, _widget, event: Gdk.EventKey):
        if event.keyval == Gdk.KEY_Down and len(self.store) > 0:
            self.focus_first_result()
            return True
        return False

    def on_tree_key_press(self, treeview: Gtk.TreeView, event: Gdk.EventKey):
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        if event.keyval == Gdk.KEY_Up:
            path, _col = treeview.get_cursor()
            if path and path.get_indices() == [0]:
                self.search_entry.grab_focus()
                return True
        if state == Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_c:
            self.copy_selected_text(full=True)
            return True
        return False

    def on_window_key_press(self, _widget, event: Gdk.EventKey):
        keyval = event.keyval
        state = event.state & Gtk.accelerator_get_default_mod_mask()

        if keyval == Gdk.KEY_Escape:
            if self.search_entry.get_text():
                self.search_entry.set_text("")
                self.search_entry.grab_focus()
            elif self.has_active_filters():
                self.reset_all_filters()
            else:
                self.search_entry.grab_focus()
            return True

        # Ctrl+F / Ctrl+L focuses search
        if state == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_f, Gdk.KEY_l):
            self.search_entry.grab_focus()
            self.search_entry.select_region(0, -1)
            return True

        # Ctrl+Enter opens source folder
        if state == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.open_selected_source_folder()
            return True

        # Alt+1 .. Alt+9 switches category pills instantly
        if state == Gdk.ModifierType.MOD1_MASK:
            num_keys = [
                Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3, Gdk.KEY_4, Gdk.KEY_5,
                Gdk.KEY_6, Gdk.KEY_7, Gdk.KEY_8, Gdk.KEY_9,
            ]
            if keyval in num_keys:
                idx = num_keys.index(keyval)
                if idx < len(CATEGORY_SPECS):
                    cat_key = CATEGORY_SPECS[idx][0]
                    self.category_buttons[cat_key].set_active(True)
                    return True

        return False

    def get_selected_row_info(self):
        """Returns (full_path, is_dir) or ('', False)."""
        selection = self.treeview.get_selection()
        if not selection:
            return "", False
        model, treeiter = selection.get_selected()
        if treeiter is not None:
            return model[treeiter][10], bool(model[treeiter][11])
        return "", False

    def on_tree_button_press(self, treeview: Gtk.TreeView, event: Gdk.EventButton):
        if event.button == 3:
            path_info = treeview.get_path_at_pos(int(event.x), int(event.y))
            if path_info is not None:
                path, col, _cx, _cy = path_info
                treeview.grab_focus()
                treeview.set_cursor(path, col, False)
                full_path, is_dir = self.get_selected_row_info()
                self.context_path = full_path

                # Dynamically update extension filter menu item
                base = os.path.basename(full_path)
                if not is_dir and "." in base and not base.startswith("."):
                    ext = base.rsplit(".", 1)[-1].lower()
                    self.item_filter_ext.set_label(f"🏷️  סנן לפי סיומת (.{ext})")
                    self.item_filter_ext.show()
                else:
                    self.item_filter_ext.hide()

                self.context_menu.popup_at_pointer(event)
                return True
        return False

    def on_row_activated(self, _treeview, _path, _col):
        self.open_selected_file()

    def open_selected_file(self):
        full_path, _is_dir = self.get_selected_row_info()
        if not full_path:
            return
        q = self.search_entry.get_text().strip()
        if q:
            self.add_recent_search(q)
        try:
            subprocess.Popen(["xdg-open", full_path], start_new_session=True)
            self.status_label.set_text(f"נפתח: {shorten_home(full_path)}")
        except Exception as e:
            self.status_label.set_text(f"שגיאה בפתיחה: {e}")

    def open_selected_source_folder(self):
        full_path, _is_dir = self.get_selected_row_info()
        if not full_path:
            return
        q = self.search_entry.get_text().strip()
        if q:
            self.add_recent_search(q)

        parent_dir = os.path.dirname(full_path) or "/"
        uri = Path(full_path).as_uri()

        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call_sync(
                "org.freedesktop.FileManager1",
                "/org/freedesktop/FileManager1",
                "org.freedesktop.FileManager1",
                "ShowItems",
                GLib.Variant("(ass)", ([uri], "")),
                None,
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
            self.status_label.set_text(f"נפתחה תיקיית המקור: {shorten_home(parent_dir)}")
            return
        except Exception:
            pass

        if is_wsl() and shutil.which("wslpath") and shutil.which("explorer.exe"):
            try:
                win_path = subprocess.check_output(
                    ["wslpath", "-w", full_path], text=True, timeout=3
                ).strip()
                if win_path:
                    subprocess.Popen(
                        ["explorer.exe", f"/select,{win_path}"], start_new_session=True
                    )
                    self.status_label.set_text(f"נפתחה תיקיית המקור: {shorten_home(parent_dir)}")
                    return
            except Exception:
                pass

        try:
            subprocess.Popen(["xdg-open", parent_dir], start_new_session=True)
            self.status_label.set_text(f"נפתחה תיקיית המקור: {shorten_home(parent_dir)}")
        except Exception as e:
            self.status_label.set_text(f"שגיאה בפתיחת תיקיית המקור: {e}")

    def open_selected_in_terminal(self):
        full_path, is_dir = self.get_selected_row_info()
        if not full_path:
            return
        target_dir = full_path if is_dir else (os.path.dirname(full_path) or "/")
        for term in ("gnome-terminal", "x-terminal-emulator", "xfce4-terminal", "konsole", "kitty", "alacritty"):
            if shutil.which(term):
                try:
                    if term == "gnome-terminal":
                        subprocess.Popen([term, f"--working-directory={target_dir}"], start_new_session=True)
                    else:
                        subprocess.Popen([term], cwd=target_dir, start_new_session=True)
                    self.status_label.set_text(f"נפתח טרמינל ב-{shorten_home(target_dir)}")
                    return
                except Exception:
                    pass

    def scope_to_selected_folder(self):
        full_path, is_dir = self.get_selected_row_info()
        if not full_path:
            return
        target_dir = full_path if is_dir else (os.path.dirname(full_path) or "/")
        self.active_scope_path = target_dir
        self.active_scope_label = os.path.basename(target_dir) or target_dir
        self.populate_scope_items()
        self.update_filter_indicators()
        self.trigger_live_refresh()

    def filter_by_selected_ext(self):
        full_path, is_dir = self.get_selected_row_info()
        if not full_path or is_dir:
            return
        base = os.path.basename(full_path)
        if "." in base:
            ext = base.rsplit(".", 1)[-1].lower()
            self.set_active_ext(ext)

    def copy_selected_text(self, full: bool = True):
        full_path, _is_dir = self.get_selected_row_info()
        if not full_path:
            return
        text = full_path if full else os.path.basename(full_path)
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        clipboard.store()
        self.status_label.set_text(f"הועתק ללוח: {shorten_home(text)}")

    # -------------------- Multi-Drive Indexing & Stats --------------------

    def load_db_stats_async(self):
        def worker():
            cmd = ["/usr/bin/plocate", "-c", ""]
            if DB_PATH.exists() and DB_PATH.stat().st_size > 0:
                cmd = ["/usr/bin/plocate", "-d", str(DB_PATH), "-c", ""]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                if res.returncode == 0 and res.stdout.strip().isdigit():
                    count = int(res.stdout.strip())
                    GLib.idle_add(self.index_count_lbl.set_text, format_count_compact(count))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()
        return False

    def auto_mount_extra_drives(self):
        if not shutil.which("lsblk") or not shutil.which("udisksctl"):
            return
        try:
            res = subprocess.run(
                ["lsblk", "-J", "-o", "NAME,PATH,MOUNTPOINT,FSTYPE,TYPE"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode != 0:
                return
            data = json.loads(res.stdout)
        except Exception:
            return

        valid_fs = {"ext4", "ext3", "ntfs", "exfat", "vfat", "btrfs", "xfs"}

        def inspect_nodes(nodes):
            for node in nodes:
                fstype = (node.get("fstype") or "").lower()
                mountpoint = node.get("mountpoint")
                dev_path = node.get("path")
                if node.get("type") == "part" and fstype in valid_fs and not mountpoint and dev_path:
                    try:
                        subprocess.run(
                            ["udisksctl", "mount", "-b", dev_path, "--no-user-interaction"],
                            capture_output=True,
                            timeout=5,
                        )
                    except Exception:
                        pass
                for child in node.get("children") or []:
                    inspect_nodes([child])

        inspect_nodes(data.get("blockdevices") or [])

    def check_and_update_index(self, force: bool = False):
        if self.is_indexing:
            return False

        needs_update = force or (not DB_PATH.exists())
        if not needs_update and DB_PATH.exists():
            age_sec = time.time() - DB_PATH.stat().st_mtime
            if age_sec > 3600 * 6:
                needs_update = True

        if not needs_update:
            return False

        self.is_indexing = True
        self.index_btn.set_sensitive(False)
        self.status_dot.get_style_context().remove_class("status-dot-ok")
        self.status_dot.get_style_context().add_class("status-dot-busy")
        self.status_label.set_text("מעדכן אינדקס כוננים ברקע...")

        def index_worker():
            running_wsl = is_wsl()
            if not running_wsl:
                self.auto_mount_extra_drives()
            tmp_db = CACHE_DIR / "everything.db.tmp"
            prune_paths = PRUNE_PATHS + (" /mnt /mnt/wsl /mnt/wslg" if running_wsl else "")
            updatedb_bin = (
                shutil.which("updatedb.plocate")
                or shutil.which("updatedb")
                or "/usr/sbin/updatedb.plocate"
            )
            cmd = [
                updatedb_bin,
                "-l", "no",
                "--prune-bind-mounts", "no",
                "--prunefs", PRUNE_FS,
                "--prunepaths", prune_paths,
                "--prunenames", PRUNE_NAMES,
                "-U", "/",
                "-o", str(tmp_db),
            ]
            ok = False
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
                if res.returncode == 0 and tmp_db.exists() and tmp_db.stat().st_size > 0:
                    os.replace(tmp_db, DB_PATH)
                    ok = True
            except Exception:
                pass
            finally:
                try:
                    if tmp_db.exists():
                        tmp_db.unlink()
                except Exception:
                    pass

            def on_done():
                self.is_indexing = False
                self.index_btn.set_sensitive(True)
                self.status_dot.get_style_context().remove_class("status-dot-busy")
                self.status_dot.get_style_context().add_class("status-dot-ok")
                if ok:
                    self.status_label.set_text("אינדקס כל הכוננים עודכן בהצלחה")
                    self.populate_scope_items()
                    self.load_db_stats_async()
                    if self.search_entry.get_text().strip() or self.has_active_filters():
                        self.trigger_live_refresh()
                else:
                    self.status_label.set_text("מוכן לחיפוש (אינדקס קיים)")
                return False

            GLib.idle_add(on_done)

        threading.Thread(target=index_worker, daemon=True).start()
        return False


class EverythingApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None

    def do_activate(self):
        if not self.window:
            self.window = EverythingWindow(self)
        self.window.present()
        self.window.search_entry.grab_focus()


def main():
    app = EverythingApp()
    sys.exit(app.run(sys.argv))


if __name__ == "__main__":
    main()
