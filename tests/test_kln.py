"""python3 -m unittest discover tests, from the repo folder. Nothing on the system is changed."""

import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "usr/share/kiro-lean"))
os.environ["KLN_LANGUAGE"] = "en"

import kln_home  # noqa: E402
import kln_packages as kp  # noqa: E402
import kln_summary  # noqa: E402

BUILDER = Path.home() / "KIRO-ISO-CALAMARES/kiro-iso-builder"


class Lists(unittest.TestCase):
    """The generated lists."""

    def test_nothing_is_both_offered_and_protected(self):
        self.assertFalse(kp.offered() & kp.protected())

    def test_browsers_to_choose_from_may_be_installed(self):
        text = (REPO / "usr/share/kiro-lean/kln_gui.py").read_text()
        names = set(re.findall(r'"([a-z-]+)": "', re.search(r"^BROWSERS = (.*)$", text, re.M).group(1)))
        self.assertEqual(len(names), 4)
        self.assertTrue(names <= kp.offered())

    def test_lean_is_offered(self):
        self.assertTrue(set(kp.lean_names()) <= kp.offered())

    def test_never_offered(self):
        self.assertFalse(kp.offered() & {"archlinux-logout", "kiro-keybindings", "variety", "kiro-atelier-wallpapers", "adw-gtk-theme",
                                         "kiro-lean", "linux-cachyos", "pacman", "sddm-git"})

    def test_titles_are_translatable(self):
        self.assertTrue({t for t, _p in kp.categories()} <= set(kp.TITLES))

    @unittest.skipUnless(BUILDER.is_dir(), "needs the Kiro ISO Builder source")
    def test_lean_is_the_builders_lean(self):
        spec = importlib.util.spec_from_file_location("gen", REPO / "gen-lists.py")
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)
        keep, _editions = gen.builder_lean()
        optional = {p for p, tier in gen.tiers(gen.KIRO_LIST).items() if tier == "3"}
        lean = {line.split()[0] for line in kp._lines(kp.DATA / "lean.txt") if not line.startswith("#")}
        self.assertEqual(lean, optional - keep)


class Plans(unittest.TestCase):
    """make_plan with pacman's answers played back."""

    def plan(self, names, answers, database, kernels=None):
        with mock.patch.object(kp, "_print_removal", side_effect=answers), \
                mock.patch.object(kp, "kernels", return_value=kernels or {}):
            return kp.make_plan(names, {n: (size, "") for n, size in database.items()})

    def test_needed_app_stays(self):
        text = ":: removing tuned-ppd breaks dependency 'tuned-ppd' required by caelestia-shell\n"
        plan = self.plan(["tuned-ppd", "gimp"], [(1, "", text), (0, "gimp\nbabl\n", "")],
                         {"tuned-ppd": 1, "gimp": 10, "babl": 5})
        self.assertEqual((plan.remove, plan.along, plan.size), (["gimp"], ["babl"], 15))
        self.assertIn("tuned-ppd", plan.kept)

    def test_core_package_blocks_only_its_app(self):
        plan = self.plan(["gimp", "peek"],
                         [(0, "gimp\npeek\nsddm-git\n", ""), (0, "gimp\n", ""), (0, "peek\nsddm-git\n", ""),
                          (0, "gimp\n", "")], {"gimp": 1, "peek": 1, "sddm-git": 1})
        self.assertEqual(plan.remove, ["gimp"])
        self.assertIn("peek", plan.kept)

    def test_premium_never_goes(self):
        names = {"gimp": 1, "thunar": 1, "kirotux-xfce-premium": 1}
        plan = self.plan(["gimp", "kirotux-xfce-premium"],
                         [(0, "gimp\nkirotux-xfce-premium\n", ""), (0, "gimp\nkirotux-xfce-premium\n", "")], names)
        self.assertEqual(plan.remove, [])
        self.assertIn("gimp", plan.kept)
        self.assertFalse([p for p in kp.offered() if kp.PREMIUM.match(p)])

    def test_unknown_name_is_ignored(self):
        self.assertEqual(self.plan(["pacman", "sddm-git"], [], {"pacman": 1, "sddm-git": 1}).remove, [])

    def test_unclear_answer_stops(self):
        with self.assertRaises(kp.PlanError):
            self.plan(["gimp"], [(1, "", "error: something else")], {"gimp": 1})

    def test_kernel_goes_with_its_headers(self):
        names = {"linux-cachyos": 5, "linux-cachyos-headers": 2, "linux-lts": 5}
        plan = self.plan(["linux-cachyos", "linux-lts"], [(0, "linux-cachyos\nlinux-cachyos-headers\n", "")], names,
                         {"linux-cachyos": "", "linux-lts": "Running now"})
        self.assertEqual(plan.remove, ["linux-cachyos", "linux-cachyos-headers"])


