"""The user's own settings of removed apps: moved to a backup folder when asked, never deleted. No GTK here."""

import datetime
import os
import re
import shutil
import subprocess
from pathlib import Path

HOME = Path.home()
BACKUP = HOME / ".config/kiro-lean/backup"

# package: (process names, folders and files in the home folder). Hand-made: a package does not say what it uses there.
# claude-code is left out on purpose: ~/.claude also holds a person's own work.
SETTINGS = {
    "brave-bin": (("brave",), (".config/BraveSoftware", ".cache/BraveSoftware")),
    "chromium": (("chromium",), (".config/chromium", ".cache/chromium")),
    "firefox": (("firefox",), (".mozilla/firefox", ".config/mozilla/firefox", ".cache/mozilla/firefox")),
    "vivaldi": (("vivaldi-bin",), (".config/vivaldi", ".cache/vivaldi")),
    "thunderbird": (("thunderbird",), (".thunderbird", ".cache/thunderbird")),
    "visual-studio-code-bin": (("code",), (".config/Code", ".vscode")),
    "sublime-text-4": (("sublime_text",), (".config/sublime-text", ".cache/sublime-text")),
    "gimp": (("gimp",), (".config/GIMP", ".cache/gimp")),
    "inkscape": (("inkscape",), (".config/inkscape", ".cache/inkscape")),
    "obs-studio": (("obs",), (".config/obs-studio",)),
    "qbittorrent": (("qbittorrent",), (".config/qBittorrent", ".local/share/qBittorrent", ".cache/qBittorrent")),
    "libreoffice-fresh": (("soffice.bin",), (".config/libreoffice",)),
    "vlc": (("vlc",), (".config/vlc", ".local/share/vlc", ".cache/vlc")),
    "flameshot-git": (("flameshot",), (".config/flameshot",)),
    "nomacs": (("nomacs",), (".config/nomacs",)),
    "meld": ((), (".local/share/meld",)),
    "shortwave": (("shortwave",), (".local/share/Shortwave", ".cache/Shortwave")),
    "rhythmbox": (("rhythmbox",), (".local/share/rhythmbox", ".cache/rhythmbox")),
    "hypnotix": ((), (".cache/hypnotix",)),
    "celluloid": (("celluloid",), (".config/celluloid",)),
    "transmission-gtk": (("transmission-gt",), (".config/transmission", ".cache/transmission")),
    "timeshift": ((), (".config/timeshift",)),
}

# Test programs, a VPN helper and Qt's developer tools (they come with VirtualBox), whose packages other apps need: Lean
# and Ultra lean take them out of this user's menu only
MENU_ENTRIES = ("vkcube", "vkcubepp", "qv4l2", "qvidcap", "stoken-gui", "stoken-gui-small",
                "assistant", "designer", "linguist", "qdbusviewer", "yad-settings", "yad-icon-browser")
SYSTEM_MENU = Path("/usr/share/applications")
USER_MENU = HOME / ".local/share/applications"
# Files of the first versions have more text after these words
_MARK = "# Hidden by Kiro Lean"

_CURSOR = re.compile(r"Bibata-[A-Za-z-]+")
_CURSOR_FALLBACK = "capitaine-cursors"
_CURSOR_FILES = (".config/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml", ".config/gtk-3.0/settings.ini",
                 ".config/gtk-4.0/settings.ini", ".config/kcminputrc", ".icons/default/index.theme", ".gtkrc-2.0",
                 ".Xresources")


def _paths(package):
    _processes, folders = SETTINGS.get(package, ((), ()))
    return [folder for folder in folders if (HOME / folder).exists()]


def with_settings(packages):
    """The packages whose settings this app knows and that are there."""
    return [p for p in packages if _paths(p)]


def size(packages):
    """Bytes on disk of these packages' settings; slow with a big browser profile, so not in the GTK thread."""
    total = 0
    for package in packages:
        for folder in _paths(package):
            for root, _dirs, files in os.walk(HOME / folder):
                for name in files:
                    try:
                        total += os.lstat(os.path.join(root, name)).st_size
                    except OSError:
                        continue
    return total


