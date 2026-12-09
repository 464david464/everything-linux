#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Everything Linux — Instant File & Folder Search across all drives.
Powered by plocate and built with Python + GTK3.
Supports English (default) and Hebrew with live language switching and crisp vector Lucide icons.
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
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango

APP_ID = "io.github.everything_linux.SearchApp"
APP_DIR = Path(__file__).resolve().parent
ICON_PNG = APP_DIR / "everything-linux.png"
ICON_SVG = APP_DIR / "everything-linux.svg"

HOME_DIR = Path.home()
HOME_STR = str(HOME_DIR)
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or (HOME_DIR / ".cache")) / "everything-linux"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or (HOME_DIR / ".config")) / "everything-linux"
DB_PATH = CACHE_DIR / "everything.db"
HOME_DB_PATH = CACHE_DIR / "home.db"
RECENT_PATH = CACHE_DIR / "recent_searches.json"
SETTINGS_PATH = CONFIG_DIR / "settings.json"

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
HOME_PRUNE_NAMES = PRUNE_NAMES + " .local .mozilla .config .var .steam .wine"


def get_active_db_arg() -> str:
    """Returns colon-separated plocate DB path(s): fast home.db + full everything.db."""
    dbs = []
    for p in (HOME_DB_PATH, DB_PATH):
        try:
            if p.exists() and p.stat().st_size > 0:
                dbs.append(str(p))
        except OSError:
            pass
    return ":".join(dbs)


def is_wsl() -> bool:
    if os.environ.get("WSL_DISTRO_NAME") or os.environ.get("WSL_INTEROP"):
        return True
    try:
        ver = Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
        return "microsoft" in ver or "wsl" in ver
    except Exception:
        return False


# =============================================================================
# Localization (English default + Hebrew)
# =============================================================================

TRANSLATIONS = {
    "en": {
        "rtl": False,
        "lang_code": "EN",
        "lang_name": "English",
        "lang_tooltip": "Switch language (English / Hebrew)",
        "lang_heading": "Language",
        "engine_badge": "plocate engine",
        "items_compact_m": "{val:.2f}M items",
        "items_compact_k": "{val:.1f}K items",
        "items_compact_n": "{val} items",
        "all_drives": "All Drives",
        "all_drives_full": "All Drives on Computer",
        "home_dir": "Home (~)",
        "desktop_dir": "Desktop",
        "downloads_dir": "Downloads",
        "documents_dir": "Documents",
        "pictures_dir": "Pictures",
        "videos_dir": "Videos",
        "music_dir": "Music",
        "drive_prefix": "Drive: {name}",
        "scope_tooltip": "Filter by drive or folder location",
        "scope_heading": "Filter by Drive or Folder",
        "choose_custom_folder": "Choose Custom Folder...",
        "choose_folder_title": "Select Folder to Filter Search",
        "choose_folder_ok": "Select Folder",
        "refresh_tooltip": "Rescan and update index across all drives",
        "search_placeholder": "Search files and folders across all drives...  (e.g. report, *.pdf, ext:mp4, folder:)",
        "clear_search_tooltip": "Clear search (Esc)",
        "cat_all": "All",
        "cat_folders": "Folders",
        "cat_files": "Files",
        "cat_docs": "Documents",
        "cat_images": "Images",
        "cat_video": "Video",
        "cat_audio": "Audio",
        "cat_code": "Code",
        "cat_archives": "Archives",
        "cat_tooltip": "Filter: {label} ({shortcut})",
        "ext_all": "Ext: All",
        "ext_tooltip": "Filter by exact file extension (e.g. .pdf, .mp4, .py)",
        "ext_heading": "Filter by Exact Extension",
        "ext_placeholder": "e.g. pdf, mkv, srt...",
        "ext_apply": "Apply",
        "ext_clear": "Clear extension (Show all)",
        "hide_hidden": "Hide Hidden",
        "hide_hidden_tooltip": "Hide dotfiles and dot-folders (starting with '.')",
        "reset_filters": "Reset",
        "recent_title": "Recent:",
        "clear_recent": "Clear",
        "col_name": "Name",
        "col_type": "Type",
        "col_path": "Path",
        "col_size": "Size",
        "col_modified": "Modified",
        "badge_folder": "Folder",
        "badge_file": "File",
        "welcome_title": "Instant search across all files and folders",
        "welcome_sub": "Start typing above, or pick a file type / folder filter to browse immediately",
        "tip_pdf": "All PDF documents on computer",
        "tip_folder": "Folders matching 'backup'",
        "tip_ext": "Combine extension and keyword",
        "tip_alt": "Quick switch to Folders or Docs",
        "empty_title": "No matching files or folders found",
        "empty_sub": "Try adjusting your search keywords or resetting active filters",
        "empty_reset_btn": "Reset All Filters",
        "ctx_open_folder": "Open Containing Folder (Reveal File)",
        "ctx_open_file": "Open File / Folder",
        "ctx_open_term": "Open in Terminal Here",
        "ctx_scope_here": "Filter Search Inside This Folder",
        "ctx_filter_ext": "Filter by Extension (.{ext})",
        "ctx_copy_path": "Copy Full Path",
        "ctx_copy_name": "Copy Filename",
        "status_ready": "Ready for instant search across all drives",
        "status_zero": "0 results  -  {ms:.1f}ms",
        "status_count": "{shown} results{flt}  -  {ms:.1f}ms",
        "status_count_more": "{shown} of {total}+ results{flt}  -  {ms:.1f}ms",
        "status_in_scope": "in {scope}",
        "status_opened": "Opened: {path}",
        "status_opened_folder": "Opened folder: {path}",
        "status_opened_term": "Opened terminal in {path}",
        "status_copied": "Copied to clipboard: {text}",
        "status_err_open": "Open error: {err}",
        "status_err_folder": "Error opening folder: {err}",
        "status_indexing": "Updating drive index in background...",
        "status_indexed_ok": "Drive index updated successfully",
        "status_indexed_fallback": "Ready (using existing index)",
        "hint_open": "Open",
        "hint_folder": "Reveal Folder",
        "hint_menu": "Menu",
        "hint_right_click": "Right-Click",
        "hint_filter": "Filter",
        "date_today": "Today {hm}",
        "date_yesterday": "Yesterday {hm}",
    },
    "he": {
        "rtl": True,
        "lang_code": "HE",
        "lang_name": "עברית",
        "lang_tooltip": "החלפת שפה (English / עברית)",
        "lang_heading": "שפת ממשק",
        "engine_badge": "מנוע plocate",
        "items_compact_m": "{val:.2f}M קבצים",
        "items_compact_k": "{val:.1f}K קבצים",
        "items_compact_n": "{val} קבצים",
        "all_drives": "כל הכוננים",
        "all_drives_full": "כל הכוננים במחשב",
        "home_dir": "תיקיית הבית (~)",
        "desktop_dir": "שולחן עבודה (Desktop)",
        "downloads_dir": "הורדות (Downloads)",
        "documents_dir": "מסמכים (Documents)",
        "pictures_dir": "תמונות (Pictures)",
        "videos_dir": "סרטונים (Videos)",
        "music_dir": "מוזיקה (Music)",
        "drive_prefix": "כונן: {name}",
        "scope_tooltip": "סינון לפי כונן או תיקיית מקור",
        "scope_heading": "סנן לפי כונן או תיקייה",
        "choose_custom_folder": "בחר תיקייה מותאמת אישית...",
        "choose_folder_title": "בחר תיקייה לסינון חיפוש",
        "choose_folder_ok": "בחר תיקייה",
        "refresh_tooltip": "סרוק מחדש ועדכן את אינדקס כל הכוננים",
        "search_placeholder": "חפש קבצים ותיקיות בכל הכוננים...  (למשל: דוח, *.pdf, ext:mp4, folder:)",
        "clear_search_tooltip": "נקה חיפוש (Esc)",
        "cat_all": "הכל",
        "cat_folders": "תיקיות",
        "cat_files": "קבצים",
        "cat_docs": "מסמכים",
        "cat_images": "תמונות",
        "cat_video": "וידאו",
        "cat_audio": "אודיו",
        "cat_code": "קוד",
        "cat_archives": "ארכיונים",
        "cat_tooltip": "סנן: {label} ({shortcut})",
        "ext_all": "סיומת: הכל",
        "ext_tooltip": "סינון לפי סיומת קובץ ספציפית (למשל .pdf, .mp4, .py)",
        "ext_heading": "סנן לפי סיומת מדויקת",
        "ext_placeholder": "למשל: pdf, mkv, srt...",
        "ext_apply": "החל",
        "ext_clear": "נקה סיומת (הצג הכל)",
        "hide_hidden": "הסתר מוסתרים",
        "hide_hidden_tooltip": "הסתר תיקיות וקבצים מוסתרים (המתחילים בנקודה)",
        "reset_filters": "אפס סינון",
        "recent_title": "אחרונים:",
        "clear_recent": "נקה",
        "col_name": "שם",
        "col_type": "סוג",
        "col_path": "נתיב (תיקיית מקור)",
        "col_size": "גודל",
        "col_modified": "שונה",
        "badge_folder": "תיקייה",
        "badge_file": "קובץ",
        "welcome_title": "חיפוש מיידי בכל הקבצים והתיקיות במחשב",
        "welcome_sub": "התחל להקליד למעלה, או בחר מסנן סוג קובץ / תיקייה להצגה מיידית",
        "tip_pdf": "כל קבצי ה-PDF במחשב",
        "tip_folder": "תיקיות בלבד עם המילה backup",
        "tip_ext": "סינון מהיר לפי סיומת ומילה",
        "tip_alt": "מעבר מיידי לתיקיות או מסמכים",
        "empty_title": "לא נמצאו קבצים או תיקיות תואמים",
        "empty_sub": "נסה לשנות מילות חיפוש או לנקות מסננים פעילים",
        "empty_reset_btn": "אפס את כל המסננים",
        "ctx_open_folder": "פתח תיקיית מקור (והדגש קובץ)",
        "ctx_open_file": "פתח קובץ / תיקייה",
        "ctx_open_term": "פתח בטרמינל כאן",
        "ctx_scope_here": "סנן חיפוש בתוך תיקייה זו",
        "ctx_filter_ext": "סנן לפי סיומת (.{ext})",
        "ctx_copy_path": "העתק נתיב מלא",
        "ctx_copy_name": "העתק שם קובץ",
        "status_ready": "מוכן לחיפוש מיידי בכל הכוננים",
        "status_zero": "0 תוצאות  -  {ms:.1f}ms",
        "status_count": "{shown} תוצאות{flt}  -  {ms:.1f}ms",
        "status_count_more": "{shown} מתוך {total}+ תוצאות{flt}  -  {ms:.1f}ms",
        "status_in_scope": "ב-{scope}",
        "status_opened": "נפתח: {path}",
        "status_opened_folder": "נפתחה תיקיית המקור: {path}",
        "status_opened_term": "נפתח טרמינל ב-{path}",
        "status_copied": "הועתק ללוח: {text}",
        "status_err_open": "שגיאה בפתיחה: {err}",
        "status_err_folder": "שגיאה בפתיחת תיקיית המקור: {err}",
        "status_indexing": "מעדכן אינדקס כוננים ברקע...",
        "status_indexed_ok": "אינדקס כל הכוננים עודכן בהצלחה",
        "status_indexed_fallback": "מוכן לחיפוש (אינדקס קיים)",
        "hint_open": "פתח",
        "hint_folder": "תיקיית מקור",
        "hint_menu": "תפריט",
        "hint_right_click": "קליק ימני",
        "hint_filter": "סינון",
        "date_today": "היום {hm}",
        "date_yesterday": "אתמול {hm}",
    },
}