class UltraLean(unittest.TestCase):
    """Ultra lean is everything Customize offers and the spare kernels."""

    def test_ultra(self):
        with mock.patch.object(kp, "kernels", return_value={"linux": "Running now", "linux-lts": ""}):
            names = set(kp.ultra_names({}))
        self.assertEqual(names, (kp.offered() | {"linux-lts"}) - set(kp.ULTRA_KEEP))
        self.assertFalse(names & kp.protected())
        self.assertTrue(set(kp.ULTRA_KEEP) <= kp.offered())


class Kernels(unittest.TestCase):
    """Which kernels may go."""

    def look(self, release, installed):
        with tempfile.TemporaryDirectory() as tmp:
            for name, kernel in installed.items():
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "pkgbase").write_text(kernel + "\n")
            with mock.patch.object(kp, "MODULES", Path(tmp)), \
                    mock.patch.object(kp.os, "uname", return_value=mock.Mock(release=release)):
                return kp.kernels(dict.fromkeys(installed.values()))

    def test_running_stays(self):
        found = self.look("1-lts", {"1-lts": "linux-lts", "2": "linux"})
        self.assertEqual(found["linux"], "")
        self.assertTrue(found["linux-lts"])

    def test_updated_running_kernel_locks_all(self):
        self.assertTrue(all(self.look("0-old", {"1-lts": "linux-lts", "2": "linux"}).values()))


class Personal(unittest.TestCase):
    """A stored choice keeps to the same rules."""

    def test_only_what_may_go(self):
        database = dict.fromkeys(["gimp", "linux", "linux-lts", "pacman", "kirotux-xfce-premium"], (1, ""))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(kp, "PERSONAL", Path(tmp) / "mine.txt"), \
                mock.patch.object(kp, "PERSONAL_SHIPPED", Path(tmp) / "shipped.txt"), \
                mock.patch.object(kp, "kernels", return_value={"linux": "Running now", "linux-lts": ""}):
            self.assertIsNone(kp.read_personal(database))
            kp.PERSONAL_SHIPPED.write_text("linux-lts\n")
            self.assertEqual(kp.read_personal(database), ["linux-lts"])
            kp.PERSONAL.write_text(kp.choice_text(["gimp", "linux", "linux-lts", "pacman", "kirotux-xfce-premium", "peek"]))
            self.assertEqual(kp.read_personal(database), ["gimp", "linux-lts"])


