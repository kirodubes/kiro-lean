"""What is installed, what Lean removes, what a removal really takes, and the choice file. No GTK here."""

import datetime
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from kln_i18n import N_, _

DATA = Path(__file__).resolve().parent / "data"
LOCAL_DB = Path("/var/lib/pacman/local")
SESSIONS = Path("/usr/share/xsessions")
STATE = Path("/var/lib/kiro-lean/removed")
# The KiroTux installer writes the apps that were unticked there, in the same one-name-per-line form
INSTALLER_RECORD = Path("/etc/kiro-extras-removed")

# The titles in optional.txt, listed here so that they get translated
TITLES = (
    N_("System services"), N_("Themes and cursors"), N_("Web browsers"), N_("Media and graphics"),
    N_("Editors and office"), N_("Terminal tools"), N_("System information"), N_("Accessibility"), N_("Bluetooth"),
    N_("Printing and scanning"), N_("Backup"), N_("Package tools"), N_("Archive tools"), N_("Fonts"),
    N_("Desktop extras"), N_("AI tools"), N_("Kiro tools"), N_("KiroTux Plasma settings"), N_("Apps of your desktop"),
)

# A choice file with a fixed place, made with Ctrl + click on Save my choice; without it the list that comes with the app
PERSONAL = Path.home() / ".config/kiro-lean/my-choice.txt"
PERSONAL_SHIPPED = DATA / "my-choice.txt"
MODULES = Path("/usr/lib/modules")
# What belongs to one kernel and goes with it
KERNEL_PARTS = ("-headers", "-nvidia", "-nvidia-open", "-zfs")

# What people got with a donation: never removed, not even along with something else (Erik, 2027-01-01)
PREMIUM = re.compile(r"^(.+-premium|kirotux-wallpapers.*|kiro-atelier)$")

# What Ultra lean leaves alone because Kiro itself uses it; Customize still offers all of them. Found by comparing every
# command of the 402 packages that went on a real computer with Kiro's own scripts (2027-01-01)
ULTRA_KEEP = (
    "most",  # PAGER in Kiro's shells: man and git log
    "rate-mirrors",  # kiro-fix-mirrors, which Put back may need
    "pacman-contrib",  # kiro-audit
    "7zip", "unrar", "unzip",  # the extract function of the shells
    "lshw",  # its menu entry in kiro-system-files does not hide itself
    "lsb-release", "python-pywal16",  # window manager themes
    "yad", "zenity",  # windows of Kiro's scripts
    # the look of KiroTux Plasma: Ultra lean promises that the desktop stays
    "kiro-plasma-system-settings", "kiro-plasma-window-management", "kiro-plasma-keybindings",
    "kiro-plasma-dolphin", "kiro-plasma-konsole", "kiro-plasma-servicemenus",
)

_NAME = re.compile(r"^[a-z0-9@._+-]+$")
_BREAKS = re.compile(r"removing (\S+) breaks dependency .* required by (\S+)")


class PlanError(Exception):
    """pacman could not say what a removal would take."""


@dataclass
class Plan:
    """One removal: the chosen apps that go, what goes with them, and the apps that stay and why."""

    remove: list = field(default_factory=list)
    along: list = field(default_factory=list)
    kept: dict = field(default_factory=dict)
    size: int = 0
    last_browser: bool = False


