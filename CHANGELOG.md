# Changelog

## 2027.01.01

### What Changed

- First version: make an installed Kiro or KiroTux lean with one click, or choose which apps stay.
- Ultra lean, the second feather: everything that Customize offers (6.9 GB on a new Kiro). The confirmation says what you
  would miss, and "Change this choice" opens Customize with the same ticks.
- Ultra lean hides up to twelve entries in your own menu: Vulkan Cube (2), Qt V4L2 (2), Software Token (2), and Qt Assistant,
  Designer, Linguist and D-Bus Viewer. Other apps need their packages. Put back shows them again.
- Kiro Lean waits up to a minute when another program uses pacman, such as the update check right after login.
- On Customize a tick means "remove this".
- The Lean confirmation asks about the spare kernel (off by default).
- Customize page with every optional app, its description and size, and the kernels that are not running.
- Save a choice in a file and import it on the next installation; Streamline profiles of ArchLinux Tweak Tool work too.
- Put back reinstalls what was removed and turns its services on again.
- An extra kernel can go together with its headers; the boot menu follows with systemd-boot, GRUB and Limine.
- Premium apps are never removed, not even along with another app.
- On a lean system the button checks again, and a window says that everything was cleaned already.
- When a job is done, a window says so and offers to open the summary.
- A summary after every removal and every Put back: a web page with what went or came back, the space it freed and what
  stayed and why. "Summaries" on the first page lists them all, and every page links to the one before it. Without a web browser the app offers
  to install one: Firefox, Brave, Chromium or Vivaldi.
- In 14 languages.
- Every job has its own folder in `~/.config/kiro-lean/logs/` with the complete output, also when it failed or was
  cancelled.
- A Help page with the questions people ask, and the first page says in one sentence what the app is for.
- The status line shows which app is being downloaded, removed or installed, and that the last part can take minutes.
- Ultra lean also hides "YAD settings" and "Icon Browser".
- Put back says what it lists, and has two quick choices: Everything ticks the whole list, Back to lean only what Ultra lean took.
- Put back first checks that the needed repositories are active in `/etc/pacman.conf`, and says which one is missing.
- A warning before the last web browser goes. Browsers from the AUR and Flatpak count too.
- Optional: move the settings of well-known apps to `~/.config/kiro-lean/backup/`.

### Technical Details

- `gen-lists.py` reads the package lists of all Kiro and KiroTux ISOs. A package that is core on one ISO is offered on
  none, except the apps that the KiroTux installer already lets people untick.
- Lean is read from the Kiro ISO Builder (`LEAN_KEEP`), so the word means the same in both apps.
- `pacman -Rs --print` decides what really goes. An app that something else needs stays, with the reason.
- The root helper repeats every check, because a choice file can hold any name.
- `kln-limine` edits a hand-made Limine menu and renumbers `default_entry`: a wrong number stops Limine from booting by
  itself. Where Limine's own pacman hook is installed, that does the work.
- Tested in virtual machines: Kiro (Lean frees 5.0 GB, everything put back, saved choice on a second installation),
  KiroTux Ohmychadwm, Niri DMS and Plasma. The package lists of 22 ISOs: Lean takes no core package on any of them.

### Files Modified

- All files are new.
