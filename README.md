# Kiro Lean

Make an installed Kiro or KiroTux system lean with one click, or choose yourself which apps stay.

## What it does

- **Lean**: one button. Your desktop, Firefox, VLC, printing, Bluetooth and the basic tools stay, the extra apps go.
  It is the same choice as *Lean* in the Kiro ISO Builder.
  Lean and Ultra lean also hide menu entries of test and developer programs that other apps need, such as Vulkan Cube and
  Qt Designer. Put back shows them again.
- **Ultra lean**: everything that Customize offers, the spare kernel, browsers and Bluetooth included. Only your desktop
  and the core of the system stay. You see what you would miss first, and can change the choice there.
- **Customize**: every optional app with its description and size. Tick what you want to remove. Kernels are in the list
  too: an extra kernel goes together with its headers. The kernel that is running always stays. The boot menu follows:
  systemd-boot, GRUB and Limine.
- **Save my choice / Import a choice**: a plain text file with one package name per line, for your next installation.
  Streamline profiles from ArchLinux Tweak Tool work too. Kernels are not in the file.
- **Put back**: reinstalls what you removed and turns its services on again. It first checks that the needed
  repositories are in `/etc/pacman.conf`.
- **Summary**: after every removal and every Put back, a web page says what was done. It is in
  `~/.config/kiro-lean/logs/`, one folder per job, together with the complete output.
- **Help**: answers the questions people ask, in plain words.

## What it does not do

- It never removes anything before you have seen the full list, including the packages that go along.
- It never offers the core of the system, and it refuses a removal that would take a part of the core with it.
- It never removes a premium app.
- It does not leave you without a web browser unnoticed: it warns first.
- It does not touch your files. Your own settings stay in your home folder. If you tick it, the settings of well-known
  apps (browsers, GIMP, OBS Studio and others) move to `~/.config/kiro-lean/backup/<date>/`, and come back when you put
  the app back. System-wide settings of a removed app in `/etc` do go.

## Which systems

Kiro, every KiroTux edition, and the ISOs you build with the Kiro ISO Builder. Not Kiro-NixOS: it has no pacman.

## Install

```
sudo pacman -S kiro-lean
```

It is in `nemesis_repo`, which every Kiro system has. Start it from the menu or with `kiro-lean`.

## How it works

The window runs as your user. Removing and installing goes through `/usr/lib/kiro-lean/kln-helper`, which asks for your
password and accepts only the packages in `/usr/share/kiro-lean/data/optional.txt`, plus a kernel that is not running.
What was removed is written in `/var/lib/kiro-lean/removed`.

<!-- KIRO-FUNDING-FOOTER:START — managed by Kiro-HQ/cascade-readme-footer.sh -->
## Help fund Kiro

Everything I build here stays free and open — always. If Kiro or any of these
tools have ever saved you time or taught you something, a small monthly
contribution helps keep the work going. Donations target break-even, nothing
more — the core always stays free for everyone.

- GitHub Sponsors: https://github.com/sponsors/erikdubois
- Patreon: https://www.patreon.com/c/kiroproject
- YouTube memberships: https://www.youtube.com/@ErikDubois/join
- Ko-fi: https://ko-fi.com/erikdubois
- PayPal: https://www.paypal.me/erikdubois
<!-- KIRO-FUNDING-FOOTER:END -->