# =============================================================================
# Crisp Inline Lucide-Style Vector Icons & Vector Flags (Zero Emojis!)
# =============================================================================

LUCIDE_PATHS = {
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    "folder-open": '<path d="m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2"/>',
    "hard-drive": '<line x1="22" x2="2" y1="12" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" x2="6.01" y1="16" y2="16"/><line x1="10" x2="10.01" y1="16" y2="16"/>',
    "home": '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
    "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
    "file-text": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    "file-spreadsheet": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M8 13h2"/><path d="M14 13h2"/><path d="M8 17h2"/><path d="M14 17h2"/>',
    "image": '<rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
    "film": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/><path d="M3 16.5h4"/><path d="M17 3v18"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "code": '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
    "archive": '<rect width="20" height="5" x="2" y="3" rx="1"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/>',
    "terminal": '<polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/>',
    "tag": '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/><circle cx="7.5" cy="7.5" r=".5" fill="currentColor"/>',
    "eye-off": '<path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" x2="22" y1="2" y2="22"/>',
    "refresh-cw": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    "chevron-down": '<path d="m6 9 6 6 6-6"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "copy": '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    "external-link": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    "filter": '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
    "history": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "dot": '<circle cx="12" cy="12" r="5" fill="{color}" stroke="none"/>',
}

# Crisp Vector Flags (20x14 rounded rectangle)
FLAG_SVGS = {
    "en": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="14" viewBox="0 0 20 14">'
        '<defs><clipPath id="c"><rect x="0.5" y="0.5" width="19" height="13" rx="2"/></clipPath></defs>'
        '<g clip-path="url(#c)">'
        '<rect width="20" height="14" fill="#F8FAFC"/>'
        '<rect y="0" width="20" height="1.55" fill="#C81E2B"/>'
        '<rect y="3.1" width="20" height="1.55" fill="#C81E2B"/>'
        '<rect y="6.2" width="20" height="1.55" fill="#C81E2B"/>'
        '<rect y="9.3" width="20" height="1.55" fill="#C81E2B"/>'
        '<rect y="12.4" width="20" height="1.6" fill="#C81E2B"/>'
        '<rect x="0" y="0" width="9.2" height="7.75" fill="#1D3D8A"/>'
        '<circle cx="2.0" cy="1.9" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="4.6" cy="1.9" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="7.2" cy="1.9" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="3.3" cy="3.85" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="5.9" cy="3.85" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="2.0" cy="5.8" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="4.6" cy="5.8" r="0.55" fill="#FFFFFF"/>'
        '<circle cx="7.2" cy="5.8" r="0.55" fill="#FFFFFF"/>'
        '</g>'
        '<rect x="0.5" y="0.5" width="19" height="13" rx="2" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="0.9"/>'
        '</svg>'
    ),
    "he": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="14" viewBox="0 0 20 14">'
        '<defs><clipPath id="c"><rect x="0.5" y="0.5" width="19" height="13" rx="2"/></clipPath></defs>'
        '<g clip-path="url(#c)">'
        '<rect width="20" height="14" fill="#F8FAFC"/>'
        '<rect y="1.7" width="20" height="1.65" fill="#0038B8"/>'
        '<rect y="10.65" width="20" height="1.65" fill="#0038B8"/>'
        '<polygon points="10,4.55 12.15,8.25 7.85,8.25" fill="none" stroke="#0038B8" stroke-width="0.88" stroke-linejoin="miter"/>'
        '<polygon points="10,9.45 12.15,5.75 7.85,5.75" fill="none" stroke="#0038B8" stroke-width="0.88" stroke-linejoin="miter"/>'
        '</g>'
        '<rect x="0.5" y="0.5" width="19" height="13" rx="2" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="0.9"/>'
        '</svg>'
    ),
}

_PIXBUF_CACHE = {}


def get_lucide_pixbuf(name: str, size: int = 15, color: str = "#94A3B8", fill: str = "none") -> GdkPixbuf.Pixbuf:
    cache_key = ("lucide", name, size, color, fill)
    pb = _PIXBUF_CACHE.get(cache_key)
    if pb is not None:
        return pb

    body = LUCIDE_PATHS.get(name, LUCIDE_PATHS["file"]).replace("{color}", color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="{fill}" stroke="{color}" '
        f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        f'{body}</svg>'
    ).encode("utf-8")

    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(size, size)
    loader.write(svg)
    loader.close()
    pb = loader.get_pixbuf()
    _PIXBUF_CACHE[cache_key] = pb
    return pb


