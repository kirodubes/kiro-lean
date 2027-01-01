"""The Help page: the questions people ask, answered in plain words."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango

from kln_i18n import _


def _questions():
    return (
        (_("What does this app do?"),
         _("Linux has a wealth of great, free apps, and Kiro is our showcase for them: install it and discover what is out "
           "there. KiroTux starts with a smaller selection, and its installer lets you leave out even more.") + "\n\n" +
         _("Kiro Lean does the same on a system that is already installed. Found your favorites? Remove the rest, and you "
           "get more free disk space and a shorter menu. Changed your mind? Put everything back.")),
        (_("What is the difference between Lean and Ultra lean?"),
         _("Lean removes the extra apps and keeps what most people use: Firefox, VLC, printing, Bluetooth and the basic "
           "tools.") + "\n" +
         _("Ultra lean removes everything that can go: also the browsers, printing, Bluetooth, the firewall and the spare "
           "kernel. Your desktop and the core of the system stay. Choose it when you want to build up your own system.")),
        (_("Can I choose myself?"),
         _("Yes. On Customize you see every app that can go, with its size. Tick what you want to remove.")),
        (_("Is it safe?"),
         _("Nothing is removed before you have seen the full list and typed your password. The core of the system, your "
           "desktop, the kernel you use, your wallpapers and premium apps are never removed.")),
        (_("What happens to my files and settings?"),
         _("Your files stay. Your own settings of an app stay too, so an app that you put back works as before. Only its "
           "system-wide settings in /etc go.")),
        (_("How do I get my apps back?"),
         _("Open Put back. It lists everything that was removed. Everything ticks the whole list. Back to lean ticks only "
           "what Ultra lean removed on top of Lean. You need an internet connection, and your system is updated at the same "
           "time.") + "\n" +
         _("On KiroTux the list also shows the apps that you left out in the installer, so you can still add them.")),
        (_("Why does an app stay that I wanted to remove?"),
         _("Another app needs it. The list tells you which one.")),
        (_("What is the spare kernel?"),
         _("The kernel is the heart of the system. Kiro and KiroTux have a second one, so that you can still start your computer when an "
           "update breaks the first. Without it you have a shorter start menu, but no way back in.")),
        (_("I am going to install Kiro or KiroTux again. Can I keep my choice?"),
         _("Yes. Press Save my choice on Customize and keep the file on another disk. After the installation, press Import a "
           "choice.")),
    )


def build():
    """Return the page."""
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    for side in ("start", "end", "top", "bottom"):
        getattr(page, f"set_margin_{side}")(24)
    for question, answer in _questions():
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for text, css in ((question, "kln-section"), (answer, None)):
            label = Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=90,
                              selectable=css is None, focusable=False)
            if css:
                label.add_css_class(css)
            box.append(label)
        page.append(box)
    return Gtk.ScrolledWindow(child=page, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