class Browsers(unittest.TestCase):
    """The warning before the last web browser goes."""

    ENTRY = ("[Desktop Entry]\nName=X\nCategories=Network;WebBrowser;\n"
             "MimeType=text/html;x-scheme-handler/http;\n\n[Desktop Action private]\nNoDisplay=true\n")

    def last(self, entries, packages, going):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in entries.items():
                path = Path(tmp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            for package, file in packages.items():
                (Path(tmp) / "db" / f"{package}-1.0-1").mkdir(parents=True)
                (Path(tmp) / "db" / f"{package}-1.0-1" / "files").write_text(
                    f"%FILES%\nusr/share/applications/\nusr/share/applications/{file}\n")
            folders = [Path(tmp) / "sys", Path(tmp) / "home", Path(tmp) / "flatpak"]
            with mock.patch.object(kp, "_menu_folders", return_value=folders), \
                    mock.patch.object(kp, "LOCAL_DB", Path(tmp) / "db"):
                return kp.takes_last_browser(going)

    def test_warns_only_for_the_last(self):
        entries = {"sys/firefox.desktop": self.ENTRY, "sys/brave-browser.desktop": self.ENTRY}
        packages = {"firefox": "firefox.desktop", "brave-bin": "brave-browser.desktop"}
        self.assertFalse(self.last(entries, packages, ["brave-bin"]))
        self.assertTrue(self.last(entries, packages, ["brave-bin", "firefox"]))

    def test_other_sources_count(self):
        entries = {"sys/firefox.desktop": self.ENTRY, "flatpak/io.gitlab.librewolf.desktop": self.ENTRY}
        self.assertFalse(self.last(entries, {"firefox": "firefox.desktop"}, ["firefox"]))

    def test_own_copy_is_no_browser(self):
        entries = {"sys/firefox.desktop": self.ENTRY, "home/firefox.desktop": self.ENTRY}
        self.assertTrue(self.last(entries, {"firefox": "firefox.desktop"}, ["firefox"]))

    def test_no_browser_before_is_no_warning(self):
        self.assertFalse(self.last({"sys/gimp.desktop": "[Desktop Entry]\nName=G\n"}, {"gimp": "gimp.desktop"}, ["gimp"]))


class Summary(unittest.TestCase):
    """The web page after a job."""

    def test_removal_and_return(self):
        before = {"gimp": (2_000_000_000, "Editor <b>"), "babl": (1_000_000, "lib"), "fd": (1, "find")}
        plan = kp.Plan(remove=["gimp"], along=["babl"], kept={"fd": "hwdetect needs it"}, size=1)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(kln_summary, "LOGS", Path(tmp) / "s"):
            self.assertIsNone(kln_summary.latest())
            page = kln_summary.write_removal(kln_summary.new_job("remove"), plan, before, {"fd": (1, "find")}, ["Vulkan Cube"], None).read_text()
            for text in ("2.0 GB", "Editor &lt;b&gt;", "babl", "hwdetect needs it", "Vulkan Cube"):
                self.assertIn(text, page)
            self.assertNotIn(os.uname().nodename, page)
            page = kln_summary.write_return(kln_summary.new_job("install"), ["gimp", "peek"], {"fd": (1, "")}, before, ["gimp"]).read_text()
            self.assertIn("peek", page)
            self.assertIsNotNone(kln_summary.latest())


class Repos(unittest.TestCase):
    """Put back looks at pacman.conf first."""

    def missing(self, active, names):
        result = mock.Mock(stdout="\n".join(active))
        with mock.patch.object(kp.subprocess, "run", return_value=result):
            return kp.missing_repos(names)

    def test_names_the_missing_repository(self):
        names = ["gimp", "nomacs", "brave-bin", "flameshot-git"]
        kiro = ["core", "extra", "nemesis_repo", "chaotic-aur", "cachyos"]
        self.assertEqual(self.missing(kiro, names), {})
        self.assertEqual(self.missing(["core", "extra", "nemesis_repo", "cachyos"], names), {"chaotic-aur": ["nomacs"]})
        self.assertEqual(self.missing(["core", "extra", "chaotic-aur"], names), {"nemesis_repo": ["flameshot-git"]})

    def test_every_app_has_a_repository(self):
        known = {line.split()[0] for line in kp._lines(kp.DATA / "repos.txt")}
        self.assertEqual(kp.offered() - known, set())
        self.assertTrue({"linux-lts", "linux-lts-headers", "linux-cachyos"} <= known)


class Files(unittest.TestCase):
    """Choice files and the settings backup."""

    def test_choice_round_trip_and_streamline(self):
        database = {"gimp": (1, ""), "peek": (1, "")}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "choice.txt"
            path.write_text(kp.choice_text(["peek", "gimp"]))
            self.assertEqual(kp.read_choice(path, database), (["gimp", "peek"], 0))
            path.write_text("# Streamline package list\n\ngimp\npacman\n--root=/x\ninkscape\n")
            self.assertEqual(kp.read_choice(path, database), (["gimp"], 3))
            path.write_text("")
            self.assertEqual(kp.read_choice(path, database), ([], 0))

    def test_settings_go_and_come_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".config/GIMP/3.0").mkdir(parents=True)
            (home / ".config/GIMP/3.0/gimprc").write_text("mine")
            with mock.patch.object(kln_home, "HOME", home), \
                    mock.patch.object(kln_home, "BACKUP", home / ".config/kiro-lean/backup"), \
                    mock.patch.object(kln_home, "_running", return_value=set()):
                folder, left = kln_home.back_up(["gimp"])
                self.assertEqual(left, [])
                self.assertFalse((home / ".config/GIMP").exists())
                self.assertTrue((folder / "gimp/.config/GIMP/3.0/gimprc").is_file())
                self.assertEqual(kln_home.put_back(["gimp"]), ["gimp"])
                self.assertEqual((home / ".config/GIMP/3.0/gimprc").read_text(), "mine")
                self.assertFalse(folder.exists())

    def test_menu_entries_hide_and_come_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            system, user = Path(tmp) / "system", Path(tmp) / "user"
            system.mkdir()
            user.mkdir()
            for entry in ("vkcube", "qv4l2"):
                (system / f"{entry}.desktop").write_text(f"[Desktop Entry]\nName={entry} name\nExec={entry}\n")
            (user / "qv4l2.desktop").write_text("[Desktop Entry]\nName=my own\n")
            with mock.patch.object(kln_home, "SYSTEM_MENU", system), mock.patch.object(kln_home, "USER_MENU", user):
                self.assertEqual(kln_home.hide_entries(), ["vkcube name"])
                self.assertIn("NoDisplay=true", (user / "vkcube.desktop").read_text())
                self.assertEqual(kln_home.hide_entries(), [])
                self.assertEqual(kln_home.show_entries(), 1)
                self.assertEqual([p.name for p in user.iterdir()], ["qv4l2.desktop"])

    def test_open_app_keeps_its_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".config/chromium").mkdir(parents=True)
            with mock.patch.object(kln_home, "HOME", home), \
                    mock.patch.object(kln_home, "BACKUP", home / "backup"), \
                    mock.patch.object(kln_home, "_running", return_value={"chromium"}):
                self.assertEqual(kln_home.back_up(["chromium"]), (None, ["chromium"]))


