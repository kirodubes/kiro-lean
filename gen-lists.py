#!/usr/bin/env python3
"""Generate the package lists in usr/share/kiro-lean/data from the ISO sources. Run by repo.sh.

optional.txt   what the app offers, per category: the optional part (TIER 3) of every ISO's package list, plus the
               apps the KiroTux installer lets people untick
lean.txt       what the Lean button removes: the Lean choice of the Kiro ISO Builder, so lean means the same there
repos.txt      the repositories that carry each of these apps, and the kernels, so that Put back can say which one is off
protected.txt  the core (TIER 1 and 2) of any ISO: a removal that would take one of these is refused

With a source missing nothing is written: a shorter list would silently drop apps or protection.
"""

import re
import sys
import tarfile
from pathlib import Path

HOME = Path.home()
DATA = Path(__file__).resolve().parent / "usr/share/kiro-lean/data"
ISO_ROOT = HOME / "KIRO-ISO-CALAMARES"
TUX_ROOT = HOME / "KIROTUX"
KIRO_LIST = ISO_ROOT / "kiro-iso/archiso/packages.x86_64"
EXTRAS = TUX_ROOT / "kirotux-calamares-config/etc/calamares/modules/kiro_extras.conf"
BUILDER = ISO_ROOT / "kiro-iso-builder/functions.py"

SYNC = Path("/var/lib/pacman/sync")
# In the order in which the app names them when an app is in more than one
REPOS = ("core", "extra", "nemesis_repo", "chaotic-aur", "cachyos")
KERNEL = re.compile(r"^linux(-lts|-zen|-hardened|-cachyos(-[a-z0-9-]+)?)?(-headers)?$")

RULE = re.compile(r"^#{5,}\s*$")
TIER = re.compile(r"TIER (\d)")
CATEGORY = re.compile(r"^###\s+(\S.*)$")

# The window manager editions bind their shortcuts to the first two. The desktop and the login screen show a picture from
# the third: without it both were blank
NEVER = {"archlinux-logout", "kiro-keybindings", "kiro-atelier-wallpapers"}

# Category names of the Kiro ISO list -> the title the app shows (kln_packages.TITLES translates them)
TITLES = {
    "SYSTEM TUNING / SERVICES": "System services",
    "ICONS / CURSORS / THEMES": "Themes and cursors",
    "WEB BROWSERS": "Web browsers",
    "MEDIA / GRAPHICS": "Media and graphics",
    "WALLPAPER": "Desktop extras",
    "PRODUCTIVITY / EDITORS": "Editors and office",
    "CLI UTILITIES": "Terminal tools",
    "SYSTEM INFO / DIAGNOSTICS": "System information",
    "ACCESSIBILITY": "Accessibility",
    "BLUETOOTH": "Bluetooth",
    "PRINTING & SCANNING": "Printing and scanning",
    "BACKUP / SNAPSHOTS": "Backup",
    "PACKAGE / SYSTEM TOOLS": "Package tools",
    "ARCHIVE TOOLS": "Archive tools",
    "FONTS — OPTIONAL": "Fonts",
    "DESKTOP / MISC EXTRAS": "Desktop extras",
    "AI TOOLS": "AI tools",
}
# Groups of the KiroTux installer page -> title, for the apps that are not in the Kiro ISO's own optional list
EXTRA_TITLES = {
    "kirotools": "Kiro tools",
    "plasmasettings": "KiroTux Plasma settings",
    "cursors": "Themes and cursors",
    "terminaltools": "Terminal tools",
    "office": "Editors and office",
    "bluetooth": "Bluetooth",
}
DESKTOP_APPS = "Apps of your desktop"


def tiers(path):
    """{package: tier} for one packages.x86_64; "P" is the edition's own part after PERSONAL_REPO."""
    lines = path.read_text(encoding="utf-8").splitlines()
    tier, out = "0", {}
    for i, line in enumerate(lines):
        match = TIER.search(line)
        if match and i and RULE.match(lines[i - 1]):
            tier = match.group(1)
        elif "PERSONAL_REPO" in line:
            tier = "P"
        name = line.strip()
        if name and not name.startswith("#"):
            out.setdefault(name, tier)
    return out


def categories(path):
    """[(title, [package, ...])] of TIER 3 in one packages.x86_64."""
    optional = {p for p, tier in tiers(path).items() if tier == "3"}
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = CATEGORY.match(line)
        if match:
            out.append((re.sub(r"\s*\(.*", "", match.group(1)).strip(), []))
        elif line.strip() in optional and out:
            out[-1][1].append(line.strip())
    return [(title, pkgs) for title, pkgs in out if pkgs]


