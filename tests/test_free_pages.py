"""The pages of the site that are in no chapter ([[page]] in structure.toml): their place in the
menu, their text, and what is refused."""

import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_filtre import assemble, assemble_run, render

from assembler import free_pages  # noqa: E402 (test_filtre makes it importable)

PAGE = """# Bien démarrer {#demarrer}

Avant le cours, on installe $\\R$.

## Installer

```julia
using Pkg
```
"""
ENTRY = '\n[[page]]\nfile = "aide/demarrer.qmd"\nstatus = "published"\n'


def with_page(entry=ENTRY, text=PAGE, name="aide/demarrer.qmd"):
    def change(content):
        path = content / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        structure = content / "structure.toml"
        structure.write_text(structure.read_text() + entry)
    return change


class TestFreePages(unittest.TestCase):
    def built(self, edition="public", **kwargs):
        root = assemble(edition, with_page(**kwargs))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root, (root / "render/_quarto-generated.yml").read_text()

    def refused(self, message, **kwargs):
        r, root = assemble_run("public", with_page(**kwargs))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(message, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_it_is_in_the_resources_and_rendered(self):
        _, yml = self.built()
        self.assertIn("    - demarrer.qmd\n", yml)
        resources = yml[yml.index('"Ressources"'):yml.index('"À propos"')]
        self.assertIn('- href: demarrer.qmd\n            text: "Bien démarrer"', resources)

    def test_the_short_title_is_for_the_menu(self):
        root, yml = self.built(entry=ENTRY + 'short = "Démarrer"\n')
        self.assertIn('text: "Démarrer"', yml)
        self.assertIn('title: "Bien démarrer"', (root / "render/demarrer.qmd").read_text())

    def test_its_text_is_written_once_under_its_title(self):
        root, _ = self.built()
        page = (root / "render/demarrer.qmd").read_text()
        self.assertNotIn("# Bien démarrer", page)
        html = render(root, "demarrer.qmd", "html")
        self.assertIn("Installer", html)
        self.assertIn("using", html)

    def test_it_may_refer_to_the_course(self):
        root, _ = self.built(text=PAGE.replace("le cours", "le @chap:un"))
        self.assertIn("chap-un.html", render(root, "demarrer.qmd", "html"))

    def test_a_draft_is_for_the_teachers_only(self):
        draft = ENTRY.replace("published", "draft")
        root, yml = self.built(entry=draft)
        self.assertNotIn("demarrer", yml)
        self.assertFalse((root / "render/demarrer.qmd").exists())
        _, yml = self.built("dev", entry=draft)
        self.assertIn("    - demarrer.qmd\n", yml)

    def test_what_is_refused(self):
        self.refused("[[page]] aide/demarrer.qmd: unknown key 'solutions'",
                     entry=ENTRY + 'solutions = "draft"\n')
        self.refused("aide/demarrer.qmd: status 'publie' is not",
                     entry=ENTRY.replace("published", "publie"))
        self.refused("no file content/aide/rien.qmd",
                     entry=ENTRY.replace("demarrer", "rien"))
        self.refused("aide/demarrer.qmd: the first line is not its title", text="Du texte.\n")

    def test_the_name_of_another_page_is_refused(self):
        self.refused("the site already has a page slides.html",
                     entry=ENTRY.replace("demarrer", "slides"), name="aide/slides.qmd")

    def test_a_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            content = Path(tmp) / "content"
            content.mkdir()
            (content / "aide.qmd").write_text("# Aide {#a}\n\nTexte.\n")
            structure = {"page": [{"file": "aide.qmd", "status": "published", "short": "A"}]}

            def page():
                return free_pages.load(Path(tmp), structure, "public", "en", "fr")[0]
            self.assertEqual((page().title, page().menu, page().untranslated), ("Aide", "A", True))
            (content / "aide.en.qmd").write_text("# Help\n\nText.\n")
            self.assertEqual((page().title, page().menu, page().untranslated),
                             ("Help", "Help", False))


if __name__ == "__main__":
    unittest.main()