LIMINE = """timeout: 5
default_entry: {default}

/+Arch Linux
    comment: machine
    //linux
        protocol: linux
        path: boot():/vmlinuz-linux
        module_path: boot():/initramfs-linux.img
    //linux-lts
        protocol: linux
        path: boot():/vmlinuz-linux-lts#{sum}
        module_path: boot():/initramfs-linux-lts.img
/Windows
    protocol: efi
    path: boot():/EFI/Microsoft/Boot/bootmgfw.efi
"""


class Limine(unittest.TestCase):
    """The hand-made Limine menu. Entries count from 1, folders too: folder 1, linux 2, lts 3, Windows 4."""

    def setUp(self):
        path = str(REPO / "usr/lib/kiro-lean/kln-limine")
        loader = importlib.machinery.SourceFileLoader("limine", path)
        spec = importlib.util.spec_from_loader("limine", loader)
        self.lim = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode = True
        loader.exec_module(self.lim)

    def menu(self, default):
        return LIMINE.format(default=default, sum="a" * 128)

    def test_default_moves_along(self):
        for before, after in (("2", "2"), ("3", "2"), ("4", "3"), ("Arch Linux/linux-lts", "2"), ("Windows", "Windows")):
            text, removed = self.lim.remove(self.menu(before), "linux-lts", "linux")
            self.assertEqual(len(removed), 1)
            self.assertIn(f"default_entry: {after}\n", text)
            self.assertNotIn("linux-lts", text)
            self.assertIn("vmlinuz-linux\n", text)

    def test_linux_is_not_linux_lts(self):
        text, _removed = self.lim.remove(self.menu("3"), "linux", "linux-lts")
        self.assertIn("vmlinuz-linux-lts", text)
        self.assertNotIn("vmlinuz-linux\n", text)
        self.assertIn("default_entry: 2\n", text)

    def test_unknown_running_kernel_changes_nothing(self):
        self.assertEqual(self.lim.remove(self.menu("2"), "linux-lts", "linux-zen"), (self.menu("2"), []))

    def test_empty_folder_goes(self):
        text = self.menu("2") + "/Spare\n    //zen\n        path: boot():/vmlinuz-linux-zen"
        self.assertNotIn("Spare", self.lim.remove(text, "linux-zen", "linux")[0])

    def test_back_again(self):
        for default in ("2", "4"):
            text, removed = self.lim.remove(self.menu(default), "linux-lts", "linux")
            self.assertEqual(self.lim.add(text, "linux-lts", "linux", removed),
                             self.menu(default).replace("#" + "a" * 128, "").replace("    //linux-lts", "//linux-lts"))


class Helper(unittest.TestCase):
    """The root helper refuses before it does anything; run here as a normal user."""

    def refuses(self, *args):
        result = subprocess.run([REPO / "usr/lib/kiro-lean/kln-helper", *args], capture_output=True, text=True,
                                check=False)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_refuses(self):
        for args in (("remove", "pacman"), ("remove", "gimp", "sddm-git"), ("remove", "--root=/tmp"), ("remove",),
                     ("install", "pacman"), ("remove", "kirotux-xfce-premium"), ("upgrade",), (), ("remove", "### Fonts"),
                     ("remove", (Path("/usr/lib/modules") / os.uname().release / "pkgbase").read_text().strip())):
            with self.subTest(args=args):
                self.refuses(*args)


if __name__ == "__main__":
    unittest.main()
