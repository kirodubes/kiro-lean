"""The window body: the Lean, Customize and Put back pages, the confirmation and the progress panel."""

import re
import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

import kln_header
import kln_help
import kln_home
import kln_packages
import kln_summary
import log
from kln_i18n import _, ngettext
from kln_spinner import Spinner, to_window

HELPER = "/usr/lib/kiro-lean/kln-helper"
# What pacman prints per package (the helper runs it in English), and the start of its last, slow part
DOWNLOADING = re.compile(r"^ ?(\S+) downloading\.\.\.")
WORKING = re.compile(r"^(?:removing|installing|upgrading|reinstalling|downgrading) (\S+?)\.\.\.")
FINISHING = ":: Running post-transaction hooks"
# Offered when there is none left; all four are in optional.txt, so the helper may install them
BROWSERS = {"firefox": "Firefox", "brave-bin": "Brave", "chromium": "Chromium", "vivaldi": "Vivaldi"}
TWEAK_TOOL = "archlinux-tweak-tool"
CURSOR = "bibata-cursor-theme"
# pkexec's own exit codes: the password window was closed, or the password was wrong
CANCELLED = (126, 127)
# kln-helper's own exit codes
NO_CONNECTION = 5
PACMAN_BUSY = 6


def _label(text="", css=None, **props):
    label = Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, **props)
    if css:
        label.add_css_class(css)
    return label


def _margins(widget, size):
    for side in ("start", "end", "top", "bottom"):
        getattr(widget, f"set_margin_{side}")(size)
    return widget


def _vbox(spacing=10):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


def _hbox(spacing=8):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)


def _button(text, clicked, css=None):
    button = Gtk.Button(label=text, valign=Gtk.Align.CENTER)
    button.connect("clicked", lambda _widget: clicked())
    if css:
        button.add_css_class(css)
    return button


def _scrolled(child):
    return Gtk.ScrolledWindow(child=child, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)


def _clear(box):
    while box.get_first_child():
        box.remove(box.get_first_child())


def _ctrl(widget):
    """Ctrl is held down."""
    state = widget.get_display().get_default_seat().get_keyboard().get_modifier_state()
    return bool(state & Gdk.ModifierType.CONTROL_MASK)


def _apps(count):
    return ngettext("{count} app", "{count} apps", count).format(count=count)


def _in_thread(work, done):
    """Run work() off the GTK thread, then done(result) in it."""
    threading.Thread(target=lambda: to_window(done, work()), daemon=True).start()


class AppList(Gtk.Box):
    """Ticks per category, each app with its description and size."""

    def __init__(self, changed, ticked):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._changed, self._ticked = changed, ticked
        self._filling = False
        self.checks = {}

    def fill(self, groups, database, ticks=None, locked=None):
        """Show [(title, [package, ...])]; ticks keeps earlier states, locked {package: why} cannot be changed."""
        self._filling = True
        _clear(self)
        self.checks = {}
        for title, packages in groups:
            box = _vbox(4)
            box.append(_label(_(title), "kln-section"))
            for package in packages:
                why = (locked or {}).get(package)
                ticked = self._ticked if why else (ticks or {}).get(package, self._ticked)
                box.append(self._row(package, *database.get(package, (0, "")), ticked, why))
            self.append(box)
        self._filling = False

    def _row(self, package, size, description, ticked, why):
        text = _hbox(12)
        names = _vbox(0)
        names.set_hexpand(True)
        names.append(_label(package))
        if description:
            names.append(_label(description, "info-label"))
        if why:
            names.append(_label(why, "info-label"))
        text.append(names)
        if size:
            text.append(Gtk.Label(label=kln_packages.human(size), valign=Gtk.Align.CENTER))
        check = Gtk.CheckButton(child=text, active=ticked, sensitive=not why)
        check.connect("toggled", lambda _widget: None if self._filling else self._changed())
        self.checks[package] = check
        return check

    def names(self, ticked):
        """The packages whose tick is on, or off."""
        return [p for p, check in self.checks.items() if check.get_active() == ticked]

    def set_all(self, ticked, names=None):
        """Set every tick, or only those of names."""
        self._filling = True
        for package, check in self.checks.items():
            if check.get_sensitive() and (names is None or package in names):
                check.set_active(ticked)
        self._filling = False
        self._changed()


