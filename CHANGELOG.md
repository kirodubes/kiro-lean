# Changelog

## 2027.01.01

### What Changed

- First version: make an installed Kiro or KiroTux lean with one click, or choose which apps stay.
- Ultra lean, the second feather: everything that Customize offers (6.9 GB on a new Kiro). The confirmation says what you
  would miss, and "Change this choice" opens Customize with the same ticks.
- On Customize a tick means "remove this".
- The Lean confirmation asks about the spare kernel (off by default).
- Customize page with every optional app, its description and size, and the kernels that are not running.
- Save a choice in a file and import it on the next installation; Streamline profiles of ArchLinux Tweak Tool work too.
- Put back reinstalls what was removed and turns its services on again.
- An extra kernel can go together with its headers; the boot menu follows with systemd-boot, GRUB and Limine.
- Premium apps are never removed, not even along with another app.
- On a lean system the button checks again and answers that it is lean, and the page offers to put apps back.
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
