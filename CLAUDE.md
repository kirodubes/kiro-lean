# kiro-lean

GTK4 Python app that makes an **installed** Kiro or KiroTux lean. Free, on every ISO except Kiro-NixOS.

- **Entry point:** `usr/share/kiro-lean/kiro-lean.py`, started by `usr/bin/kiro-lean`. Modules are prefixed `kln_`.
- **Lists are generated:** never edit `usr/share/kiro-lean/data/`; run `repo.sh` (up.sh does). Lean comes from the Kiro ISO
  Builder's `LEAN_KEEP`: change it there.
- **Never offered:** a package that is TIER 1 or 2 on any ISO, unless the KiroTux installer page lists it. Also never
  `archlinux-logout` and `kiro-keybindings`: the window manager editions bind keys to them, and `kiro-atelier-wallpapers`:
  the desktop and the SDDM login screen show a picture from it (both went blank on 2027-01-01).
- **Premium apps are never removed** (Erik, 2027-01-01), not offered and not along with something else: `PREMIUM` in
  `kln_packages.py` and in the helper.
- **A tick means "do this one"** on Customize (remove) and on Put back (Erik, 2027-01-01), unlike the installer and the
  builder, where it means "stays".
- **The Lean button** removes only what the builder's Lean removes. Kiro's tweak tools and a desktop's own apps go through
  Customize only. The spare kernel is asked in the Lean confirmation, off by default.
- **Ultra lean** (Erik, 2027-01-01: "everything selected") = all of Customize + the kernels that are not running, without
  `ULTRA_KEEP`: small tools that Kiro's own scripts call, and the look of KiroTux Plasma. A new Kiro script that
  calls an offered package → add that package there.
- **Hidden menu entries** (Erik, 2027-01-01: only with Ultra lean): `MENU_ENTRIES` in `kln_home.py`, files with our mark in the
  user's own `~/.local/share/applications`, never system-wide. Put back deletes only files with that mark.
- **Busy pacman:** the helper waits up to 60 s before it touches a service; `pamac-tray` locks pacman right after login.
- **Every click gets a clear answer** (Erik, 2027-01-01): nothing left to remove opens the `Answer` window, as does the end of every job. Put back is one list
  for all removals; "Everything" and "Back to lean" only set its ticks.
- **Personal list** (Erik, 2027-01-01): Ctrl + click on Ultra lean uses `~/.config/kiro-lean/my-choice.txt` when it exists, else the list
  in the package, `data/my-choice.txt` (Erik makes it, we copy it in). Ctrl + click on Save my choice writes the first. Not mentioned in the app, the README or the news. Same checks as every removal.
- **Root work:** only `usr/lib/kiro-lean/kln-helper` (`remove`, `install`). It repeats the checks of `kln_packages.py`; change
  both together.
- **Kernels:** the running kernel always stays. Running kernel unknown (updated, not restarted): all stay. The
  helper rewrites GRUB's menu; `kln-limine` edits a hand-made Limine menu and renumbers its default entry.
- **Home folder:** never delete anything there. `kln_home.SETTINGS` is hand-made; `~/.claude` is left out on purpose.
- `kln_packages.py` and `kln_home.py` import no GTK, so they can be tested.
- Removed apps are also written to `/etc/kiro-extras-removed`, which kiro-audit reads.
- Wording: "lean", never "bloat". The texts are for Kiro and KiroTux alike: no "Make Kiro lean" (Erik, 2027-01-01).
- After changing a visible text: `po/make-mo.sh`, then translate the new entries.
- **Tests:** `python3 -m unittest discover tests`, `ruff check .`