class Confirm(Gtk.Window):
    """Everything that will go, before anything goes."""

    def __init__(self, parent, plan, database, kernels, on_yes, on_change, with_spare=None, entries=()):
        super().__init__(title=_("Remove these apps?"), transient_for=parent, modal=True,
                         default_width=620, default_height=620)
        box = _margins(_vbox(12), 18)
        self.set_child(box)
        title = _label(self._summary(plan), "kln-title")
        box.append(title)
        way_back = _("It is your way back in when an update breaks the kernel you use now.")
        extra = None
        if with_spare:
            spare = [p for p in with_spare.remove if p in kernels]
            extra = Gtk.CheckButton(child=_label(_("Also remove the spare kernel {kernels} ({size})").format(
                kernels=", ".join(spare), size=kln_packages.human(with_spare.size - plan.size))))
            extra.connect("toggled", lambda _widget: title.set_label(
                self._summary(with_spare if extra.get_active() else plan)))
            box.append(extra)
            box.append(_label(way_back, "info-label"))
        notes = self._notes(plan, kernels, way_back)
        if notes:
            warning = _vbox(4)
            warning.add_css_class("kln-warning")
            for head, text in notes:
                warning.append(_label(head, "kln-section"))
                warning.append(_label(text))
            box.append(warning)
        content = _vbox(14)
        self._part(content, _("Your choice"), [(p, database[p][1]) for p in plan.remove])
        self._part(content, _("Goes along, nothing else uses it"), [(p, database[p][1]) for p in plan.along])
        self._part(content, _("Stays"), sorted(plan.kept.items()))
        self._part(content, _("Hidden from your menu, other apps need them"), [(name, "") for name in entries])
        box.append(_scrolled(content))
        box.append(_label(_("Your files and your own settings in your home folder stay. System-wide settings of these "
                            "apps in /etc go. You can put the apps back later."), "info-label"))
        self._backup = None
        known = kln_home.with_settings(plan.remove)
        if known:
            self._backup = Gtk.CheckButton(child=_label(
                _("Also move your own settings of these apps to a backup folder: {apps}").format(apps=", ".join(known))))
            box.append(self._backup)
            where = _label(_("They go to ~/.config/kiro-lean/backup and come back when you put the app back. "
                             "Close these apps first."), "info-label")
            box.append(where)
            _in_thread(lambda: kln_home.size(known), lambda size: where.set_label(
                where.get_label() + " " + _("Size: {size}.").format(size=kln_packages.human(size))))
        buttons = _hbox()
        buttons.set_halign(Gtk.Align.END)

        def yes():
            backup = known if self._backup and self._backup.get_active() else []
            self.close()
            on_yes(with_spare if extra and extra.get_active() else plan, backup, bool(entries))

        buttons.append(_button(_("Cancel"), self.close))
        buttons.append(_button(_("Change this choice"), lambda: (self.close(), on_change(plan))))
        buttons.append(_button(_("Remove"), yes, "destructive-action"))
        box.append(buttons)

    @staticmethod
    def _notes(plan, kernels, way_back):
        """[(head, text)] of what people would miss."""
        notes = []
        if plan.last_browser:
            notes.append((_("No web browser will be left on this system."),
                          _("Keep one if you want to go online. You can also put one back later with Kiro Lean.")))
        if "bluez" in plan.remove:
            notes.append((_("Bluetooth goes."), _("A Bluetooth mouse, keyboard or headset stops working.")))
        if "firewalld" in plan.remove:
            notes.append((_("The firewall goes."), _("Nothing filters connections to this computer any more.")))
        if any(p in kernels for p in plan.remove):
            notes.append((_("The spare kernel goes."), way_back))
        return notes

    @staticmethod
    def _summary(plan):
        total = len(plan.remove) + len(plan.along)
        return ngettext("{count} package goes and frees {size}", "{count} packages go and free {size}",
                        total).format(count=total, size=kln_packages.human(plan.size))

    @staticmethod
    def _part(content, title, rows):
        if not rows:
            return
        box = _vbox(4)
        box.append(_label(f"{title} ({len(rows)})", "kln-section"))
        for name, note in rows:
            box.append(_label(name))
            if note:
                box.append(_label(note, "info-label"))
        content.append(box)


