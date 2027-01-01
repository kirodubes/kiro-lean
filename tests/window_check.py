"""Open every page and window in one language and play every job with a fake helper. Run by test_window.py under Xvfb."""

import os
import stat
import sys
import tempfile
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "usr/share/kiro-lean"
sys.path.insert(0, str(APP))
home = Path(tempfile.mkdtemp())
os.environ["HOME"] = str(home)
os.environ["XDG_DATA_HOME"] = str(home / ".local/share")

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

import kln_gui  # noqa: E402
import kln_home  # noqa: E402
import kln_packages  # noqa: E402
import kln_summary  # noqa: E402

# What the package database says before and after a removal, and what pacman would answer
FULL = {"gimp": (2_000_000_000, "Image editor"), "babl": (1_000_000, "Library"), "firefox": (300_000_000, "Browser"),
        "vlc": (40_000_000, "Player"), "bluez": (5_000_000, "Bluetooth"), "firewalld": (2_000_000, "Firewall"),
        "linux": (160_000_000, "Kernel"), "linux-lts": (160_000_000, "Spare kernel"), "sddm-git": (1, "Login")}
state = {"now": dict(FULL)}
opened, problems = [], []
kln_packages.installed = lambda: dict(state["now"])
kln_packages.kernels = lambda database: {k: "" if k == "linux-lts" else "Running" for k in ("linux", "linux-lts") if k in database}
kln_packages._print_removal = lambda names: (0, "\n".join([*names, *(["babl"] if "gimp" in names else [])]), "")
kln_packages.takes_last_browser = lambda packages: "firefox" in packages
kln_packages.removed = lambda database=None: sorted(set(FULL) - set(state["now"]) - {"babl"})
kln_packages.missing_repos = lambda names: state.get("repos", {})
kln_header = kln_gui.kln_header
kln_header.open_url = opened.append

# pkexec itself is replaced, so nothing can reach the system
tools = Path(tempfile.mkdtemp())
pkexec = tools / "pkexec"
pkexec.write_text('#!/bin/bash\necho "removing gimp..."\necho " gimp-3.0-1-x86_64 downloading..."\n'
                  'echo ":: Running post-transaction hooks..."\nexit "$(cat "$(dirname "$0")/code")"\n')
pkexec.chmod(pkexec.stat().st_mode | stat.S_IXUSR)
os.environ["PATH"] = f"{tools}:{os.environ['PATH']}"


def settle(seconds=0.4, until=None):
    """Let GTK work until something is true, or for a moment."""
    context, end = GLib.MainContext.default(), time.monotonic() + (8 if until else seconds)
    while time.monotonic() < end and not (until and until()):
        context.iteration(False)
        time.sleep(0.002)
    if until and not until():
        problems.append("timeout")


def windows():
    """The open windows next to the main one."""
    return [w for w in Gtk.Window.list_toplevels() if w is not window and w.get_visible()]


def close_all():
    """Close them."""
    for extra in windows():
        extra.destroy()


def check(what, good):
    """Collect a problem instead of stopping at the first."""
    if not good:
        problems.append(what)


window = Gtk.Window(default_width=900, default_height=760)
window.working = False
kln_home.SYSTEM_MENU = Path(tempfile.mkdtemp())
(kln_home.SYSTEM_MENU / "vkcube.desktop").write_text("[Desktop Entry]\nName=Vulkan Cube\nExec=vkcube\n")
body = kln_gui.Body(window)
window.set_child(body)
window.present()
settle(until=lambda: body._lean.plan is not None)
for page in ("lean", "customize", "back", "help"):
    body._stack.set_visible_child_name(page)
    settle(0.1)
width = window.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
check(f"the window needs {width} pixels, more than a small laptop has", width <= 1200)

# The confirmations, with every warning in them
body._make(body._lean, body._with_spare)
settle()
check("no Lean confirmation", len(windows()) == 1)
close_all()
body._make(body._ultra)
settle()
check("no Ultra lean confirmation", len(windows()) == 1)
close_all()
body._change(body._ultra.plan)
check("Change this choice ticks nothing", body._apps.names(True))
body._tick_lean()


def job(code, after=None):
    """Run the removal of the Lean plan with a helper that ends with this code; return the text in the status line."""
    (tools / "code").write_text(str(code))
    if after is not None:
        state["now"] = after
    body._remove(body._lean.plan, [], True)
    settle(until=lambda: not window.working)
    settle(0.3)
    return body._status.get_label()


for code in (126, 5, 6, 4):
    before = len(list(kln_summary.LOGS.glob("*")))
    time.sleep(1.1)  # the log folders carry the second
    check(f"no answer for exit code {code}", job(code))
    check(f"a summary after exit code {code}", not windows() and kln_summary.latest() is None)
    check(f"no log for exit code {code}", len(list(kln_summary.LOGS.glob("*"))) == before + 1)

time.sleep(1.1)
lean = {k: v for k, v in FULL.items() if k not in ("gimp", "babl", "firefox", "vlc", "bluez", "firewalld", "linux-lts")}
job(0, lean)
check("no window after a removal", len(windows()) == 1)
check("no summary after a removal", kln_summary.latest() is not None)
check("the log is not complete", "exit code: 0" in (kln_summary.latest().parent / kln_summary.OUTPUT).read_text())
close_all()

# Nothing left: a click gets an answer
settle(until=lambda: body._lean.plan is not None and not body._lean.plan.remove)
body._make(body._lean)
settle(until=lambda: bool(windows()))
close_all()

# The summary with and without a browser
kln_packages.has_browser = lambda: True
body._open_summary()
check("the summary was not opened", len(opened) == 1)
kln_packages.has_browser = lambda: False
body._open_summary()
settle(0.2)
check("no browser to choose", len(windows()) == 1)
close_all()

body._show_summaries()
settle(0.2)
check("no list of summaries", len(windows()) == 1 and len(kln_summary.everything()) == 1)
close_all()

check("Lean did not hide the menu entry", len(kln_home.hidden_entries()) == 1)

# Put back: a missing repository, then the real thing
body._select_back(lean=True)
check("Back to lean shows the menu entries again", not body._entries.get_active())
body._select_back()
check("Everything leaves the menu entries hidden", body._entries.get_active())
state["repos"] = {"chaotic-aur": ["gimp"]}
body._put_back()
settle(0.2)
check("no window for the missing repository", len(windows()) == 1)
close_all()
state["repos"] = {}
body._select_back()
time.sleep(1.1)
state["now"] = dict(FULL)
body._put_back()
settle(until=lambda: not window.working)
settle(0.3)
check("no window after Put back", len(windows()) == 1)
check("no link to the previous summary", "../" in kln_summary.latest().read_text())
check("hidden menu entries stayed", not kln_home.hidden_entries())
close_all()

print("\n".join(problems) or "ok")
sys.exit(bool(problems))
