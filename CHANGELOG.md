# Changelog

## 2027.01.01

### What Changed

- First version: make an installed Kiro or KiroTux lean with one click, or choose which apps stay.
- Customize page with every optional app, its description and size, and the kernels that are not running.
- Save a choice in a file and import it on the next installation; Streamline profiles of ArchLinux Tweak Tool work too.
- Put back reinstalls what was removed and turns its services on again.
- Optional: move the settings of well-known apps to `~/.config/kiro-lean/backup/`.

### Technical Details

- `gen-lists.py` reads the package lists of all Kiro and KiroTux ISOs. A package that is core on one ISO is offered on
  none, except the apps that the KiroTux installer already lets people untick.
- Lean is read from the Kiro ISO Builder (`LEAN_KEEP`), so the word means the same in both apps.
- `pacman -Rs --print` decides what really goes. An app that something else needs stays, with the reason.
- The root helper repeats every check, because a choice file can hold any name.

### Files Modified

- All files are new.