class MissingRepos(Gtk.Window):
    """Which repositories are off in pacman.conf, and which apps wait for them."""

    def __init__(self, parent, missing, others, on_others):
        super().__init__(title=_("A repository is missing"), transient_for=parent, modal=True, default_width=560)
        box = _margins(_vbox(12), 18)
        self.set_child(box)
        box.append(_label(_("Not every app can come back yet"), "kln-title"))
        box.append(_label(_("These repositories are not active in /etc/pacman.conf:")))
        for repo, packages in missing.items():
            part = _vbox(2)
            part.append(_label(repo, "kln-section"))
            part.append(_label(", ".join(sorted(packages))))
            box.append(part)
        box.append(_label(_("Turn them on in ArchLinux Tweak Tool, on the Pacman page, and press Put back again.")))
        buttons = _hbox()
        buttons.set_halign(Gtk.Align.END)
        buttons.append(_button(_("Cancel"), self.close))
        if others:
            buttons.append(_button(_("Put back the others"), lambda: (self.close(), on_others(others))))
        if shutil.which(TWEAK_TOOL):
            buttons.append(_button(_("Open ArchLinux Tweak Tool"), self._open, "suggested-action"))
        box.append(buttons)

    def _open(self):
        subprocess.Popen([TWEAK_TOOL], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        self.close()


class ChooseBrowser(Gtk.Window):
    """The summary is a web page: without a browser, offer to install one."""

    def __init__(self, parent, on_choice):
        super().__init__(title=_("No web browser"), transient_for=parent, modal=True, default_width=460)
        box = _margins(_vbox(12), 20)
        self.set_child(box)
        box.append(_label(_("Which web browser do you want?"), "kln-title"))
        box.append(_label(_("The summary is a web page, like the pages you visit on the internet. Only a web browser can "
                            "show it, and there is none left on this system.")))
        box.append(_label(_("Choose one and Kiro Lean installs it. The summary then opens by itself. You can remove the "
                            "browser again later.")))
        first, self._checks = None, {}
        for package, name in BROWSERS.items():
            check = Gtk.CheckButton(label=name, group=first, active=first is None)
            first = first or check
            self._checks[package] = check
            box.append(check)
        buttons = _hbox()
        buttons.set_halign(Gtk.Align.END)

        def install():
            self.close()
            on_choice(next(p for p, check in self._checks.items() if check.get_active()))

        buttons.append(_button(_("Not now"), self.close))
        buttons.append(_button(_("Install"), install, "suggested-action"))
        box.append(buttons)


class Summaries(Gtk.Window):
    """Every summary that was saved, newest first."""

    def __init__(self, parent, pages, on_open):
        super().__init__(title=_("Summaries"), transient_for=parent, modal=True, default_width=620, default_height=460)
        box = _margins(_vbox(12), 18)
        self.set_child(box)
        box.append(_label(_("What Kiro Lean did on this system"), "kln-title"))
        rows = _vbox(10)
        for path, when, what in pages:
            row = _hbox(12)
            text = _vbox(0)
            text.set_hexpand(True)
            text.append(_label(when))
            text.append(_label(what, "info-label"))
            row.append(text)
            row.append(_button(_("Open"), lambda page=path: (self.close(), on_open(page))))
            rows.append(row)
        box.append(_scrolled(rows))
        close = _button(_("Close"), self.close)
        close.set_halign(Gtk.Align.END)
        box.append(close)


class Answer(Gtk.Window):
    """An answer that cannot be missed: after a job, and after a click with nothing left to remove."""

    def __init__(self, parent, icon, title, lines, action=None, heading="Kiro Lean"):
        super().__init__(title=heading, transient_for=parent, modal=True, default_width=480)
        box = _margins(_vbox(14), 24)
        self.set_child(box)
        picture = Gtk.Image.new_from_icon_name(icon)
        picture.set_pixel_size(72)
        box.append(picture)
        for text, css in [(title, "kln-big"), *((line, None) for line in lines)]:
            label = _label(text, css, justify=Gtk.Justification.CENTER, max_width_chars=44)
            label.set_xalign(0.5)
            box.append(label)
        buttons = _hbox()
        buttons.set_halign(Gtk.Align.CENTER)
        if action:
            name, run = action
            buttons.append(_button(name, lambda: (self.close(), run())))
        close = _button(_("OK"), self.close, "suggested-action")
        buttons.append(close)
        box.append(buttons)
        self.set_default_widget(close)
        close.grab_focus()


class Level(Gtk.Box):
    """One feather on the first page: what it frees, its button, and a clear answer once it is done."""

    def __init__(self, icon, button, clicked):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, hexpand=True)
        self.icon, self.plan, self.asked = icon, None, False
        # The lines for the answer window, set by a click that found nothing to remove
        self.answer = None
        picture = Gtk.Image.new_from_icon_name(icon)
        picture.set_pixel_size(96)
        self._title = self._centred("kln-big")
        self._text = self._centred(None)
        # The text takes the room that is left, so the buttons of both levels stand on one line
        self._text.set_vexpand(True)
        self._text.set_valign(Gtk.Align.START)
        self._button = _button(button, clicked, "suggested-action")
        self._button.add_css_class("kln-go")
        self._button.set_halign(Gtk.Align.CENTER)
        for widget in (picture, self._title, self._text, self._button):
            self.append(widget)
        self.wait(_("Looking at your system…"))

    @staticmethod
    def _centred(css):
        label = _label("", css, justify=Gtk.Justification.CENTER, max_width_chars=36)
        label.set_xalign(0.5)
        return label

    def wait(self, text):
        """Show that the system is being looked at."""
        self._title.set_label(text)
        self._text.set_label("")
        self._button.set_sensitive(False)

    def show_plan(self, plan, what, done, yes):
        """Show a Plan, or the text of an error; what describes it, done and yes are the answer when nothing is left."""
        self.plan = None if isinstance(plan, str) else plan
        if self.plan is None:
            title, text = _("Kiro Lean cannot work out what to remove"), plan
        elif plan.remove:
            title = _("Free {size}").format(size=kln_packages.human(plan.size))
            text = ngettext("{count} app goes.", "{count} apps go.", len(plan.remove)).format(
                count=len(plan.remove)) + " " + what
        else:
            title = yes if self.asked else done
            text = _("Everything extra was removed.")
            if plan.kept:
                text = _("Everything extra was removed, except what other apps need: {apps}.").format(
                    apps=", ".join(sorted(plan.kept)))
        self._title.set_label(title)
        self._text.set_label(text)
        self.asked = False
        self._button.set_sensitive(True)


