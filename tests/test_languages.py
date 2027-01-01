"""Every language is complete and fits the code. Needs gettext and python-polib; changes nothing."""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import polib
except ImportError:
    polib = None

REPO = Path(__file__).resolve().parent.parent
LANGUAGES = (REPO / "po/LINGUAS").read_text().split()


def holders(text):
    """The {placeholders} of a text, sorted."""
    return sorted(re.findall(r"\{\w+\}", text))


@unittest.skipUnless(polib, "needs python-polib")
class Languages(unittest.TestCase):
    """The catalogs in po/ and the compiled ones that ship."""

    def test_thirteen_next_to_english(self):
        self.assertEqual(len(LANGUAGES), 13)
        shipped = {p.parent.parent.name for p in (REPO / "usr/share/locale").glob("*/LC_MESSAGES/kiro-lean.mo")}
        self.assertEqual(shipped, set(LANGUAGES))

    def test_template_has_every_text_of_the_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["xgettext", "--language=Python", "--from-code=UTF-8", "--keyword=_", "--keyword=N_",
                            "--keyword=ngettext:1,2", "-o", f"{tmp}/now.pot",
                            *sorted(str(p) for p in (REPO / "usr/share/kiro-lean").glob("*.py"))], check=True)
            now = {e.msgid for e in polib.pofile(f"{tmp}/now.pot")}
        self.assertEqual(now - {e.msgid for e in polib.pofile(str(REPO / "po/kiro-lean.pot"))}, set(),
                         "new texts: run po/make-mo.sh and translate them")

    def test_complete_and_same_placeholders(self):
        template = {e.msgid for e in polib.pofile(str(REPO / "po/kiro-lean.pot"))}
        for language in LANGUAGES:
            catalog = polib.pofile(str(REPO / f"po/{language}.po"))
            with self.subTest(language=language):
                self.assertEqual([e.msgid for e in catalog.untranslated_entries() + catalog.fuzzy_entries()], [])
                self.assertEqual({e.msgid for e in catalog if not e.obsolete}, template)
                for entry in catalog:
                    if entry.msgid_plural:
                        for text in entry.msgstr_plural.values():
                            self.assertLessEqual(set(holders(text)), set(holders(entry.msgid_plural)), entry.msgid)
                    elif not entry.obsolete:
                        self.assertEqual(holders(entry.msgstr), holders(entry.msgid), entry.msgid)

    def test_compiled_ones_are_fresh(self):
        for language in LANGUAGES:
            source = {e.msgid: e.msgstr for e in polib.pofile(str(REPO / f"po/{language}.po")) if e.msgstr and not e.obsolete}
            built = {e.msgid: e.msgstr for e in
                     polib.mofile(str(REPO / f"usr/share/locale/{language}/LC_MESSAGES/kiro-lean.mo")) if e.msgstr}
            with self.subTest(language=language):
                self.assertEqual(source, built, "run po/make-mo.sh")


if __name__ == "__main__":
    unittest.main()
