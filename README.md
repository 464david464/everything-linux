<p align="right">
  <strong>English</strong> | <a href="README.he.md">עברית</a>
</p>

# Everything Linux

A fast desktop file and folder search application for **Linux** that searches across all drives in milliseconds. Powered by **`plocate`** and built with **Python + GTK3**.

<p align="center">
  <img src="screen-shots/EN/search-results.png" alt="Everything Linux — instant search results across all drives" width="100%">
</p>

<table>
  <tr>
    <td width="50%"><img src="screen-shots/EN/home.png" alt="Home screen with search tips"></td>
    <td width="50%"><img src="screen-shots/EN/extension-filter.png" alt="Filter by exact file extension"></td>
  </tr>
  <tr>
    <td align="center"><sub>Home screen with quick search tips</sub></td>
    <td align="center"><sub>Filter by exact file extension</sub></td>
  </tr>
</table>

> **Platform note:** This application is for **Linux only** (relies on `plocate` and GTK3). For Windows, use the native [voidtools Everything](https://www.voidtools.com/).

## Quick Install (One Command)

Run the following command in your terminal. It checks dependencies, installs the app, creates Desktop and Application Menu shortcuts, adds the `everything-linux` CLI command, and builds the initial index across all mounted drives:

```bash
curl -fsSL https://raw.githubusercontent.com/464david464/everything-linux/main/install.sh | bash
```

### Install the .deb package (Ubuntu / Linux Mint / Debian)

Download `everything-linux_<version>_all.deb` from the [latest release](https://github.com/464david464/everything-linux/releases/latest), then double-click it or run:

```bash
sudo apt install ./everything-linux_*_all.deb
```

`apt` installs all dependencies automatically. The app appears in your Applications menu and as the `everything-linux` command; the file index is built on first launch. Remove with `sudo apt remove everything-linux`.

To build the package yourself: `packaging/build-deb.sh 1.0.0` (output goes to `dist/`).

### Manual Install via Git
```bash
git clone https://github.com/464david464/everything-linux.git
cd everything-linux
chmod +x install.sh
./install.sh
```

### Requirements
- Linux (supports Ubuntu / Linux Mint / Debian, **Arch Linux / Manjaro / EndeavourOS**, and **Fedora**)
- `plocate`
- `python3`, PyGObject + GTK3 (`python3-gi` / `python-gobject`, `gtk3`), `librsvg`

The installer automatically checks and installs missing packages via `apt`, `pacman`, or `dnf`.

## Features

- **Instant multi-drive search:** Sub-10ms live search across `/`, including secondary and external drives mounted under `/media`, `/mnt`, and `/run/media`.
- **Filtering by folder type, file type, extension, and location:**
  - Quick category filters: All, Folders, Files, Documents, Images, Video, Audio, Code, Archives.
  - Exact file extension filter (pick from common extensions or enter any custom extension).
  - Drive / folder scope selector (all drives, Home, Desktop, Downloads, Documents, mounted external drives, or any custom folder).
  - Toggle to hide or show hidden dotfiles and dot-directories.
- **Inline search operators:**
  - `*.pdf` — glob extension matching
  - `ext:mp4` — filter by extension
  - `folder:` / `file:` — restrict results to folders only or files only
- **Recent searches:** Automatically stores recent queries for one-click reuse, with an option to clear history.
- **Right-click context menu:**
  - Open containing folder and highlight the file in the file manager
  - Open file or folder
  - Open terminal in the containing folder
  - Scope search to the selected folder or filter by its file extension
  - Copy full path or filename
- **Sortable columns:** Sort results by name, type, path, size, or modification date.
- **Multi-language support:** Defaults to **English (LTR)** with instant live switching to **Hebrew (RTL)** via the top-bar flag menu (saved automatically).

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+F` / `Ctrl+L` | Focus search bar |
| `↓` / `↑` | Move between search bar and results list |
| `Enter` | Open selected file or folder |
| `Ctrl+Enter` | Open containing folder and highlight file |
| `Ctrl+C` | Copy full path of selected item |
| `Alt+1` – `Alt+9` | Switch category filters |
| `Esc` | Clear search / reset active filters |

## Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/464david464/everything-linux/main/uninstall.sh | bash
```
Or locally:
```bash
~/.local/share/everything-linux/uninstall.sh
```

## License

MIT License — see [LICENSE](LICENSE).

---

Built and shared with ❤️ for the open-source community by **Antigravity** (Google DeepMind)