class Body(Gtk.Box):
    """The pages with their switcher, and the panel that shows a running job."""

    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._window = window
        self._database, self._kernels, self._with_spare = {}, {}, None
        self._total = self._done = 0
        self.append(kln_header.build_header(window))
        self._stack = Gtk.Stack(vexpand=True)
        switcher = _margins(Gtk.StackSwitcher(stack=self._stack, halign=Gtk.Align.CENTER), 10)
        self.append(switcher)
        self.append(self._stack)
        self._stack.add_titled(self._lean_page(), "lean", _("Lean"))
        self._stack.add_titled(self._customize_page(), "customize", _("Customize"))
        self._stack.add_titled(self._back_page(), "back", _("Put back"))
        self._stack.add_titled(kln_help.build(), "help", _("Help"))
        self.append(self._panel())
        self.refresh()

    # ── Pages ─────────────────────────────────────────────────────────────

    def _lean_page(self):
        page = _margins(_vbox(26), 24)
        page.set_valign(Gtk.Align.CENTER)
        self._lean = Level("kiro-lean", _("Make it lean"), lambda: self._make(self._lean, self._with_spare))
        self._ultra = Level("kiro-lean-ultra", _("Make it ultra lean"), self._make_ultra)
        page.append(_label(_("Found your favorite apps? Remove the rest, and put them back whenever you like."), halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER, max_width_chars=70))
        levels = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24, homogeneous=True)
        levels.append(self._lean)
        levels.append(self._ultra)
        page.append(levels)
        page.append(_label(_("You see the full list first, and you can put everything back."), halign=Gtk.Align.CENTER))
        row = _hbox(12)
        row.set_halign(Gtk.Align.CENTER)
        self._lean_back = _button(_("Put apps back"), lambda: self._stack.set_visible_child_name("back"))
        self._lean_back.set_visible(False)
        row.append(self._lean_back)
        row.append(_button(_("Choose yourself"), lambda: self._stack.set_visible_child_name("customize")))
        self._summary_button = _button(_("Summaries"), self._show_summaries)
        row.append(self._summary_button)
        row.append(_button(_("How does it work?"), lambda: self._stack.set_visible_child_name("help")))
        page.append(row)
        return _scrolled(page)

    def _customize_page(self):
        page = _margins(_vbox(10), 14)
        page.append(_label(_("These apps are still on your system. Tick what you want to remove.")))
        self._apps = AppList(self._count_choice, False)
        page.append(_scrolled(self._apps))
        row = _hbox()
        row.append(_button(_("Clear"), lambda: self._apps.set_all(False)))
        row.append(_button(_("Lean choice"), self._tick_lean))
        row.append(_button(_("Import a choice"), self._import))
        self._save_button = _button(_("Save my choice"), self._save)
        row.append(self._save_button)
        self._choice_label = _label(hexpand=True)
        self._choice_label.set_xalign(1)
        row.append(self._choice_label)
        self._remove_button = _button(_("Remove"), self._remove_choice, "destructive-action")
        row.append(self._remove_button)
        page.append(row)
        return page

    def _back_page(self):
        page = _margins(_vbox(10), 14)
        self._back_text = _label()
        page.append(self._back_text)
        self._entries = Gtk.CheckButton(label=_("Show the hidden menu entries again"), visible=False)
        self._entries.connect("toggled", lambda _widget: self._count_back())
        page.append(self._entries)
        self._back = AppList(self._count_back, False)
        page.append(_scrolled(self._back))
        row = _hbox()
        full = _button(_("Everything"), self._select_back)
        full.set_tooltip_text(_("Tick the whole list"))
        row.append(full)
        self._to_lean = _button(_("Back to lean"), lambda: self._select_back(lean=True))
        self._to_lean.set_tooltip_text(_("Tick only what Ultra lean removed on top of Lean"))
        row.append(self._to_lean)
        row.append(_label(_("Putting apps back also updates your system."), "info-label", hexpand=True))
        self._back_button = _button(_("Put back"), self._put_back, "suggested-action")
        row.append(self._back_button)
        page.append(row)
        return page

    def _panel(self):
        self._panel_box = _margins(_vbox(6), 12)
        row = _hbox()
        self._spinner = Spinner()
        self._status = _label(hexpand=True)
        self._details = Gtk.ToggleButton(label=_("Details"))
        self._report = _button(_("Open summary"), self._open_summary)
        self._report.set_visible(False)
        row.append(self._spinner)
        row.append(self._status)
        row.append(self._report)
        row.append(self._details)
        self._progress = Gtk.ProgressBar()
        self._output = Gtk.TextView(editable=False, monospace=True, cursor_visible=False,
                                    wrap_mode=Gtk.WrapMode.WORD_CHAR)
        scroll = Gtk.ScrolledWindow(child=self._output, min_content_height=180, visible=False)
        self._details.connect("toggled", lambda button: scroll.set_visible(button.get_active()))
        for widget in (row, self._progress, scroll):
            self._panel_box.append(widget)
        self._panel_box.set_visible(False)
        return self._panel_box

    # ── State ─────────────────────────────────────────────────────────────

    def refresh(self):
        """Look at the system again; ticks the user set stay as they are."""
        def look():
            database = kln_packages.installed()
            lean = self._plan(kln_packages.lean_names(), database)
            spare = [name for name, stays in kln_packages.kernels(database).items() if not stays]
            with_spare = None
            if spare and not isinstance(lean, str) and lean.remove:
                with_spare = self._plan(lean.remove + spare, database)
                if isinstance(with_spare, str) or not set(spare).intersection(with_spare.remove):
                    with_spare = None
            ultra = self._plan(kln_packages.ultra_names(database), database)
            return database, lean, with_spare, ultra, kln_packages.removed(database)
        _in_thread(look, lambda result: self._show(*result))

    @staticmethod
    def _plan(names, database):
        """The Plan, or the text of what went wrong."""
        try:
            return kln_packages.make_plan(names, database)
        except kln_packages.PlanError as error:
            log.log_error(str(error))
            return str(error)

    def _answer(self, level, title, gone):
        """After a click that had nothing to remove: say so in a window of its own."""
        lines, level.answer = level.answer, None
        # The second look found something after all: the page shows it, with a working button
        if not lines or not level.plan or level.plan.remove:
            return
        if gone:
            lines.insert(1, ngettext("{count} app is gone and can come back.", "{count} apps are gone and can come back.",
                                     gone).format(count=gone))
        back = (_("Put apps back"), lambda: self._stack.set_visible_child_name("back"))
        Answer(self._window, level.icon, title, lines, back if gone or kln_home.hidden_entries() else None,
               _("Nothing left to remove")).present()

    def _show(self, database, lean, with_spare, ultra, gone):
        ticks, back_ticks = ({p: check.get_active() for p, check in page.checks.items()}
                             for page in (self._apps, self._back))
        self._database = database
        self._kernels = kln_packages.kernels(database)
        groups = [(title, [p for p in pkgs if p in database]) for title, pkgs in kln_packages.categories()]
        groups.insert(0, (_("Kernels, each with its headers"), list(self._kernels)))
        self._apps.fill([(title, pkgs) for title, pkgs in groups if pkgs], database, ticks, self._kernels)
        self._count_choice()
        back = [(title, [p for p in pkgs if p in gone]) for title, pkgs in kln_packages.categories()]
        back.insert(0, (_("Kernels"), [p for p in gone if p not in kln_packages.offered()]))
        self._back.fill([(title, pkgs) for title, pkgs in back if pkgs], database, back_ticks)
        both = bool(self._beyond_lean()) and len(self._beyond_lean()) < len(gone)
        self._to_lean.set_visible(both)
        explain = _("This is everything that was removed, by Lean, Ultra lean or yourself. Tick what you want again.")
        if gone:
            explain += "\n" + _("Everything ticks the whole list.")
        if both:
            explain += " " + _("Back to lean ticks only what Ultra lean removed on top of Lean.")
        self._back_text.set_label(explain if gone or kln_home.hidden_entries() else
                                  _("Nothing to put back: no app was removed with Kiro Lean."))
        hidden = bool(kln_home.hidden_entries())
        self._entries.set_visible(hidden)
        if not hidden:
            self._entries.set_active(False)
        self._count_back()
        self._with_spare = with_spare
        self._lean.show_plan(lean, _("Firefox, VLC, printing, Bluetooth and the basic tools stay."), _("This system is lean"),
                             _("Yes, this system is lean now"))
        self._ultra.show_plan(ultra, _("Only your desktop and the core of the system stay. No browser, no Bluetooth."),
                              _("This system is ultra lean"), _("Yes, this system is ultra lean now"))
        self._lean_back.set_visible(bool(gone) or hidden)
        self._summary_button.set_visible(kln_summary.latest() is not None)
        self._answer(self._lean, _("This system is lean"), len(gone))
        self._answer(self._ultra, _("This system is ultra lean"), len(gone))
        log.log_timing("Lists shown")

    def _make_ultra(self):
        names = kln_packages.read_personal(self._database) if _ctrl(self) else None
        if names is None:
            self._make(self._ultra, hide=True)
            return

        def done(plan):
            entries = list(kln_home.menu_entries().values())
            if isinstance(plan, str):
                self._say(plan)
            elif plan.remove:
                self._confirm(plan, entries=entries)
            else:
                kln_home.hide_entries()
                Answer(self._window, self._ultra.icon, _("Nothing left to remove"),
                       [_("Everything was cleaned already.")]).present()
                self.refresh()

        _in_thread(lambda: self._plan(names, self._database), done)

    def _make(self, level, with_spare=None, hide=False):
        if level.plan and level.plan.remove:
            self._confirm(level.plan, with_spare, list(kln_home.menu_entries().values()) if hide else ())
            return
        level.answer = [_("Everything was cleaned already.")]
        hidden = kln_home.hide_entries() if hide else []
        if hidden:
            level.answer.append(ngettext("{count} menu entry is hidden now: {names}.",
                                         "{count} menu entries are hidden now: {names}.", len(hidden)).format(
                                             count=len(hidden), names=", ".join(dict.fromkeys(hidden))))
        # Nothing to remove as far as we know: look again and say so, a click always gets an answer
        level.asked = True
        level.wait(_("Checking your system…"))
        # Long enough to see that something happens
        GLib.timeout_add(900, lambda: self.refresh() or False)

    def _count_choice(self):
        names = self._apps.names(True)
        parts = [part for p in names if p in self._kernels for part in kln_packages.kernel_parts(p, self._database)]
        size = sum(self._database[p][0] for p in names + parts)
        self._choice_label.set_label(f"{_apps(len(names))}, {kln_packages.human(size)}" if names else "")
        self._remove_button.set_sensitive(bool(names))
        self._save_button.set_sensitive(bool(self._choice()))

    def _choice(self):
        # Not the kernels: the next computer may run on the one that was removed here
        return [p for p in self._apps.names(True) + list(self._back.checks) if p in kln_packages.offered()]

    def _beyond_lean(self):
        """What is gone and Lean alone would not have removed."""
        return set(self._back.checks) - set(kln_packages.lean_names())

    def _count_back(self):
        self._back_button.set_sensitive(bool(self._back.names(True)) or self._entries.get_active())

    def _select_back(self, lean=False):
        self._back.set_all(False)
        self._back.set_all(True, self._beyond_lean() if lean else None)
        self._entries.set_active(self._entries.get_visible())

    def _tick_lean(self):
        self._apps.set_all(False)
        self._apps.set_all(True, set(kln_packages.lean_names()))

    # ── Choice files ──────────────────────────────────────────────────────

    def _choose_file(self, title, action, accept, chosen, name=None):
        # Not Gtk.FileDialog: it asks the desktop portal, which a bare window manager session may not have
        dialog = Gtk.FileChooserDialog(title=title, transient_for=self._window, modal=True, action=action)
        dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(accept, Gtk.ResponseType.ACCEPT)
        # It would open on the empty Recent list
        dialog.set_current_folder(Gio.File.new_for_path(GLib.get_home_dir()))
        if name:
            dialog.set_current_name(name)

        def answered(_dialog, response):
            path = dialog.get_file().get_path() if response == Gtk.ResponseType.ACCEPT and dialog.get_file() else None
            dialog.destroy()
            if path:
                chosen(path)

        dialog.connect("response", answered)
        dialog.present()

    def _save(self):
        names = self._choice()
        if _ctrl(self):
            kernels = [p for p in self._apps.names(True) + list(self._back.checks) if p not in kln_packages.offered()]
            kln_packages.PERSONAL.parent.mkdir(parents=True, exist_ok=True)
            kln_packages.PERSONAL.write_text(kln_packages.choice_text(names + kernels), encoding="utf-8")
            self._say(_("Saved in {path}. Keep a copy on another disk for your next installation.").format(
                path=kln_packages.PERSONAL))
            return

        def write(path):
            try:
                with open(path, "w", encoding="utf-8") as file:
                    file.write(kln_packages.choice_text(names))
            except OSError as error:
                self._say(_("Not saved: {error}").format(error=error))
                return
            self._say(_("Saved in {path}. Keep a copy on another disk for your next installation.").format(path=path))

        self._choose_file(_("Save my choice"), Gtk.FileChooserAction.SAVE, _("Save"), write, "kiro-lean-choice.txt")

    def _import(self):
        def read(path):
            try:
                names, skipped = kln_packages.read_choice(path, self._database)
            except (OSError, UnicodeDecodeError) as error:
                self._say(_("Cannot read this file: {error}").format(error=error))
                return
            self._apps.set_all(False)
            self._apps.set_all(True, set(names))
            text = _("Nothing in this file can be removed here.")
            if names:
                text = _("Your choice is in the list: {apps} to remove. Press Remove when it looks right.").format(
                    apps=_apps(len(names)))
            if skipped:
                text += " " + ngettext("{count} name skipped: not installed, or not offered here.",
                                       "{count} names skipped: not installed, or not offered here.",
                                       skipped).format(count=skipped)
            self._say(text)

        self._choose_file(_("Import a choice"), Gtk.FileChooserAction.OPEN, _("Open"), read)

    # ── Jobs ──────────────────────────────────────────────────────────────

    def _show_summaries(self):
        Summaries(self._window, kln_summary.everything(), self._open_summary).present()

    def _open_summary(self, path=None):
        path = path or kln_summary.latest()
        if not path:
            return
        if kln_packages.has_browser():
            kln_header.open_url(path.as_uri())
        else:
            ChooseBrowser(self._window, lambda package: self._install_checked([package], then=path)).present()

    def _say(self, text, working=False, report=False):
        self._panel_box.set_visible(True)
        self._spinner.set_spinning(working)
        self._progress.set_visible(working)
        self._status.set_label(text)
        self._report.set_visible(report)
        self._details.set_visible(self._output.get_buffer().get_char_count() > 0)

    def _remove_choice(self):
        names = self._apps.names(True)
        self._remove_button.set_sensitive(False)

        def work():
            try:
                return kln_packages.make_plan(names, self._database)
            except kln_packages.PlanError as error:
                return str(error)

        def done(plan):
            self._remove_button.set_sensitive(True)
            if isinstance(plan, str):
                self._say(plan)
            elif not plan.remove:
                self._say(_("These apps stay:") + " " + "; ".join(f"{p}: {why}" for p, why in sorted(plan.kept.items())))
            else:
                self._confirm(plan)

        _in_thread(work, done)

    def _confirm(self, plan, with_spare=None, entries=()):
        Confirm(self._window, plan, self._database, self._kernels, self._remove, self._change,
                with_spare, entries).present()

    def _change(self, plan):
        self._apps.set_all(False)
        self._apps.set_all(True, set(plan.remove))
        self._stack.set_visible_child_name("customize")

    def _remove(self, plan, backup, hide):
        def after():
            """Runs off the GTK thread once the apps are gone."""
            notes = [_("Done: {size} freed.").format(size=kln_packages.human(plan.size))]
            # The page gives the answer in big letters as well, when nothing extra is left
            self._lean.asked = self._ultra.asked = True
            if CURSOR in plan.remove:
                kln_home.cursor_fallback()
            hidden = kln_home.hide_entries() if hide else []
            if hidden:
                notes.append(ngettext("{count} menu entry hidden.", "{count} menu entries hidden.",
                                      len(hidden)).format(count=len(hidden)))
            folder = None
            if backup:
                folder, left = kln_home.back_up(backup)
                if folder:
                    notes.append(_("Your settings are in {folder}.").format(folder=folder))
                if left:
                    notes.append(_("Settings left in place, the app was still open or a file could not be moved: "
                                   "{apps}.").format(apps=", ".join(left)))
            kln_summary.write_removal(self._job_folder, plan, before, kln_packages.installed(), hidden, folder)
            return notes

        before = self._database

        self._run("remove", plan.remove, len(plan.remove) + len(plan.along), _("Removing the apps…"), after, ultra=hide)

    def _put_back(self):
        names = self._back.names(True)
        if self._entries.get_active():
            shown = kln_home.show_entries()
            self._say(ngettext("{count} menu entry is back.", "{count} menu entries are back.", shown).format(count=shown))
            self._entries.set_visible(False)
            self._entries.set_active(False)
            if not names:
                self.refresh()
                return
        self._install_checked(names)

    def _install_checked(self, names, then=None):
        """Install names when their repositories are active; then is a page to open after it."""
        missing = kln_packages.missing_repos(names)
        if missing:
            waiting = {p for packages in missing.values() for p in packages}
            MissingRepos(self._window, missing, [p for p in names if p not in waiting], self._install).present()
        else:
            self._install(names, then)

    def _install(self, names, then=None):

        def after():
            database = kln_packages.installed()
            missing = [p for p in names if p not in database]
            notes = [_("Done: {apps} back.").format(apps=_apps(len(names) - len(missing)))]
            restored = kln_home.put_back([p for p in names if p not in missing])
            if restored:
                notes.append(_("Your own settings are back too: {apps}.").format(apps=", ".join(restored)))
            if missing:
                notes.append(_("Not found in your repositories: {apps}.").format(apps=", ".join(missing)))
            kln_summary.write_return(self._job_folder, names, before, database, restored)
            if then and kln_packages.has_browser():
                to_window(kln_header.open_url, then.as_uri())
            return notes

        before = self._database

        self._run("install", names, 0, _("Putting the apps back…"), after, quiet=then is not None)

    def _run(self, command, names, total, text, after, ultra=False, quiet=False):
        self._output.get_buffer().set_text("")
        self._total, self._done, self._job = total, 0, text
        self._progress.set_fraction(0)
        self._stack.set_sensitive(False)
        self._window.working = True
        self._say(text, working=True)
        self._details.set_visible(True)
        log.log_subsection(f"{command}: {' '.join(names)}")
        self._job_folder = kln_summary.new_job(command)

        def work():
            with open(self._job_folder / kln_summary.OUTPUT, "w", encoding="utf-8") as output:
                output.write(f"kiro-lean {command} {' '.join(names)}\n\n")
                code = job(output)
                output.write(f"\nexit code: {code}\n")
            return answer(code)

        def job(output):
            try:
                process = subprocess.Popen(["pkexec", HELPER, command, *names], text=True, errors="replace",
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            except OSError as error:
                return str(error)
            for line in process.stdout:
                output.write(line)
                to_window(self._line, line)
            return process.wait()

        def answer(code):
            if isinstance(code, str):
                return code
            if code in CANCELLED:
                return _("Cancelled: nothing was changed.")
            if code == PACMAN_BUSY:
                return _("Another program is installing or removing software. Try again when it is ready.")
            if code == NO_CONNECTION:
                return _("No connection to the repositories: nothing was changed. Try again later.")
            if code != 0:
                to_window(self._details.set_active, True)
                return _("Stopped: see the details. They are saved in {path}.").format(path=self._job_folder)
            return after(), True

        def done(result):
            notes, finished = result if isinstance(result, tuple) else ([result], False)
            self._stack.set_sensitive(True)
            self._window.working = False
            self._say(" ".join(notes), report=finished)
            # After installing a browser the summary opens by itself
            if finished and not quiet:
                Answer(self._window, self._ultra.icon if ultra else self._lean.icon, notes[0], notes[1:],
                       (_("Open summary"), self._open_summary)).present()
            self.refresh()

        _in_thread(work, done)

    def _line(self, line):
        buffer = self._output.get_buffer()
        buffer.insert(buffer.get_end_iter(), line)
        self._output.scroll_to_iter(buffer.get_end_iter(), 0, False, 0, 0)
        download, work = DOWNLOADING.match(line), WORKING.match(line)
        if download:
            package = re.sub(r"-[^-]+-[^-]+-[^-]+$", "", download.group(1))
            self._status.set_label(_("Downloading {package}…").format(package=package))
        elif work:
            self._status.set_label(f"{self._job} {work.group(1)}")
        elif line.startswith(FINISHING):
            self._status.set_label(_("Almost done: finishing the system. This can take some minutes, do not turn off your computer."))
        if self._total and line.startswith("removing "):
            self._done += 1
            self._progress.set_fraction(min(1, self._done / self._total))
        elif not self._total:
            self._progress.pulse()