def _lines(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def categories():
    """[(title, [package, ...])] that the app offers, in the order of optional.txt."""
    out = []
    for line in _lines(DATA / "optional.txt"):
        if line.startswith("### "):
            out.append((line[4:], []))
        elif not line.startswith("#"):
            out[-1][1].append(line)
    return out


def offered():
    """Every package name the app may remove or put back."""
    return {p for _title, pkgs in categories() for p in pkgs if not PREMIUM.match(p)}


def protected():
    """The core packages of every Kiro and KiroTux ISO: a removal never takes one of these."""
    return {line for line in _lines(DATA / "protected.txt") if not line.startswith("#")}


def installed():
    """{package: (size in bytes, description)} read from pacman's own database."""
    out = {}
    for desc in LOCAL_DB.glob("*/desc"):
        try:
            lines = desc.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        values = {key: value for key, value in zip(lines, lines[1:]) if key in ("%NAME%", "%SIZE%", "%DESC%")}
        if "%NAME%" in values:
            size = values.get("%SIZE%", "0")
            out[values["%NAME%"]] = (int(size) if size.isdigit() else 0, values.get("%DESC%", ""))
    return out


def lean_names():
    """The packages Lean removes on this system; a font a window manager's bar needs stays there."""
    out = []
    for line in _lines(DATA / "lean.txt"):
        if line.startswith("#"):
            continue
        name, *editions = line.split()
        if not any((SESSIONS / f"{edition}.desktop").exists() for edition in editions):
            out.append(name)
    return out


def _kernel_of(release):
    try:
        return (MODULES / release / "pkgbase").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def kernels(database):
    """{kernel package: why it must stay, or ""}; the running kernel always stays, so one is always left."""
    names = {_kernel_of(folder.name) for folder in MODULES.glob("*") if (folder / "pkgbase").exists()}
    names = sorted(n for n in names if n in database)
    running = _kernel_of(os.uname().release)
    if running not in names:
        return dict.fromkeys(names, _("Restart first: the running kernel was updated"))
    return {n: _("Running now, stays") if n == running else "" for n in names}


def kernel_parts(kernel, database):
    """The installed packages that go together with this kernel, such as its headers."""
    return [kernel + part for part in KERNEL_PARTS if kernel + part in database]


def ultra_names(database):
    """What Ultra lean removes here: everything that Customize offers, and the kernels that are not running."""
    spare = [name for name, stays in kernels(database).items() if not stays]
    return spare + [name for _title, packages in categories() for name in packages if name not in ULTRA_KEEP]


def _menu_folders():
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    system = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    flatpak = [home / "flatpak/exports/share", "/var/lib/flatpak/exports/share"]
    return list(dict.fromkeys(Path(folder, "applications") for folder in (home, *system, *flatpak) if folder))


def _is_browser(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    # Only the entry itself: its extra actions ("New private window") come after it
    entry = text.split("\n[Desktop Action", 1)[0]
    keys = dict(line.split("=", 1) for line in entry.splitlines() if "=" in line and not line.startswith("#"))
    return ("WebBrowser" in keys.get("Categories", "").split(";") and "x-scheme-handler/http" in keys.get("MimeType", "")
            and keys.get("NoDisplay", "").lower() != "true" and keys.get("Hidden", "").lower() != "true")


def _browsers():
    return [path for folder in _menu_folders() for path in folder.glob("**/*.desktop") if _is_browser(path)]


def has_browser():
    """True when a web browser is installed, from any source."""
    return bool(_browsers())


def takes_last_browser(packages):
    """True when there is a web browser now, from any source, and none after these packages are gone."""
    browsers = _browsers()
    if not browsers:
        return False
    going, names = set(packages), set()
    for folder in LOCAL_DB.glob("*-*-*"):
        # The folder is name-version-release
        if folder.name.rsplit("-", 2)[0] in going:
            names.update(Path(line).name for line in _lines(folder / "files")
                         if line.startswith("usr/share/applications/") and line.endswith(".desktop"))
    # By name: a user's own copy of firefox.desktop is no browser once Firefox is gone
    return all(path.name in names for path in browsers)


def _print_removal(names):
    # LC_ALL=C: pacman translates its messages, and the reason an app must stay is read from them
    try:
        result = subprocess.run(["pacman", "-Rs", "--print", "--print-format", "%n", "--", *names], text=True,
                                capture_output=True, timeout=120, check=False,
                                env={**os.environ, "LC_ALL": "C", "LANGUAGE": ""})
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PlanError(str(error)) from error
    return result.returncode, result.stdout, result.stdout + result.stderr


def make_plan(names, database=None):
    """Return the Plan for removing names: nothing that something else needs goes, and never a core package."""
    database = installed() if database is None else database
    chosen = []
    for kernel, stays in kernels(database).items():
        if kernel in names and not stays:
            chosen += [kernel, *kernel_parts(kernel, database)]
    core = protected() - set(chosen)
    allowed = offered()
    plan = Plan(remove=chosen + [n for n in dict.fromkeys(names) if n in database and n in allowed])
    while plan.remove:
        code, out, text = _print_removal(plan.remove)
        if code != 0:
            needed = {name: by for name, by in _BREAKS.findall(text) if name in plan.remove}
            if not needed:
                raise PlanError(text.strip())
            for name, by in needed.items():
                plan.kept[name] = _("{package} needs it").format(package=by)
            plan.remove = [n for n in plan.remove if n not in needed]
            continue
        closure = [line for line in out.split() if line in database]
        core.update(p for p in closure if PREMIUM.match(p))
        if not core.intersection(closure):
            plan.along = sorted(set(closure) - set(plan.remove))
            plan.size = sum(database[p][0] for p in set(closure))
            plan.last_browser = takes_last_browser(closure)
            break
        guilty = {}
        for name in plan.remove:
            _code, alone, _text = _print_removal([name])
            hit = core.intersection(alone.split())
            if hit:
                guilty[name] = sorted(hit)[0]
        if not guilty:
            raise PlanError(_("This choice would also remove a core part of the system: {packages}").format(
                packages=", ".join(sorted(core.intersection(closure)))))
        for name, hit in guilty.items():
            plan.kept[name] = _("{package} would go with it").format(package=hit)
        plan.remove = [n for n in plan.remove if n not in guilty]
    return plan


def removed(database=None):
    """Packages that this app, or offered ones that the KiroTux installer removed, and that are still gone."""
    database = installed() if database is None else database
    # Root wrote this file, so a kernel in it was really removed here
    names = {line.removeprefix("pkg:") for line in _lines(STATE) if line.startswith("pkg:")}
    names |= offered().intersection(_lines(INSTALLER_RECORD))
    return sorted(names - set(database))


def missing_repos(names):
    """{repository: [package, ...]} for names that no repository in pacman.conf can give back."""
    # pacman-conf reads the file as pacman does, Include lines and comments too
    try:
        result = subprocess.run(["pacman-conf", "--repo-list"], capture_output=True, text=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError):
        return {}
    active = set(result.stdout.split())
    out = {}
    for line in _lines(DATA / "repos.txt"):
        package, *repos = line.split()
        if package in names and not active.intersection(repos):
            out.setdefault(repos[0], []).append(package)
    return out


def choice_text(names):
    """The content of a choice file: the packages to remove, one per line."""
    return ("# Kiro Lean: my choice\n"
            "# The packages to REMOVE, one per line. Lines that start with # are ignored.\n"
            "# Use it after a new installation: open Kiro Lean, Customize, Import a choice.\n"
            f"# Saved: {datetime.datetime.now():%Y-%m-%d %H:%M}\n\n"
            + "".join(f"{n}\n" for n in sorted(set(names))))


def read_choice(path, database=None):
    """(names that can be removed here, how many were skipped); Streamline profiles of ATT work too."""
    database = installed() if database is None else database
    with open(path, encoding="utf-8") as file:
        lines = [line.strip() for line in file]
    names = list(dict.fromkeys(line for line in lines if line and not line.startswith("#")))
    allowed = offered()
    good = [n for n in names if _NAME.match(n) and n in allowed and n in database]
    return good, len(names) - len(good)


def read_personal(database):
    """What the personal list (Ctrl + click on Ultra lean) removes here, or None without such a list."""
    lines = _lines(PERSONAL) or _lines(PERSONAL_SHIPPED)
    if not lines:
        return None
    spare = {name for name, stays in kernels(database).items() if not stays}
    return [line for line in lines if line in database and (line in spare or line in offered())]


def human(size):
    """1610612736 -> '1.5 GB', in the units file managers show."""
    for unit, step in (("GB", 1000 ** 3), ("MB", 1000 ** 2), ("KB", 1000)):
        if size >= step:
            value = size / step
            return f"{value:.1f} {unit}" if value < 10 else f"{value:.0f} {unit}"
    return f"{size} B"
