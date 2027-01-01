"""The app itself, in every language, on a screen nobody sees (Xvfb). Nothing on the system is changed."""

import os
import shutil
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LANGUAGES = ["en", *(REPO / "po/LINGUAS").read_text().split()]


def check(language):
    """Run window_check.py in one language."""
    environment = {**os.environ, "KLN_LANGUAGE": language, "GDK_BACKEND": "x11", "GSK_RENDERER": "cairo",
                   "GTK_THEME": "Adwaita", "GTK_A11Y": "none", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1366x768x24", sys.executable,
                           str(REPO / "tests/window_check.py")], capture_output=True, text=True, env=environment,
                          timeout=180, check=False)


@unittest.skipUnless(shutil.which("xvfb-run"), "needs xvfb-run")
class Window(unittest.TestCase):
    """Every page, window and job."""

    def test_every_language(self):
        with ThreadPoolExecutor(4) as pool:
            for language, result in zip(LANGUAGES, pool.map(check, LANGUAGES)):
                with self.subTest(language=language):
                    # Not the exit code: xvfb-run itself sometimes ends with 1 when several close at the same time
                    self.assertEqual(result.stdout.strip().splitlines()[-1:], ["ok"],
                                     result.stdout[-1500:] + result.stderr[-1500:])
                    self.assertNotIn("Traceback", result.stderr)
                    bad = [x for x in result.stderr.splitlines() if "CRITICAL" in x or "Gtk-WARNING" in x]
                    self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
