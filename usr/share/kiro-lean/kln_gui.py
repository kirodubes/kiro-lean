"""The window body: the Lean, Customize and Put back pages, the confirmation and the progress panel."""

import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango

import kln_header
import kln_home
import kln_packages
import log
from kln_i18n import _, ngettext
from kln_spinner import Spinner, to_window

HELPER = "/usr/lib/kiro-lean/kln-helper"
TWEAK_TOOL = "archlinux-tweak-tool"
CURSOR = "bibata-cursor-theme"
# pkexec's own exit codes: the password window was closed, or the password was wrong
CANCELLED = (126, 127)
# kln-helper's own exit code
NO_CONNECTION = 5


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

    def __init__(self, parent, plan, database, on_yes):
        super().__init__(title=_("Remove these apps?"), transient_for=parent, modal=True,
                         default_width=620, default_height=620)
        box = _margins(_vbox(12), 18)
        self.set_child(box)
        total = len(plan.remove) + len(plan.along)
        box.append(_label(ngettext("{count} package goes and frees {size}", "{count} packages go and free {size}",
                                   total).format(count=total, size=kln_packages.human(plan.size)), "kln-title"))
        if plan.last_browser:
            warning = _vbox(2)
            warning.add_css_class("kln-warning")
            warning.append(_label(_("No web browser will be left on this system."), "kln-section"))
            warning.append(_label(_("Keep one if you want to go online. You can also put one back later with Kiro Lean.")))
            box.append(warning)
        content = _vbox(14)
        self._part(content, _("Your choice"), [(p, database[p][1]) for p in plan.remove])
        self._part(content, _("Goes along, nothing else uses it"), [(p, database[p][1]) for p in plan.along])
        self._part(content, _("Stays"), sorted(plan.kept.items()))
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
            on_yes(plan, backup)

        buttons.append(_button(_("Cancel"), self.close))
        buttons.append(_button(_("Remove"), yes, "destructive-action"))
        box.append(buttons)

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