def get_flag_pixbuf(lang: str, width: int = 20, height: int = 14) -> GdkPixbuf.Pixbuf:
    cache_key = ("flag", lang, width, height)
    pb = _PIXBUF_CACHE.get(cache_key)
    if pb is not None:
        return pb

    svg = FLAG_SVGS.get(lang, FLAG_SVGS["en"]).encode("utf-8")
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(width, height)
    loader.write(svg)
    loader.close()
    pb = loader.get_pixbuf()
    _PIXBUF_CACHE[cache_key] = pb
    return pb


def make_lucide_image(name: str, size: int = 15, color: str = "#94A3B8", fill: str = "none") -> Gtk.Image:
    return Gtk.Image.new_from_pixbuf(get_lucide_pixbuf(name, size, color, fill))


def make_flag_image(lang: str, width: int = 20, height: int = 14) -> Gtk.Image:
    return Gtk.Image.new_from_pixbuf(get_flag_pixbuf(lang, width, height))


def make_icon_menu_item(icon_name: str, label_text: str, icon_color: str = "#94A3B8") -> Gtk.MenuItem:
    item = Gtk.MenuItem()
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
    img = make_lucide_image(icon_name, 14, icon_color)
    img.set_valign(Gtk.Align.CENTER)
    lbl = Gtk.Label(label=label_text)
    lbl.set_halign(Gtk.Align.START)
    lbl.set_valign(Gtk.Align.CENTER)
    box.pack_start(img, False, False, 0)
    box.pack_start(lbl, True, True, 0)
    item.add(box)
    item._label_widget = lbl
    return item


# =============================================================================
# Categories & File Extension Visual Mapping
# =============================================================================

CATEGORY_SPECS = [
    ("all", "cat_all", None, "Alt+1"),
    ("folders", "cat_folders", None, "Alt+2"),
    ("files", "cat_files", None, "Alt+3"),
    (
        "docs",
        "cat_docs",
        {
            "pdf", "doc", "docx", "odt", "rtf", "txt", "md", "markdown",
            "xls", "xlsx", "ods", "csv", "tsv", "ppt", "pptx", "odp",
            "epub", "djvu", "tex", "org", "pages", "numbers",
        },
        "Alt+4",
    ),
    (
        "images",
        "cat_images",
        {
            "png", "jpg", "jpeg", "webp", "svg", "gif", "bmp", "tif", "tiff",
            "ico", "heic", "heif", "avif", "raw", "cr2", "nef", "arw", "dng",
            "psd", "xcf", "ai", "eps",
        },
        "Alt+5",
    ),
    (
        "video",
        "cat_video",
        {
            "mp4", "mkv", "avi", "mov", "webm", "flv", "wmv", "m4v", "mpg",
            "mpeg", "ts", "m2ts", "3gp", "ogv", "vob", "srt", "ass",
        },
        "Alt+6",
    ),
    (
        "audio",
        "cat_audio",
        {
            "mp3", "flac", "wav", "ogg", "m4a", "aac", "opus", "wma", "aiff",
            "alac", "mid", "midi", "m3u", "m3u8",
        },
        "Alt+7",
    ),
    (
        "code",
        "cat_code",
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
        "cat_archives",
        {
            "zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar", "zst",
            "lz4", "deb", "rpm", "appimage", "iso", "img", "dmg", "cab",
            "flatpak", "snap",
        },
        "Alt+9",
    ),
]

CATEGORY_MAP = {key: exts for key, _tkey, exts, _shortcut in CATEGORY_SPECS}
CATEGORY_TKEY = {key: tkey for key, tkey, _exts, _shortcut in CATEGORY_SPECS}

POPULAR_EXTENSIONS = [
    "pdf", "docx", "xlsx", "txt",
    "png", "jpg", "svg", "webp",
    "mp4", "mkv", "mp3", "flac",
    "py", "js", "json", "sh",
    "zip", "tar.gz", "deb", "AppImage",
]

# Extension -> (lucide_icon_name, accent_color_hex)
EXT_VISUAL_MAP = {
    "pdf": ("file-text", "#F87171"),
    "doc": ("file-text", "#60A5FA"),
    "docx": ("file-text", "#60A5FA"),
    "odt": ("file-text", "#60A5FA"),
    "txt": ("file-text", "#94A3B8"),
    "md": ("file-text", "#94A3B8"),
    "xls": ("file-spreadsheet", "#34D399"),
    "xlsx": ("file-spreadsheet", "#34D399"),
    "ods": ("file-spreadsheet", "#34D399"),
    "csv": ("file-spreadsheet", "#34D399"),
    "ppt": ("file-text", "#FB923C"),
    "pptx": ("file-text", "#FB923C"),
    "png": ("image", "#34D399"),
    "jpg": ("image", "#34D399"),
    "jpeg": ("image", "#34D399"),
    "webp": ("image", "#34D399"),
    "svg": ("image", "#34D399"),
    "gif": ("image", "#34D399"),
    "mp4": ("film", "#C084FC"),
    "mkv": ("film", "#C084FC"),
    "avi": ("film", "#C084FC"),
    "mov": ("film", "#C084FC"),
    "webm": ("film", "#C084FC"),
    "mp3": ("music", "#F472B6"),
    "flac": ("music", "#F472B6"),
    "wav": ("music", "#F472B6"),
    "ogg": ("music", "#F472B6"),
    "m4a": ("music", "#F472B6"),
    "py": ("code", "#38BDF8"),
    "js": ("code", "#FACC15"),
    "ts": ("code", "#38BDF8"),
    "tsx": ("code", "#38BDF8"),
    "jsx": ("code", "#FACC15"),
    "html": ("code", "#FB923C"),
    "css": ("code", "#38BDF8"),
    "json": ("code", "#FBBF24"),
    "yaml": ("code", "#FBBF24"),
    "yml": ("code", "#FBBF24"),
    "sh": ("terminal", "#4ADE80"),
    "bash": ("terminal", "#4ADE80"),
    "zip": ("archive", "#FB7185"),
    "tar": ("archive", "#FB7185"),
    "gz": ("archive", "#FB7185"),
    "tar.gz": ("archive", "#FB7185"),
    "7z": ("archive", "#FB7185"),
    "rar": ("archive", "#FB7185"),
    "deb": ("archive", "#FB7185"),
    "iso": ("archive", "#FB7185"),
    "appimage": ("terminal", "#FB923C"),
    "desktop": ("file", "#94A3B8"),
}

VALID_EXT_RE = re.compile(r"^[a-z0-9]{1,8}$")

CSS = b"""
/* === Modern Utilitarian Theme (Obsidian Precision) === */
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
    box-shadow: none;
    transition: none;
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
.lang-code-lbl {
    font-family: "JetBrainsMono NF", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    font-weight: 700;
    color: #CBD5E1;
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
    padding: 3px 5px;
    min-height: 22px;
    min-width: 22px;
    border-radius: 6px;
    transition: none;
}
.search-clear-btn:hover {
    background-color: rgba(255, 255, 255, 0.08);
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
    transition: none;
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
    transition: none;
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
    transition: none;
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
    transition: none;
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
    transition: none;
}
.subtle-link-btn:hover {
    color: #F87171;
}

/* Dense Results TreeView */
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
    border-right: 1px solid rgba(255, 255, 255, 0.04);
    padding: 6px 10px;
    box-shadow: none;
    transition: none;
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

/* Popover Surfaces */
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
    transition: none;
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
    transition: none;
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
    transition: none;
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
"""


# =============================================================================
# Helpers
# =============================================================================

def format_size(num_bytes: int) -> str:
    if num_bytes < 0:
        return "-"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    val = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        val /= 1024.0
        if val < 1024.0:
            return f"{val:.1f} {unit}"
    return f"{val:.1f} PB"


def format_mtime(ts: float, lang: str) -> str:
    if ts <= 0:
        return "-"
    t = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    try:
        dt = datetime.datetime.fromtimestamp(ts)
        now = datetime.datetime.now()
        hm = dt.strftime("%H:%M")
        if dt.date() == now.date():
            return t["date_today"].format(hm=hm)
        if dt.date() == (now - datetime.timedelta(days=1)).date():
            return t["date_yesterday"].format(hm=hm)
        if dt.year == now.year:
            return dt.strftime("%b %d %H:%M") if lang == "en" else dt.strftime("%d/%m %H:%M")
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return "-"