def extras():
    """{group: [package, ...]} of the KiroTux installer's page."""
    return {m.group(1): [p.strip() for p in m.group(2).split(",")]
            for m in re.finditer(r"^    (\w+): \[(.*)\]", EXTRAS.read_text(encoding="utf-8"), re.M)}


def builder_lean():
    """(packages Lean keeps, {edition: packages kept only there}) from the Kiro ISO Builder."""
    source = BUILDER.read_text(encoding="utf-8")
    keep = set(re.search(r'^LEAN_KEEP = frozenset\("""(.*?)"""', source, re.S | re.M).group(1).split())
    block = re.search(r"^LEAN_KEEP_EDITION = \{(.*?)^\}", source, re.S | re.M).group(1)
    editions = {m.group(1): set(re.findall(r'"([^"]+)"', m.group(2)))
                for m in re.finditer(r'"([^"]+)": \{([^}]*)\}', block)}
    return keep, editions


def iso_lists():
    """Every ISO's package list, Kiro first."""
    return [KIRO_LIST, *sorted(ISO_ROOT.glob("kiro-iso-next/archiso/packages.x86_64")),
            *sorted(TUX_ROOT.glob("kirotux-iso-*/archiso/packages.x86_64"))]


def build():
    """(offered [(title, [package, ...])], lean {package: editions that keep it}, protected {package})."""
    per_iso = [tiers(path) for path in iso_lists()]
    core = {p for iso in per_iso for p, tier in iso.items() if tier in "012"}
    groups = extras()
    in_extras = {p for pkgs in groups.values() for p in pkgs}
    refused = (core - in_extras) | NEVER

    offered, seen = {}, set(refused)

    def offer(title, pkgs):
        for pkg in pkgs:
            if pkg not in seen and not pkg.endswith("-premium"):
                seen.add(pkg)
                offered.setdefault(title, []).append(pkg)

    for path in iso_lists():
        for header, pkgs in categories(path):
            if header not in TITLES:
                if seen.issuperset(pkgs):
                    continue
                sys.exit(f"[lists] ERROR: new category {header!r} in {path}: give it a title in gen-lists.py")
            offer(TITLES[header], pkgs)
    for group, pkgs in groups.items():
        offer(EXTRA_TITLES.get(group, DESKTOP_APPS), pkgs)

    keep, editions = builder_lean()
    names = {p for pkgs in offered.values() for p in pkgs}
    kiro_optional = {p for p, tier in per_iso[0].items() if tier == "3"}
    lean = {p: sorted(e for e, kept in editions.items() if p in kept) for p in sorted((kiro_optional - keep) & names)}
    return list(offered.items()), lean, (core | NEVER) - names


def carried(names):
    """{package: [repository, ...]} for names and the kernels, from this computer's pacman databases."""
    out = {}
    for repo in REPOS:
        with tarfile.open(SYNC / f"{repo}.db") as database:
            for member in database.getnames():
                package = member.split("/")[0].rsplit("-", 2)[0]
                if member.endswith("/desc") and (package in names or KERNEL.match(package)):
                    out.setdefault(package, []).append(repo)
    return out


def main():
    """Write the lists, or stop without touching them when a source is missing."""
    missing = [str(p) for p in (KIRO_LIST, EXTRAS, BUILDER, *(SYNC / f"{r}.db" for r in REPOS)) if not p.is_file()]
    if missing or len(iso_lists()) < 20:
        sys.exit(f"[lists] ERROR: sources missing, lists left as they are: {missing or 'KiroTux package lists'}")
    offered, lean, protected = build()
    head = "# Generated by gen-lists.py, do not edit\n"
    DATA.mkdir(parents=True, exist_ok=True)
    text = head + "".join(f"\n### {title}\n" + "".join(f"{p}\n" for p in pkgs) for title, pkgs in offered)
    (DATA / "optional.txt").write_text(text, encoding="utf-8")
    (DATA / "lean.txt").write_text(
        head + "# package, then the editions on which Lean keeps it\n"
        + "".join(" ".join([p, *kept]) + "\n" for p, kept in lean.items()), encoding="utf-8")
    (DATA / "protected.txt").write_text(head + "".join(f"{p}\n" for p in sorted(protected)), encoding="utf-8")
    repos = carried({p for _title, pkgs in offered for p in pkgs})
    (DATA / "repos.txt").write_text(
        head + "".join(f"{p} {' '.join(found)}\n" for p, found in sorted(repos.items())), encoding="utf-8")
    print(f"[lists] {len(iso_lists())} ISO lists: {sum(len(p) for _t, p in offered)} apps offered in "
          f"{len(offered)} categories, {len(lean)} in Lean, {len(protected)} protected")


if __name__ == "__main__":
    main()