class Body(Gtk.Box):
    """The pages with their switcher, and the panel that shows a running job."""

    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._window = window
        self._database, self._lean_plan, self._kernels = {}, None, {}
        self._total = self._done = 0
        self._asked = False
        self.append(kln_header.build_header(window))
        self._stack = Gtk.Stack(vexpand=True)
        switcher = _margins(Gtk.StackSwitcher(stack=self._stack, halign=Gtk.Align.CENTER), 10)
        self.append(switcher)
        self.append(self._stack)
        self._stack.add_titled(self._lean_page(), "lean", _("Lean"))
        self._stack.add_titled(self._customize_page(), "customize", _("Customize"))
        self._stack.add_titled(self._back_page(), "back", _("Put back"))
        self.append(self._panel())
        self.refresh()

    # ── Pages ─────────────────────────────────────────────────────────────

    def _lean_page(self):
        page = _margins(_vbox(18), 24)
        page.set_valign(Gtk.Align.CENTER)
        page.set_halign(Gtk.Align.CENTER)
        picture = Gtk.Image.new_from_icon_name("kiro-lean")
        picture.set_pixel_size(112)
        page.append(picture)
        self._lean_title = _label(_("Looking at your system…"), "kln-big", justify=Gtk.Justification.CENTER)
        self._lean_title.set_xalign(0.5)
        self._lean_text = _label("", max_width_chars=60, justify=Gtk.Justification.CENTER)
        self._lean_text.set_xalign(0.5)
        self._lean_button = _button(_("Make Kiro lean"), self._make_lean, "suggested-action")
        self._lean_button.add_css_class("kln-go")
        self._lean_button.set_halign(Gtk.Align.CENTER)
        self._lean_button.set_sensitive(False)
        self._lean_back = _button(_("Put apps back"), lambda: self._stack.set_visible_child_name("back"))
        self._lean_back.set_halign(Gtk.Align.CENTER)
        self._lean_back.set_visible(False)
        own = _button(_("Choose yourself"), lambda: self._stack.set_visible_child_name("customize"), "flat")
        own.set_halign(Gtk.Align.CENTER)
        for widget in (self._lean_title, self._lean_text, self._lean_button, self._lean_back, own):
            page.append(widget)
        return _scrolled(page)

    def _customize_page(self):
        page = _margins(_vbox(10), 14)
        page.append(_label(_("Untick what you do not need.")))
        self._apps = AppList(self._count_choice, True)
        page.append(_scrolled(self._apps))
        row = _hbox()
        row.append(_button(_("Keep all"), lambda: self._apps.set_all(True)))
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
        self._back = AppList(self._count_back, False)
        page.append(_scrolled(self._back))
        row = _hbox()
        row.append(_button(_("Select all"), lambda: self._back.set_all(True)))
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
        row.append(self._spinner)
        row.append(self._status)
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
            try:
                plan = kln_packages.make_plan(kln_packages.lean_names(), database)
            except kln_packages.PlanError as error:
                log.log_error(str(error))
                plan = str(error)
            return database, plan, kln_packages.removed(database)
        _in_thread(look, lambda result: self._show(*result))

    def _show(self, database, plan, gone):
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
        self._back_text.set_label(_("Tick the apps you want again.") if gone else
                                  _("Nothing to put back: no app was removed with Kiro Lean."))
        self._count_back()
        self._show_lean(plan, len(gone))
        log.log_timing("Lists shown")

    def _make_lean(self):
        if self._lean_plan and self._lean_plan.remove:
            self._confirm(self._lean_plan)
            return
        # Nothing to remove as far as we know: look again and say so, a click always gets an answer
        self._asked = True
        self._lean_button.set_sensitive(False)
        self._lean_title.set_label(_("Checking your system…"))
        self._lean_text.set_label("")
        # Long enough to see that something happens
        GLib.timeout_add(900, lambda: self.refresh() or False)

    def _show_lean(self, plan, gone):
        stays = _("Your desktop, Firefox, VLC, printing, Bluetooth and the basic tools stay.")
        self._lean_plan = None if isinstance(plan, str) else plan
        if self._lean_plan is None:
            self._lean_title.set_label(_("Kiro Lean cannot work out what to remove"))
            self._lean_text.set_label(plan)
        elif plan.remove:
            self._lean_title.set_label(_("Free {size} with one click").format(size=kln_packages.human(plan.size)))
            self._lean_text.set_label(ngettext(
                "{count} extra app goes.", "{count} extra apps go.", len(plan.remove)).format(
                    count=len(plan.remove)) + " " + stays + " " + _("You see the list first, and you can put it all back."))
        else:
            self._lean_title.set_label(_("Yes, this system is lean now") if self._asked else _("This system is lean"))
            text = _("All extra apps were removed.")
            if plan.kept:
                text = _("All extra apps were removed, except what other apps need: {apps}.").format(
                    apps=", ".join(sorted(plan.kept)))
            self._lean_text.set_label(text)
        self._asked = False
        self._lean_button.set_sensitive(True)
        self._lean_back.set_visible(gone > 0 and not (self._lean_plan and plan.remove))

    def _count_choice(self):
        names = self._apps.names(False)
        parts = [part for p in names if p in self._kernels for part in kln_packages.kernel_parts(p, self._database)]
        size = sum(self._database[p][0] for p in names + parts)
        self._choice_label.set_label(f"{_apps(len(names))}, {kln_packages.human(size)}" if names else "")
        self._remove_button.set_sensitive(bool(names))
        self._save_button.set_sensitive(bool(self._choice()))

    def _choice(self):
        # Not the kernels: the next computer may run on the one that was removed here
        return [p for p in self._apps.names(False) + list(self._back.checks) if p in kln_packages.offered()]

    def _count_back(self):
        self._back_button.set_sensitive(bool(self._back.names(True)))

    def _tick_lean(self):
        self._apps.set_all(True)
        self._apps.set_all(False, set(kln_packages.lean_names()))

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
            self._apps.set_all(True)
            self._apps.set_all(False, set(names))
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

    def _say(self, text, working=False):
        self._panel_box.set_visible(True)
        self._spinner.set_spinning(working)
        self._progress.set_visible(working)
        self._status.set_label(text)
        self._details.set_visible(self._output.get_buffer().get_char_count() > 0)

    def _free(self):
        if kln_packages.busy():
            self._say(_("Another program is installing or removing software. Try again when it is ready."))
            return False
        return True

    def _remove_choice(self):
        names = self._apps.names(False)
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

    def _confirm(self, plan):
        if self._free():
            Confirm(self._window, plan, self._database, self._remove).present()

    def _remove(self, plan, backup):
        def after():
            """Runs off the GTK thread once the apps are gone."""
            notes = [_("Done: {size} freed.").format(size=kln_packages.human(plan.size))]
            # The page gives the answer in big letters as well, when nothing extra is left
            self._asked = True
            if CURSOR in plan.remove:
                kln_home.cursor_fallback()
            if backup:
                folder, left = kln_home.back_up(backup)
                if folder:
                    notes.append(_("Your settings are in {folder}.").format(folder=folder))
                if left:
                    notes.append(_("Settings left in place, the app was still open or a file could not be moved: "
                                   "{apps}.").format(apps=", ".join(left)))
            return " ".join(notes)

        self._run("remove", plan.remove, len(plan.remove) + len(plan.along), _("Removing the apps…"), after)

    def _put_back(self):
        names = self._back.names(True)
        if not self._free():
            return
        missing = kln_packages.missing_repos(names)
        if missing:
            waiting = {p for packages in missing.values() for p in packages}
            MissingRepos(self._window, missing, [p for p in names if p not in waiting], self._install).present()
        else:
            self._install(names)

    def _install(self, names):

        def after():
            missing = [p for p in names if p not in kln_packages.installed()]
            notes = [_("Done: {apps} back.").format(apps=_apps(len(names) - len(missing)))]
            restored = kln_home.put_back([p for p in names if p not in missing])
            if restored:
                notes.append(_("Your own settings are back too: {apps}.").format(apps=", ".join(restored)))
            if missing:
                notes.append(_("Not found in your repositories: {apps}.").format(apps=", ".join(missing)))
            return " ".join(notes)

        self._run("install", names, 0, _("Putting the apps back…"), after)

    def _run(self, command, names, total, text, after):
        self._output.get_buffer().set_text("")
        self._total, self._done = total, 0
        self._progress.set_fraction(0)
        self._stack.set_sensitive(False)
        self._window.working = True
        self._say(text, working=True)
        self._details.set_visible(True)
        log.log_subsection(f"{command}: {' '.join(names)}")

        def work():
            try:
                process = subprocess.Popen(["pkexec", HELPER, command, *names], text=True, errors="replace",
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            except OSError as error:
                return str(error)
            for line in process.stdout:
                to_window(self._line, line)
            code = process.wait()
            if code in CANCELLED:
                return _("Cancelled: nothing was changed.")
            if code == NO_CONNECTION:
                return _("No connection to the repositories: nothing was changed. Try again later.")
            if code != 0:
                to_window(self._details.set_active, True)
                return _("Stopped: see the details.")
            return after()

        def done(result):
            self._stack.set_sensitive(True)
            self._window.working = False
            self._say(result)
            self.refresh()

        _in_thread(work, done)

    def _line(self, line):
        buffer = self._output.get_buffer()
        buffer.insert(buffer.get_end_iter(), line)
        self._output.scroll_to_iter(buffer.get_end_iter(), 0, False, 0, 0)
        if self._total and line.startswith("removing "):
            self._done += 1
            self._progress.set_fraction(min(1, self._done / self._total))
        elif not self._total:
            self._progress.pulse()