def menu_entries():
    """{entry: its name in the menu} of what Lean and Ultra lean would hide here; a user's own file is left alone."""
    out = {}
    for entry in MENU_ENTRIES:
        try:
            text = (SYSTEM_MENU / f"{entry}.desktop").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not (USER_MENU / f"{entry}.desktop").exists():
            name = re.search(r"^Name=(.*)$", text, re.M)
            out[entry] = name.group(1).strip() if name else entry
    return out


def hidden_entries():
    """The files with which this app hides menu entries."""
    out = []
    for entry in MENU_ENTRIES:
        path = USER_MENU / f"{entry}.desktop"
        try:
            if _MARK in path.read_text(encoding="utf-8", errors="replace"):
                out.append(path)
        except OSError:
            continue
    return out


def hide_entries():
    """Hide the menu entries; return the names that are gone from the menu."""
    done = []
    for entry, name in menu_entries().items():
        try:
            USER_MENU.mkdir(parents=True, exist_ok=True)
            (USER_MENU / f"{entry}.desktop").write_text(
                f"[Desktop Entry]\n{_MARK}. Put back in Kiro Lean shows it again, or delete this file.\nType=Application\nName={name}\nNoDisplay=true\nHidden=true\n", encoding="utf-8")
        except OSError:
            continue
        done.append(name)
    return done


def show_entries():
    """Show the hidden menu entries again; return how many."""
    paths = hidden_entries()
    for path in paths:
        path.unlink(missing_ok=True)
    return len(paths)


def _running():
    names = set()
    for comm in Path("/proc").glob("[0-9]*/comm"):
        try:
            names.add(comm.read_text(encoding="utf-8", errors="replace").strip())
        except OSError:
            continue
    return names


def back_up(packages):
    """Move the settings to a new dated backup folder; return (folder or None, [packages that could not be moved])."""
    folder = BACKUP / f"{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}"
    running = _running()
    moved, left = False, []
    for package in packages:
        if running.intersection(SETTINGS[package][0]):
            left.append(package)
            continue
        for path in _paths(package):
            target = folder / package / path
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(HOME / path, target)
                moved = True
            except (OSError, shutil.Error):
                if package not in left:
                    left.append(package)
    return (folder if moved else None), left


def put_back(packages):
    """Return the newest backup of these packages' settings; whatever is there by now stays. Return who got theirs."""
    done = []
    for package in packages:
        backups = sorted(BACKUP.glob(f"*/{package}"), reverse=True)
        if not backups:
            continue
        for path in SETTINGS.get(package, ((), ()))[1]:
            source, target = backups[0] / path, HOME / path
            if not source.exists() or target.exists():
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(source, target)
            except (OSError, shutil.Error):
                continue
            if package not in done:
                done.append(package)
        _drop_empty(backups[0])
    return done


def _drop_empty(folder):
    for root, _dirs, _files in os.walk(folder, topdown=False):
        try:
            os.rmdir(root)
        except OSError:
            continue
    try:
        folder.parent.rmdir()
    except OSError:
        pass


def cursor_fallback():
    """After Bibata is gone: the cursor that is always there, in the user's own settings."""
    if not Path("/usr/share/icons", _CURSOR_FALLBACK).is_dir():
        return
    for name in _CURSOR_FILES:
        path = HOME / name
        try:
            text = path.read_text(encoding="utf-8")
            if _CURSOR.search(text):
                path.write_text(_CURSOR.sub(_CURSOR_FALLBACK, text), encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    for get, put in ((["gsettings", "get", "org.gnome.desktop.interface", "cursor-theme"],
                      ["gsettings", "set", "org.gnome.desktop.interface", "cursor-theme", _CURSOR_FALLBACK]),
                     (["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeName"],
                      ["xfconf-query", "-c", "xsettings", "-p", "/Gtk/CursorThemeName", "-s", _CURSOR_FALLBACK])):
        try:
            if "Bibata" in subprocess.run(get, capture_output=True, text=True, timeout=10, check=False).stdout:
                subprocess.run(put, capture_output=True, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