def format_count_compact(n: int, lang: str) -> str:
    t = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    if n >= 1_000_000:
        return t["items_compact_m"].format(val=n / 1_000_000)
    if n >= 1_000:
        return t["items_compact_k"].format(val=n / 1_000)
    return t["items_compact_n"].format(val=n)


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


def classify_file_visuals(name: str, is_dir: bool, lang: str):
    """Returns (GdkPixbuf, type_badge_markup, type_sort_key)."""
    t = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    if is_dir:
        pb = get_lucide_pixbuf("folder", 15, "#FBBF24", "rgba(251,191,36,0.16)")
        return (
            pb,
            f'<span foreground="#FBBF24" weight="600">{html.escape(t["badge_folder"])}</span>',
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
        pb = get_lucide_pixbuf("file", 15, "#64748B")
        return (
            pb,
            f'<span foreground="#64748B">{html.escape(t["badge_file"])}</span>',
            "z_file",
        )

    icon_name, color = EXT_VISUAL_MAP.get(ext, ("file", "#94A3B8"))
    pb = get_lucide_pixbuf(icon_name, 15, color)
    label = ext.upper()[:8]
    return (
        pb,
        f'<span foreground="{color}" weight="600">{html.escape(label)}</span>',
        f"1_{ext}",
    )


def discover_scopes(lang: str) -> list:
    """Returns list of (label, path_or_empty, lucide_icon_name)."""
    t = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    scopes = [
        (t["all_drives_full"], "", "hard-drive"),
        (t["home_dir"], HOME_STR, "home"),
    ]
    std_dirs = [
        (t["desktop_dir"], HOME_DIR / "Desktop", "monitor"),
        (t["downloads_dir"], HOME_DIR / "Downloads", "download"),
        (t["documents_dir"], HOME_DIR / "Documents", "file-text"),
        (t["pictures_dir"], HOME_DIR / "Pictures", "image"),
        (t["videos_dir"], HOME_DIR / "Videos", "film"),
        (t["music_dir"], HOME_DIR / "Music", "music"),
    ]
    for label, p, icon_name in std_dirs:
        if p.exists() and p.is_dir():
            scopes.append((label, str(p), icon_name))

    if not is_wsl():
        for base in (Path("/media"), Path("/mnt"), Path("/run/media")):
            if not base.exists():
                continue
            try:
                for child in sorted(base.iterdir()):
                    if not child.is_dir():
                        continue
                    if child.name == os.getenv("USER", "") or child.name == HOME_DIR.name:
                        for sub in sorted(child.iterdir()):
                            if sub.is_dir():
                                scopes.append((t["drive_prefix"].format(name=sub.name), str(sub), "hard-drive"))
                    else:
                        scopes.append((t["drive_prefix"].format(name=child.name), str(child), "hard-drive"))
            except PermissionError:
                pass

    return scopes


# =============================================================================
# Main Window
# =============================================================================

class EverythingWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Everything")
        self.set_default_size(1120, 700)
        self.set_position(Gtk.WindowPosition.CENTER)

        icon_file = ICON_PNG if ICON_PNG.exists() else ICON_SVG
        if icon_file.exists():
            try:
                self.set_icon_from_file(str(icon_file))
            except Exception:
                pass

        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        # Persistent language (Default: English)
        self.lang = self.load_language_setting()

        # App State
        self.active_category = "all"
        self.active_ext = ""
        self.active_scope_path = ""
        self.active_scope_label = ""
        self.hide_hidden = False
        self.indexed_count = None

        self.search_timer_id = None
        self.recent_save_timer_id = None
        self.current_search_seq = 0
        self.active_proc = None
        self.is_indexing = False
        self.is_home_indexing = False
        self.recent_searches = self.load_recent_searches()
        self.category_buttons = {}
        self.main_vbox = None

        self.apply_css()
        self.build_ui()
        self.refresh_recent_bar()

        self.connect("key-press-event", self.on_window_key_press)
        self.connect("notify::is-active", self._on_window_active_changed)

        GLib.idle_add(self.load_db_stats_async)
        GLib.idle_add(self.refresh_home_index, False)
        GLib.idle_add(self.check_and_update_index, False)
        GLib.timeout_add_seconds(60, self._periodic_home_refresh)

    def tr(self, key: str, **kwargs) -> str:
        val = TRANSLATIONS.get(self.lang, TRANSLATIONS["en"]).get(key, key)
        return val.format(**kwargs) if kwargs else val

    def load_language_setting(self) -> str:
        try:
            if SETTINGS_PATH.exists():
                data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                lang = data.get("lang", "en")
                if lang in TRANSLATIONS:
                    return lang
        except Exception:
            pass
        return "en"

    def save_language_setting(self, lang: str):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            SETTINGS_PATH.write_text(
                json.dumps({"lang": lang}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def apply_css(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        if screen:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
            )

    def switch_language(self, new_lang: str):
        if new_lang not in TRANSLATIONS or new_lang == self.lang:
            if hasattr(self, "lang_popover"):
                self.lang_popover.popdown()
            return

        # Preserve current query & filters
        saved_query = self.search_entry.get_text() if hasattr(self, "search_entry") else ""
        self.lang = new_lang
        self.save_language_setting(new_lang)

        # Rebuild UI seamlessly in the new language and text direction
        self.build_ui(restore_query=saved_query)
        self.refresh_recent_bar()
        if saved_query.strip() or self.has_active_filters():
            self.trigger_live_refresh()

    # -------------------- UI Construction --------------------

    def build_ui(self, restore_query: str = ""):
        direction = Gtk.TextDirection.RTL if TRANSLATIONS[self.lang]["rtl"] else Gtk.TextDirection.LTR
        Gtk.Widget.set_default_direction(direction)
        self.set_direction(direction)

        # Tear down previous content if rebuilding on language switch
        if self.main_vbox is not None:
            self.remove(self.main_vbox)
            self.main_vbox.destroy()
            self.main_vbox = None
        self.category_buttons = {}

        # Custom Integrated CSD HeaderBar
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_direction(direction)
        header.get_style_context().add_class("modern-header")
        self.set_titlebar(header)

        # Brand identity on Start side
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

        badge_text = (
            format_count_compact(self.indexed_count, self.lang)
            if self.indexed_count is not None
            else self.tr("engine_badge")
        )
        self.index_count_lbl = Gtk.Label(label=badge_text)
        self.index_count_lbl.get_style_context().add_class("index-count-pill")
        self.index_count_lbl.set_valign(Gtk.Align.CENTER)
        brand_box.pack_start(self.index_count_lbl, False, False, 0)
        header.pack_start(brand_box)

        # End side controls: Scope Selector, Refresh Index, Language Flag Switcher
        self.scope_btn = Gtk.MenuButton()
        self.scope_btn.get_style_context().add_class("header-tool-btn")
        scope_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.scope_btn_icon = make_lucide_image("folder", 14, "#FBBF24")
        self.scope_btn_label = Gtk.Label(label=self.tr("all_drives"))
        scope_chev = make_lucide_image("chevron-down", 13, "#8B95A5")
        scope_btn_box.pack_start(self.scope_btn_icon, False, False, 0)
        scope_btn_box.pack_start(self.scope_btn_label, False, False, 0)
        scope_btn_box.pack_start(scope_chev, False, False, 0)
        self.scope_btn.add(scope_btn_box)
        self.scope_btn.set_tooltip_text(self.tr("scope_tooltip"))
        self.scope_popover = self.build_scope_popover()
        self.scope_btn.set_popover(self.scope_popover)
        header.pack_end(self.scope_btn)

        # Language Switcher with Crisp Vector Flag (NO emoji!)
        self.lang_btn = Gtk.MenuButton()
        self.lang_btn.get_style_context().add_class("header-tool-btn")
        lang_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lang_flag = make_flag_image(self.lang, 20, 14)
        lang_code = Gtk.Label(label=self.tr("lang_code"))
        lang_code.get_style_context().add_class("lang-code-lbl")
        lang_chev = make_lucide_image("chevron-down", 12, "#8B95A5")
        lang_btn_box.pack_start(lang_flag, False, False, 0)
        lang_btn_box.pack_start(lang_code, False, False, 0)
        lang_btn_box.pack_start(lang_chev, False, False, 0)
        self.lang_btn.add(lang_btn_box)
        self.lang_btn.set_tooltip_text(self.tr("lang_tooltip"))
        self.lang_popover = self.build_lang_popover()
        self.lang_btn.set_popover(self.lang_popover)
        header.pack_end(self.lang_btn)

        self.index_btn = Gtk.Button()
        self.index_btn.get_style_context().add_class("header-tool-btn")
        self.index_btn.get_style_context().add_class("icon-only-btn")
        self.index_btn.set_image(make_lucide_image("refresh-cw", 14, "#CBD5E1"))
        self.index_btn.set_tooltip_text(self.tr("refresh_tooltip"))
        self.index_btn.set_sensitive(not self.is_indexing)
        self.index_btn.connect("clicked", lambda _b: self.check_and_update_index(True))
        header.pack_end(self.index_btn)

        header.show_all()

        # Root container
        self.main_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(self.main_vbox)

        # === Command Palette Search Deck ===
        cmd_deck = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        cmd_deck.get_style_context().add_class("command-deck")

        self.search_shell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.search_shell.get_style_context().add_class("search-shell")

        self.search_icon_img = make_lucide_image("search", 16, "#6E7889")
        self.search_icon_img.set_valign(Gtk.Align.CENTER)
        self.search_shell.pack_start(self.search_icon_img, False, False, 4)

        search_overlay = Gtk.Overlay()

        self.search_entry = Gtk.Entry()
        self.search_entry.get_style_context().add_class("command-entry")
        self.search_entry.set_has_frame(False)
        self.search_entry.set_alignment(1.0 if TRANSLATIONS[self.lang]["rtl"] else 0.0)
        self.search_entry.connect("changed", self.on_search_changed)
        self.search_entry.connect("activate", self.on_search_activate)
        self.search_entry.connect("focus-in-event", self._on_search_focus_in)
        self.search_entry.connect("focus-out-event", self._on_search_focus_out)
        self.search_entry.connect("key-press-event", self.on_search_entry_key_press)
        search_overlay.add(self.search_entry)

        self.search_placeholder = Gtk.Label(label=self.tr("search_placeholder"))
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

        self.clear_search_btn = Gtk.Button()
        self.clear_search_btn.set_image(make_lucide_image("x", 14, "#8B95A5"))
        self.clear_search_btn.get_style_context().add_class("search-clear-btn")
        self.clear_search_btn.set_valign(Gtk.Align.CENTER)
        self.clear_search_btn.set_tooltip_text(self.tr("clear_search_tooltip"))
        self.clear_search_btn.set_no_show_all(True)
        self.clear_search_btn.connect("clicked", self._on_clear_search_clicked)
        self.search_shell.pack_end(self.clear_search_btn, False, False, 0)

        self.kbd_hint_lbl = Gtk.Label(label="Ctrl+F")
        self.kbd_hint_lbl.get_style_context().add_class("kbd-chip")
        self.kbd_hint_lbl.set_valign(Gtk.Align.CENTER)
        self.search_shell.pack_end(self.kbd_hint_lbl, False, False, 2)

        cmd_deck.pack_start(self.search_shell, False, False, 0)
        self.main_vbox.pack_start(cmd_deck, False, False, 0)

        # === Precision Filter Bar ===
        filter_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        filter_strip.get_style_context().add_class("filter-strip")

        first_radio = None
        for key, tkey, _exts, shortcut in CATEGORY_SPECS:
            label = self.tr(tkey)
            btn = Gtk.RadioButton.new_with_label_from_widget(first_radio, label)
            if first_radio is None:
                first_radio = btn
            btn.set_mode(False)
            btn.get_style_context().add_class("filter-pill")
            btn.set_tooltip_text(self.tr("cat_tooltip", label=label, shortcut=shortcut))
            if key == self.active_category:
                btn.set_active(True)
            btn.connect("toggled", self.on_category_toggled, key)
            self.category_buttons[key] = btn
            filter_strip.pack_start(btn, False, False, 0)

        sep = Gtk.Box()
        sep.get_style_context().add_class("filter-sep")
        filter_strip.pack_start(sep, False, False, 4)

        # Exact Extension Popover Button
        self.ext_btn = Gtk.MenuButton()
        self.ext_btn.get_style_context().add_class("ext-btn")
        ext_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        ext_btn_box.pack_start(make_lucide_image("tag", 13, "#9AA4B4"), False, False, 0)
        self.ext_btn_label = Gtk.Label(label=self.tr("ext_all"))
        ext_btn_box.pack_start(self.ext_btn_label, False, False, 0)
        ext_btn_box.pack_start(make_lucide_image("chevron-down", 12, "#8B95A5"), False, False, 0)
        self.ext_btn.add(ext_btn_box)
        self.ext_btn.set_tooltip_text(self.tr("ext_tooltip"))
        self.ext_popover = self.build_ext_popover()
        self.ext_btn.set_popover(self.ext_popover)
        filter_strip.pack_start(self.ext_btn, False, False, 0)

        # Hide Hidden Files/Folders Toggle
        self.hidden_toggle = Gtk.ToggleButton()
        hid_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        hid_box.pack_start(make_lucide_image("eye-off", 13, "#8E98A8"), False, False, 0)
        hid_box.pack_start(Gtk.Label(label=self.tr("hide_hidden")), False, False, 0)
        self.hidden_toggle.add(hid_box)
        self.hidden_toggle.get_style_context().add_class("filter-pill")
        self.hidden_toggle.set_tooltip_text(self.tr("hide_hidden_tooltip"))
        self.hidden_toggle.set_active(self.hide_hidden)
        self.hidden_toggle.connect("toggled", self.on_hidden_toggled)
        filter_strip.pack_start(self.hidden_toggle, False, False, 2)

        # Reset Filters Button
        self.reset_filters_btn = Gtk.Button()
        rst_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        rst_box.pack_start(make_lucide_image("x", 12, "#FCA5A5"), False, False, 0)
        rst_box.pack_start(Gtk.Label(label=self.tr("reset_filters")), False, False, 0)
        self.reset_filters_btn.add(rst_box)
        self.reset_filters_btn.get_style_context().add_class("reset-filter-btn")
        self.reset_filters_btn.set_no_show_all(True)
        self.reset_filters_btn.connect("clicked", lambda _b: self.reset_all_filters())
        filter_strip.pack_end(self.reset_filters_btn, False, False, 0)

        self.main_vbox.pack_start(filter_strip, False, False, 0)

        # === Compact Recent Searches Strip ===
        self.recent_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.recent_strip.get_style_context().add_class("recent-strip")

        recent_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        recent_hdr.pack_start(make_lucide_image("history", 13, "#647082"), False, False, 0)
        recent_lbl = Gtk.Label(label=self.tr("recent_title"))
        recent_lbl.get_style_context().add_class("recent-title")
        recent_hdr.pack_start(recent_lbl, False, False, 0)
        self.recent_strip.pack_start(recent_hdr, False, False, 0)

        self.recent_chips_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.recent_strip.pack_start(self.recent_chips_box, True, True, 0)

        self.clear_recent_btn = Gtk.Button()
        clr_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        clr_box.pack_start(make_lucide_image("trash", 12, "#647082"), False, False, 0)
        clr_box.pack_start(Gtk.Label(label=self.tr("clear_recent")), False, False, 0)
        self.clear_recent_btn.add(clr_box)
        self.clear_recent_btn.get_style_context().add_class("subtle-link-btn")
        self.clear_recent_btn.connect("clicked", self.on_clear_recent)
        self.recent_strip.pack_end(self.clear_recent_btn, False, False, 0)

        self.main_vbox.pack_start(self.recent_strip, False, False, 0)

        # === Main Content Stack ===
        self.content_stack = Gtk.Stack()
        self.content_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.content_stack.set_transition_duration(90)

        # Columns:
        # 0: icon_pixbuf (GdkPixbuf.Pixbuf)
        # 1: name_markup (str)
        # 2: name_raw (str)
        # 3: type_markup (str)
        # 4: type_sort (str)
        # 5: display_path (str)
        # 6: size_str (str)
        # 7: size_bytes (int64)
        # 8: mtime_str (str)
        # 9: mtime_raw (float)
        # 10: full_path (str)
        # 11: is_dir (bool)
        self.store = Gtk.ListStore(
            GdkPixbuf.Pixbuf, str, str, str, str, str, str, GObject.TYPE_INT64, str, float, str, bool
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
        col_name = Gtk.TreeViewColumn(self.tr("col_name"))
        col_name.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_name.set_fixed_width(310)
        col_name.set_resizable(True)
        col_name.set_sort_column_id(2)

        cell_icon = Gtk.CellRendererPixbuf()
        cell_icon.set_padding(6, 3)
        col_name.pack_start(cell_icon, False)
        col_name.add_attribute(cell_icon, "pixbuf", 0)

        cell_name = Gtk.CellRendererText()
        cell_name.set_property("ellipsize", Pango.EllipsizeMode.END)
        cell_name.set_padding(4, 4)
        col_name.pack_start(cell_name, True)
        col_name.add_attribute(cell_name, "markup", 1)
        self.treeview.append_column(col_name)

        # Column 2: File/Folder Type Badge
        col_type = Gtk.TreeViewColumn(self.tr("col_type"))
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
        col_path = Gtk.TreeViewColumn(self.tr("col_path"))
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

        # Column 4: Size
        col_size = Gtk.TreeViewColumn(self.tr("col_size"))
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
        col_date = Gtk.TreeViewColumn(self.tr("col_modified"))
        col_date.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col_date.set_fixed_width(126)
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
        self.content_stack.add_named(self.build_welcome_page(), "welcome")
        self.content_stack.add_named(self.build_empty_page(), "empty")
        self.main_vbox.pack_start(self.content_stack, True, True, 0)

        # === Context Menu ===
        self.build_context_menu()

        # === Footer Status & Action Bar ===
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.get_style_context().add_class("footer-bar")

        self.status_dot_img = make_lucide_image(
            "dot", 10, "#FB923C" if self.is_indexing else "#34D399"
        )
        self.status_dot_img.set_valign(Gtk.Align.CENTER)
        footer.pack_start(self.status_dot_img, False, False, 0)

        self.status_label = Gtk.Label(
            label=self.tr("status_indexing") if self.is_indexing else self.tr("status_ready")
        )
        self.status_label.get_style_context().add_class("footer-status")
        self.status_label.set_halign(Gtk.Align.START)
        self.status_label.set_valign(Gtk.Align.CENTER)
        footer.pack_start(self.status_label, True, True, 0)

        hints_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hints_box.set_valign(Gtk.Align.CENTER)
        for key_txt, desc_txt in [
            ("Enter", self.tr("hint_open")),
            ("Ctrl+Enter", self.tr("hint_folder")),
            (self.tr("hint_right_click"), self.tr("hint_menu")),
            ("Alt+1..9", self.tr("hint_filter")),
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
        self.main_vbox.pack_start(footer, False, False, 0)

        self.show_all()
        self.update_filter_indicators()

        if restore_query:
            self.search_entry.set_text(restore_query)
            self.search_entry.set_position(-1)
            self.search_placeholder.hide()
            self.clear_search_btn.show()
            self.kbd_hint_lbl.hide()
        else:
            self.content_stack.set_visible_child_name("welcome")

        self.search_entry.grab_focus()

    def build_lang_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.get_style_context().add_class("modern-popover")

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        vbox.set_size_request(165, -1)

        heading = Gtk.Label(label=self.tr("lang_heading"))
        heading.get_style_context().add_class("popover-heading")
        heading.set_halign(Gtk.Align.START)
        vbox.pack_start(heading, False, False, 0)

        for code in ("en", "he"):
            btn = Gtk.Button()
            btn.get_style_context().add_class("popover-item")
            if code == self.lang:
                btn.get_style_context().add_class("selected-item")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
            row.pack_start(make_flag_image(code, 20, 14), False, False, 0)
            lbl = Gtk.Label(label=TRANSLATIONS[code]["lang_name"])
            lbl.set_halign(Gtk.Align.START)
            row.pack_start(lbl, True, True, 0)
            if code == self.lang:
                row.pack_end(make_lucide_image("check", 14, "#FDBA74"), False, False, 0)
            btn.add(row)
            btn.connect("clicked", lambda _b, c=code: self.switch_language(c))
            vbox.pack_start(btn, False, False, 0)

        pop.add(vbox)
        vbox.show_all()
        return pop

    def build_welcome_page(self) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.get_style_context().add_class("empty-state-box")
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_halign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        card.get_style_context().add_class("welcome-card")
        card.set_size_request(580, -1)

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
        t1 = Gtk.Label(label=self.tr("welcome_title"))
        t1.get_style_context().add_class("welcome-title")
        t1.set_halign(Gtk.Align.START)
        t2 = Gtk.Label(label=self.tr("welcome_sub"))
        t2.get_style_context().add_class("welcome-sub")
        t2.set_halign(Gtk.Align.START)
        title_v.pack_start(t1, False, False, 0)
        title_v.pack_start(t2, False, False, 0)
        head_box.pack_start(title_v, False, False, 0)
        card.pack_start(head_box, False, False, 0)

        tips_grid = Gtk.Grid()
        tips_grid.set_column_spacing(10)
        tips_grid.set_row_spacing(8)
        tips_grid.set_column_homogeneous(True)

        tips = [
            ("*.pdf", self.tr("tip_pdf")),
            ("folder: backup", self.tr("tip_folder")),
            ("ext:mp4 2026", self.tr("tip_ext")),
            ("Alt+2 / Alt+4", self.tr("tip_alt")),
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

        outer.pack_start(make_lucide_image("search", 32, "#475569"), False, False, 0)

        self.empty_title_lbl = Gtk.Label(label=self.tr("empty_title"))
        self.empty_title_lbl.get_style_context().add_class("welcome-title")
        outer.pack_start(self.empty_title_lbl, False, False, 0)

        self.empty_sub_lbl = Gtk.Label(label=self.tr("empty_sub"))
        self.empty_sub_lbl.get_style_context().add_class("welcome-sub")
        outer.pack_start(self.empty_sub_lbl, False, False, 0)

        reset_btn = Gtk.Button(label=self.tr("empty_reset_btn"))
        reset_btn.get_style_context().add_class("header-tool-btn")
        reset_btn.set_halign(Gtk.Align.CENTER)
        reset_btn.connect("clicked", lambda _b: self.reset_all_filters())
        outer.pack_start(reset_btn, False, False, 6)
        return outer

    def build_scope_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.get_style_context().add_class("modern-popover")

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        vbox.set_size_request(255, -1)

        heading = Gtk.Label(label=self.tr("scope_heading"))
        heading.get_style_context().add_class("popover-heading")
        heading.set_halign(Gtk.Align.START)
        vbox.pack_start(heading, False, False, 0)

        self.scope_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        vbox.pack_start(self.scope_list_box, False, False, 0)

        vbox.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)

        custom_btn = Gtk.Button()
        custom_btn.get_style_context().add_class("popover-item")
        cbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cbox.pack_start(make_lucide_image("folder-open", 14, "#FBBF24"), False, False, 0)
        clbl = Gtk.Label(label=self.tr("choose_custom_folder"))
        clbl.set_halign(Gtk.Align.START)
        cbox.pack_start(clbl, True, True, 0)
        custom_btn.add(cbox)
        custom_btn.connect("clicked", self.on_choose_custom_scope)
        vbox.pack_start(custom_btn, False, False, 0)

        pop.add(vbox)
        self.populate_scope_items()
        vbox.show_all()
        return pop

    def populate_scope_items(self):
        for child in self.scope_list_box.get_children():
            self.scope_list_box.remove(child)

        for label, path_str, icon_name in discover_scopes(self.lang):
            btn = Gtk.Button()
            btn.get_style_context().add_class("popover-item")
            is_sel = (path_str == self.active_scope_path)
            if is_sel:
                btn.get_style_context().add_class("selected-item")
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            color = "#FDBA74" if is_sel else "#94A3B8"
            row_box.pack_start(make_lucide_image(icon_name, 14, color), False, False, 0)
            lbl = Gtk.Label(label=label)
            lbl.set_halign(Gtk.Align.START)
            row_box.pack_start(lbl, True, True, 0)
            if is_sel:
                row_box.pack_end(make_lucide_image("check", 13, "#FDBA74"), False, False, 0)
            btn.add(row_box)
            btn.connect("clicked", self.on_scope_selected, label, path_str)
            self.scope_list_box.pack_start(btn, False, False, 0)

        self.scope_list_box.show_all()

    def build_ext_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.get_style_context().add_class("modern-popover")

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vbox.set_size_request(275, -1)

        heading = Gtk.Label(label=self.tr("ext_heading"))
        heading.get_style_context().add_class("popover-heading")
        heading.set_halign(Gtk.Align.START)
        vbox.pack_start(heading, False, False, 0)

        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.ext_custom_entry = Gtk.Entry()
        self.ext_custom_entry.get_style_context().add_class("popover-entry")
        self.ext_custom_entry.set_placeholder_text(self.tr("ext_placeholder"))
        self.ext_custom_entry.set_text(self.active_ext)
        self.ext_custom_entry.connect("activate", self.on_custom_ext_apply)
        entry_row.pack_start(self.ext_custom_entry, True, True, 0)

        apply_btn = Gtk.Button(label=self.tr("ext_apply"))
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

        clear_ext_btn = Gtk.Button(label=self.tr("ext_clear"))
        clear_ext_btn.get_style_context().add_class("popover-item")
        clear_ext_btn.connect("clicked", lambda _b: self.set_active_ext(""))
        vbox.pack_start(clear_ext_btn, False, False, 0)

        pop.add(vbox)
        vbox.show_all()
        return pop

    def build_context_menu(self):
        self.context_menu = Gtk.Menu()
        self.context_menu.get_style_context().add_class("modern-menu")

        item_open_folder = make_icon_menu_item("folder-open", self.tr("ctx_open_folder"), "#FBBF24")
        item_open_folder.connect("activate", lambda _i: self.open_selected_source_folder())
        self.context_menu.append(item_open_folder)

        item_open_file = make_icon_menu_item("external-link", self.tr("ctx_open_file"), "#CBD5E1")
        item_open_file.connect("activate", lambda _i: self.open_selected_file())
        self.context_menu.append(item_open_file)

        item_open_term = make_icon_menu_item("terminal", self.tr("ctx_open_term"), "#4ADE80")
        item_open_term.connect("activate", lambda _i: self.open_selected_in_terminal())
        self.context_menu.append(item_open_term)

        self.context_menu.append(Gtk.SeparatorMenuItem())

        self.item_scope_here = make_icon_menu_item("filter", self.tr("ctx_scope_here"), "#FB923C")
        self.item_scope_here.connect("activate", lambda _i: self.scope_to_selected_folder())
        self.context_menu.append(self.item_scope_here)

        self.item_filter_ext = make_icon_menu_item("tag", self.tr("ctx_filter_ext", ext=""), "#38BDF8")
        self.item_filter_ext.connect("activate", lambda _i: self.filter_by_selected_ext())
        self.context_menu.append(self.item_filter_ext)

        self.context_menu.append(Gtk.SeparatorMenuItem())

        item_copy_path = make_icon_menu_item("copy", self.tr("ctx_copy_path"), "#94A3B8")
        item_copy_path.connect("activate", lambda _i: self.copy_selected_text(full=True))
        self.context_menu.append(item_copy_path)

        item_copy_name = make_icon_menu_item("file-text", self.tr("ctx_copy_name"), "#94A3B8")
        item_copy_name.connect("activate", lambda _i: self.copy_selected_text(full=False))
        self.context_menu.append(item_copy_name)

        self.context_menu.show_all()

    # -------------------- Filter State Handlers --------------------

    def _on_search_focus_in(self, _w, _e):
        self.search_shell.get_style_context().add_class("focused")
        self.search_icon_img.set_from_pixbuf(get_lucide_pixbuf("search", 16, "#FB923C"))
        return False

    def _on_search_focus_out(self, _w, _e):
        self.search_shell.get_style_context().remove_class("focused")
        self.search_icon_img.set_from_pixbuf(get_lucide_pixbuf("search", 16, "#6E7889"))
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
        if self.has_active_filters():
            self.reset_filters_btn.show()
        else:
            self.reset_filters_btn.hide()

        if self.active_scope_path:
            short = self.active_scope_label or os.path.basename(self.active_scope_path) or self.active_scope_path
            if len(short) > 22:
                short = short[:20] + "..."
            self.scope_btn_label.set_text(short)
            self.scope_btn.get_style_context().add_class("scope-active")
        else:
            self.scope_btn_label.set_text(self.tr("all_drives"))
            self.scope_btn.get_style_context().remove_class("scope-active")

        if self.active_ext:
            self.ext_btn_label.set_text(f".{self.active_ext}")
            self.ext_btn.get_style_context().add_class("active-pill")
        else:
            self.ext_btn_label.set_text(self.tr("ext_all"))
            self.ext_btn.get_style_context().remove_class("active-pill")

    def on_category_toggled(self, btn: Gtk.RadioButton, cat_key: str):
        if not btn.get_active():
            return
        self.active_category = cat_key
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
        self.active_scope_label = label if path_str else ""
        self.scope_popover.popdown()
        self.populate_scope_items()
        self.update_filter_indicators()
        self.trigger_live_refresh()

    def on_choose_custom_scope(self, _btn):
        self.scope_popover.popdown()
        dialog = Gtk.FileChooserDialog(
            title=self.tr("choose_folder_title"),
            parent=self,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            self.tr("choose_folder_ok"), Gtk.ResponseType.OK,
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
        self.active_scope_label = ""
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
            self.status_label.set_text(self.tr("status_ready"))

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
            self.status_label.set_text(self.tr("status_ready"))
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
        lang_snapshot = self.lang

        if any(t.startswith(".") for t in tokens):
            eff_hide_hidden = False

        plocate_bin = shutil.which("plocate") or "/usr/bin/plocate"
        cmd = [plocate_bin, "-i", "-N"]
        db_arg = get_active_db_arg()
        if db_arg:
            cmd.extend(["-d", db_arg])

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
            ext_rx = "|".join(re.escape(e) for e in sorted(cat_exts))
            use_regex = True
            home_esc = re.escape(HOME_STR)
            patterns = [f"^({home_esc}/[^.]|/media|/mnt|/run/media).*\\.({ext_rx})$"]
        elif not patterns and eff_ext and not eff_scope:
            home_esc = re.escape(HOME_STR)
            use_regex = True
            patterns = [f"^({home_esc}/[^.]|/media|/mnt|/run/media).*\\.{re.escape(eff_ext)}$"]

        if eff_ext and not use_regex:
            patterns.append(f"*.{eff_ext}")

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

            filtered_paths = []
            seen_paths = set()
            scope_prefix = (eff_scope.rstrip("/") + "/") if eff_scope else ""

            for p in raw_lines:
                if p in seen_paths:
                    continue
                seen_paths.add(p)
                if scope_prefix and not (p.startswith(scope_prefix) or p == eff_scope.rstrip("/")):
                    continue
                if eff_hide_hidden:
                    rel = p[len(HOME_STR) + 1:] if p.startswith(HOME_STR + "/") else p.lstrip("/")
                    if any(part.startswith(".") for part in rel.split("/")):
                        continue

                base_low = os.path.basename(p).lower()
                if eff_ext and not base_low.endswith("." + eff_ext):
                    continue

                if cat_exts is not None:
                    ext = base_low.rsplit(".", 1)[-1] if "." in base_low else ""
                    if ext not in cat_exts:
                        continue

                filtered_paths.append(p)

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

            raw_rows = []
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
                    if eff_cat in ("folders", "files"):
                        continue

                if eff_cat == "folders" and not is_dir:
                    continue
                if eff_cat == "files" and is_dir:
                    continue
                if (cat_exts is not None or eff_ext) and is_dir:
                    continue

                total_matched += 1
                if len(raw_rows) >= MAX_RESULTS:
                    continue

                name = os.path.basename(p) or p
                parent = os.path.dirname(p) or "/"
                display_parent = "\u200e" + shorten_home(parent)
                name_markup = highlight_name_markup(name, tokens)
                size_str = "-" if is_dir else format_size(size_bytes)
                mtime_str = format_mtime(mtime_raw, lang_snapshot)

                raw_rows.append((
                    name,
                    is_dir,
                    name_markup,
                    display_parent,
                    size_str,
                    size_bytes,
                    mtime_str,
                    mtime_raw,
                    p,
                ))

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            GLib.idle_add(
                self.update_results_ui,
                seq,
                raw_rows,
                total_matched,
                elapsed_ms,
                eff_cat,
                eff_ext,
            )

        threading.Thread(target=worker, daemon=True).start()

    def update_results_ui(
        self,
        seq: int,
        raw_rows: list,
        total_matched: int,
        elapsed_ms: float,
        eff_cat: str,
        eff_ext: str,
    ):
        if seq != self.current_search_seq:
            return False

        self.treeview.set_model(None)
        try:
            self.store.clear()
            for (
                name,
                is_dir,
                name_markup,
                display_parent,
                size_str,
                size_bytes,
                mtime_str,
                mtime_raw,
                full_path,
            ) in raw_rows:
                icon_pb, type_markup, type_sort = classify_file_visuals(name, is_dir, self.lang)
                self.store.append((
                    icon_pb,
                    name_markup,
                    name.lower(),
                    type_markup,
                    type_sort,
                    display_parent,
                    size_str,
                    int(size_bytes),
                    mtime_str,
                    float(mtime_raw),
                    full_path,
                    is_dir,
                ))
        finally:
            self.treeview.set_model(self.store)

        self.latency_badge.set_text(f"{elapsed_ms:.1f}ms")
        self.latency_badge.show()

        if not raw_rows:
            self.content_stack.set_visible_child_name("empty")
            self.status_label.set_text(self.tr("status_zero", ms=elapsed_ms))
            return False

        self.content_stack.set_visible_child_name("results")

        parts = []
        if eff_cat != "all":
            parts.append(self.tr(CATEGORY_TKEY[eff_cat]))
        if eff_ext:
            parts.append(f".{eff_ext}")
        if self.active_scope_path:
            scope_lbl = self.active_scope_label or os.path.basename(self.active_scope_path)
            parts.append(self.tr("status_in_scope", scope=scope_lbl))
        flt = f" ({' / '.join(parts)})" if parts else ""

        if total_matched > len(raw_rows):
            msg = self.tr("status_count_more", shown=len(raw_rows), total=total_matched, flt=flt, ms=elapsed_ms)
        else:
            msg = self.tr("status_count", shown=len(raw_rows), flt=flt, ms=elapsed_ms)
        self.status_label.set_text(msg)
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

        if state == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_f, Gdk.KEY_l):
            self.search_entry.grab_focus()
            self.search_entry.select_region(0, -1)
            return True

        if state == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.open_selected_source_folder()
            return True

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

                base = os.path.basename(full_path)
                if not is_dir and "." in base and not base.startswith("."):
                    ext = base.rsplit(".", 1)[-1].lower()
                    if VALID_EXT_RE.match(ext):
                        self.item_filter_ext._label_widget.set_text(
                            self.tr("ctx_filter_ext", ext=ext)
                        )
                        self.item_filter_ext.show()
                    else:
                        self.item_filter_ext.hide()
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
            self.status_label.set_text(self.tr("status_opened", path=shorten_home(full_path)))
        except Exception as e:
            self.status_label.set_text(self.tr("status_err_open", err=e))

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
            self.status_label.set_text(self.tr("status_opened_folder", path=shorten_home(parent_dir)))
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
                    self.status_label.set_text(
                        self.tr("status_opened_folder", path=shorten_home(parent_dir))
                    )
                    return
            except Exception:
                pass

        try:
            subprocess.Popen(["xdg-open", parent_dir], start_new_session=True)
            self.status_label.set_text(self.tr("status_opened_folder", path=shorten_home(parent_dir)))
        except Exception as e:
            self.status_label.set_text(self.tr("status_err_folder", err=e))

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
                    self.status_label.set_text(self.tr("status_opened_term", path=shorten_home(target_dir)))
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
            if VALID_EXT_RE.match(ext):
                self.set_active_ext(ext)

    def copy_selected_text(self, full: bool = True):
        full_path, _is_dir = self.get_selected_row_info()
        if not full_path:
            return
        text = full_path if full else os.path.basename(full_path)
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        clipboard.store()
        self.status_label.set_text(self.tr("status_copied", text=shorten_home(text)))

    # -------------------- Multi-Drive Indexing & Stats --------------------

    def load_db_stats_async(self):
        def worker():
            plocate_bin = shutil.which("plocate") or "/usr/bin/plocate"
            cmd = [plocate_bin, "-c", ""]
            if DB_PATH.exists() and DB_PATH.stat().st_size > 0:
                cmd = [plocate_bin, "-d", str(DB_PATH), "-c", ""]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                if res.returncode == 0 and res.stdout.strip().isdigit():
                    count = int(res.stdout.strip())

                    def _apply():
                        self.indexed_count = count
                        self.index_count_lbl.set_text(format_count_compact(count, self.lang))
                        return False

                    GLib.idle_add(_apply)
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

    def _on_window_active_changed(self, _win, _pspec):
        if self.get_property("is-active"):
            self.refresh_home_index(False)

    def _periodic_home_refresh(self):
        self.refresh_home_index(False)
        return True

    def refresh_home_index(self, force: bool = False):
        """
        Fast Tier-1 index of $HOME (~1-2s) so newly created/downloaded files
        appear automatically without waiting for a full all-drives rescan.
        """
        if self.is_home_indexing:
            return False

        needs_update = force or (not HOME_DB_PATH.exists())
        if not needs_update and HOME_DB_PATH.exists():
            try:
                age_sec = time.time() - HOME_DB_PATH.stat().st_mtime
                if age_sec > 20:
                    needs_update = True
            except OSError:
                needs_update = True

        if not needs_update:
            return False

        self.is_home_indexing = True

        def home_worker():
            tmp_db = CACHE_DIR / "home.db.tmp"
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
                "--prunepaths", PRUNE_PATHS,
                "--prunenames", HOME_PRUNE_NAMES,
                "-U", HOME_STR,
                "-o", str(tmp_db),
            ]
            ok = False
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
                if res.returncode == 0 and tmp_db.exists() and tmp_db.stat().st_size > 0:
                    os.replace(tmp_db, HOME_DB_PATH)
                    ok = True
            except Exception:
                pass
            finally:
                try:
                    if tmp_db.exists():
                        tmp_db.unlink()
                except Exception:
                    pass

            def on_home_done():
                self.is_home_indexing = False
                if ok and (self.search_entry.get_text().strip() or self.has_active_filters()):
                    self.trigger_live_refresh()
                return False

            GLib.idle_add(on_home_done)

        threading.Thread(target=home_worker, daemon=True).start()
        return False

    def check_and_update_index(self, force: bool = False):
        if force:
            self.refresh_home_index(True)

        if self.is_indexing:
            return False

        needs_update = force or (not DB_PATH.exists())
        if not needs_update and DB_PATH.exists():
            age_sec = time.time() - DB_PATH.stat().st_mtime
            if age_sec > 1800:  # Auto-refresh full all-drives DB every 30 minutes
                needs_update = True

        if not needs_update:
            return False

        self.is_indexing = True
        self.index_btn.set_sensitive(False)
        self.status_dot_img.set_from_pixbuf(get_lucide_pixbuf("dot", 10, "#FB923C"))
        self.status_label.set_text(self.tr("status_indexing"))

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
                self.status_dot_img.set_from_pixbuf(get_lucide_pixbuf("dot", 10, "#34D399"))
                if ok:
                    self.status_label.set_text(self.tr("status_indexed_ok"))
                    self.populate_scope_items()
                    self.load_db_stats_async()
                    if self.search_entry.get_text().strip() or self.has_active_filters():
                        self.trigger_live_refresh()
                else:
                    self.status_label.set_text(self.tr("status_indexed_fallback"))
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
