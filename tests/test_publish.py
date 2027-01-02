"""Tests de tools/publish.py : les vérifications de l'arbre publié (check_tree), sur le cours
d'essai (tools/tests/course) assemblé dans son édition publique, et l'environnement de Binder.

Lancés par ./build test (l'assemblage appelle `quarto pandoc`).
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish  # noqa: E402
from publish import assembly_dir, binder_project, check_tree  # noqa: E402

from tests.test_filtre import assemble  # noqa: E402

SOLUTION = ('<div class="ocots-proof-wrap" data-solution-of="{}"><details class="ocots-fold '
            'ocots-proof ocots-solution"><summary>Corrigé</summary></details></div>')


class TestCheckTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def setUp(self):
        self.tree = Path(tempfile.mkdtemp(prefix="ocots-publication-"))
        (self.tree / "pdf").mkdir()
        (self.tree / "site").mkdir()
        (self.tree / "pdf/poly.pdf").write_bytes(b"%PDF")
        (self.tree / "pdf/td-1-enonce.pdf").write_bytes(b"%PDF")
        # le corrigé de l'exercice du chapitre est publié (solutions par défaut)
        (self.tree / "site/chap-un.html").write_text(SOLUTION.format("exo:premier"))
        (self.tree / "site/td-1.html").write_text("<p>Le TD, sans corrigé.</p>")

    def tearDown(self):
        shutil.rmtree(self.tree, ignore_errors=True)

    def check(self):
        return "\n".join(check_tree(self.tree, self.root))

    def test_l_assemblage_public_de_la_langue_du_cours(self):
        self.assertEqual(assembly_dir(self.root),
                         self.root / "out/internal/assembly/public/fr")

    def test_un_arbre_propre(self):
        self.assertEqual(self.check(), "")

    def test_une_source(self):
        (self.tree / "site/chap-un.qmd").write_text("# source")
        self.assertIn("site/chap-un.qmd : une source .qmd", self.check())

    def test_un_dossier_du_depot_prive(self):
        (self.tree / "content").mkdir()
        (self.tree / "content/notes.md").write_text("x")
        self.assertIn("content/notes.md : un dossier du dépôt privé", self.check())

    def test_un_pdf_corrige_non_publie(self):
        (self.tree / "pdf/td-1-corrige.pdf").write_bytes(b"%PDF")
        self.assertIn("pdf/td-1-corrige.pdf : un corrigé non publié", self.check())

    def test_un_corrige_dans_la_page_du_td(self):
        # le TD garde ses corrigés pour les enseignants (solutions = "draft")
        (self.tree / "site/td-1.html").write_text(SOLUTION.format("exo:premier"))
        self.assertIn("site/td-1.html : corrigé non publié dans le site (exo:premier)",
                      self.check())

    def test_un_corrige_sans_son_exercice(self):
        (self.tree / "site/td-1.html").write_text('<div class="ocots-solution">?</div>')
        self.assertIn("(exercice inconnu)", self.check())

    def test_a_script_that_looks_for_solutions(self):
        # the script of the pages (render/ocots-style/assets/chrome.html) names the attribute
        script = ("<script>page.querySelectorAll('[data-solution-of=\"' + CSS.escape(el.id) + "
                  "'\"] [class=\"ocots-solution\"]')</script>")
        page = self.tree / "site/td-1.html"
        page.write_text(script + "<p>Le TD, sans corrigé.</p>")
        self.assertEqual(self.check(), "")
        # and it does not hide the solution that follows it
        page.write_text(script + SOLUTION.format("exo:premier"))
        self.assertIn("site/td-1.html : corrigé non publié dans le site (exo:premier)",
                      self.check())
        page.write_text(script + '<div class="ocots-solution">?</div>')
        self.assertIn("(exercice inconnu)", self.check())

    def test_a_solution_in_a_comment(self):
        # not displayed, but in the source of the page
        (self.tree / "site/td-1.html").write_text(f"<!-- {SOLUTION.format('exo:premier')} -->")
        self.assertIn("site/td-1.html : corrigé non publié dans le site (exo:premier)",
                      self.check())

    def notebook(self, **metadata) -> str:
        return json.dumps({"cells": [{"cell_type": "code", "source": ["print('/Users/you/x')"],
                                      "metadata": {}}], "metadata": metadata})

    def test_a_notebook_without_a_path_of_the_machine(self):
        # a path in the text of a cell is the course, not the machine that built it
        (self.tree / "tp/tp-1").mkdir(parents=True)
        kernel = {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"}
        (self.tree / "tp/tp-1/tp-1.ipynb").write_text(self.notebook(kernelspec=kernel))
        self.assertEqual(self.check(), "")

    def test_a_notebook_with_a_path_of_a_home_folder(self):
        (self.tree / "tp/tp-1").mkdir(parents=True)
        for path in ("/Users/someone/Library/Jupyter/kernels/python3",
                     "/home/someone/.local/share/jupyter/kernels/python3",
                     "C:\\Users\\someone\\AppData\\Roaming\\jupyter\\kernels\\python3"):
            with self.subTest(path):
                (self.tree / "tp/tp-1/tp-1.ipynb").write_text(
                    self.notebook(kernelspec={"name": "python3", "path": path}))
                found = self.check()
                self.assertIn("tp/tp-1/tp-1.ipynb", found)
                self.assertIn("path of a home folder", found)

    def test_a_path_of_a_home_folder_in_the_metadata_of_a_cell(self):
        (self.tree / "tp").mkdir()
        cell = {"cell_type": "code", "source": [], "metadata": {"path": "/Users/someone/x"}}
        (self.tree / "tp/tp-1.ipynb").write_text(json.dumps({"cells": [cell], "metadata": {}}))
        self.assertIn("tp/tp-1.ipynb", self.check())

    def test_a_notebook_in_an_archive(self):
        (self.tree / "site/tp-1.zip").parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(self.tree / "site/tp-1.zip", "w") as z:
            z.writestr("tp-1/tp-1.ipynb", self.notebook(kernelspec={"path": "/home/someone/k"}))
            z.writestr("tp-1/data.txt", "/home/someone/k")
        found = self.check()
        self.assertIn("site/tp-1.zip", found)
        self.assertIn("tp-1/tp-1.ipynb", found)
        self.assertNotIn("data.txt", found)

    def test_une_donnee_personnelle(self):
        (self.tree / "site/liste.csv").write_text("nom,prenom,note\nDupont,Jean,12\n")
        self.assertIn("données personnelles", self.check())


class TestBuildTree(unittest.TestCase):
    def test_les_artefacts_sont_lus_par_langue_et_convertis(self):
        """out/<langue>/{pdf,tp} devient l'arbre public : langue du cours à la racine,
        traductions dans pdf/<code>/ et tp/<code>/."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            out, site, tree = tmp / "out", tmp / "site", tmp / "publication"
            docs = [{"name": "poly", "view": "poly", "files": []},
                    {"name": "tp-1-notebook", "view": "notebook", "format": "ipynb",
                     "files": [], "folder": "content/tp/tp1", "notebook": "tp-1"}]
            for code in ("fr", "en"):
                (out / code / "pdf").mkdir(parents=True)
                (out / code / "pdf/poly.pdf").write_bytes(b"%PDF" + code.encode())
                tp = out / code / "tp/tp-1"
                tp.mkdir(parents=True)
                (tp / "tp-1.ipynb").write_text(json.dumps(
                    {"cells": [], "metadata": {}, "course": code}))
                (tp / "Project.toml").write_text("[deps]\n")
            site.mkdir()
            (site / "index.html").write_text("fr")
            (site / "en").mkdir()
            (site / "en/index.html").write_text("en")
            meta = {"language": "fr", "translations": ["en"], "title": "Essai"}
            numberings = {code: {"entries": {}, "bricks": {}} for code in ("fr", "en")}
            with (mock.patch.object(publish, "OUT", out),
                  mock.patch.object(publish, "SITE", site),
                  mock.patch.object(publish, "metadata", return_value=meta),
                  mock.patch.object(publish, "documents", return_value=docs),
                  mock.patch.object(publish, "numberings", return_value=numberings),
                  mock.patch.object(publish, "status", return_value=None)):
                built = publish.build_tree(tree)
            self.assertEqual((built / "pdf/poly.pdf").read_bytes(), b"%PDFfr")
            self.assertEqual((built / "pdf/en/poly.pdf").read_bytes(), b"%PDFen")
            for path, code in (("tp/tp-1/tp-1.ipynb", "fr"), ("tp/en/tp-1/tp-1.ipynb", "en")):
                self.assertEqual(json.loads((built / path).read_text())["course"], code)
            # what lets a reader redo the work, in each language (reproduce.py)
            self.assertTrue((built / "REPRODUCE.md").exists())
            self.assertTrue((built / "REPRODUCE.en.md").exists())
            readme = (built / "README.md").read_text()
            self.assertIn("(REPRODUCE.md)", readme)
            self.assertIn("ne peut pas y être fusionnée telle quelle", readme)
            self.assertEqual((built / "LICENSE.md").read_bytes(), publish.LICENSE.read_bytes())
            self.assertTrue((built / "site/index.html").exists())
            self.assertTrue((built / "site/en/index.html").exists())


class TestMain(unittest.TestCase):
    """out/publication/ holds a tree that passed the checks, or nothing: what sends it
    (ocots/publish-tool) takes the whole folder."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="ocots-publication-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        out = self.root / "out"
        self.tree, self.unverified = out / "publication", out / "publication-unverified"
        for folder in (self.tree, self.unverified):  # those of an earlier run
            folder.mkdir(parents=True)
            (folder / "old.txt").write_text("old")
        (self.root / "status.json").write_text("{}")
        self.built = subprocess.CompletedProcess([], 0, "", "")
        for name, value in (("ROOT", self.root), ("TREE", self.tree),
                            ("UNVERIFIED", self.unverified)):
            self.patch(name, value)
        self.patch("assembly_dir", mock.Mock(return_value=self.root))
        self.patch("build_tree", self.build_tree)
        self.run_build = mock.patch.object(publish.subprocess, "run",
                                           side_effect=lambda *a, **k: self.built)
        self.run_build.start()
        self.addCleanup(self.run_build.stop)

    def patch(self, name, value):
        p = mock.patch.object(publish, name, value)
        p.start()
        self.addCleanup(p.stop)

    def build_tree(self, tree):
        self.assertFalse(self.tree.exists())  # erased before anything else
        tree.mkdir(parents=True)
        (tree / "new.txt").write_text("new")
        return tree

    def main(self, *argv, errors=()):
        out, err = io.StringIO(), io.StringIO()
        with (mock.patch.object(publish, "check_tree", return_value=list(errors)),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            code = publish.main(list(argv))
        self.output = out.getvalue() + err.getvalue()
        return code

    def files(self, folder):
        return sorted(f.name for f in folder.iterdir()) if folder.exists() else None

    def test_a_verified_tree_takes_its_place(self):
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.files(self.tree), ["new.txt"])
        self.assertIsNone(self.files(self.unverified))

    def test_a_refused_tree_stays_aside(self):
        self.assertEqual(self.main(errors=["a solution"]), 1)
        self.assertIsNone(self.files(self.tree))
        self.assertEqual(self.files(self.unverified), ["new.txt"])
        self.assertIn("a solution", self.output)
        self.assertIn("out/publication-unverified", self.output)

    def test_a_failed_build_leaves_no_tree(self):
        self.built = subprocess.CompletedProcess([], 1, "", "broken")
        self.assertEqual(self.main(), 1)
        self.assertIsNone(self.files(self.tree))
        self.assertIsNone(self.files(self.unverified))

    def test_an_interrupted_check_leaves_no_tree(self):
        with (mock.patch.object(publish, "check_tree", side_effect=KeyboardInterrupt),
              self.assertRaises(KeyboardInterrupt)):
            publish.main([])
        self.assertIsNone(self.files(self.tree))

    def test_dry_run_is_still_accepted(self):
        self.assertEqual(self.main("--dry-run"), 0)
        self.assertEqual(self.files(self.tree), ["new.txt"])

    def test_it_sends_nothing(self):
        for option in ("--to", "--branch"):
            with self.assertRaises(SystemExit):
                self.main(option, str(self.root))
            self.assertEqual(self.files(self.tree), ["old.txt"])


class TestBinder(unittest.TestCase):
    def test_les_paquets_des_tp_et_ijulia(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, deps in (("tp-1", 'Plots = "91a5bcdd"'), ("tp-2", 'Optim = "429524aa"')):
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "Project.toml").write_text(
                    f'[deps]\n{deps}\n\n[compat]\njulia = "1.10"\n')
            text = binder_project([Path(tmp) / "tp-1", Path(tmp) / "tp-2"])
        self.assertIn('IJulia = "7073ff75-c697-5162-941a-fcdaad2a7d2a"', text)
        self.assertLess(text.index("IJulia"), text.index("Optim"))  # dans l'ordre
        self.assertIn('Plots = "91a5bcdd"', text)
        self.assertIn('julia = "1.10"', text)

    def test_un_tp_python_est_ignore_du_projet_julia(self):
        # #47 : un TP peut n'avoir que Python : pas de Project.toml dans son dossier
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("tp-1-julia", "tp-1-python"):
                (Path(tmp) / name).mkdir()
            (Path(tmp) / "tp-1-julia" / "Project.toml").write_text(
                '[deps]\nPlots = "91a5bcdd"\n')
            text = binder_project([Path(tmp) / "tp-1-julia", Path(tmp) / "tp-1-python"])
        self.assertIn('Plots = "91a5bcdd"', text)

    def test_les_requirements_python_fusionnes_pour_binder(self):
        from publish import binder_requirements
        with tempfile.TemporaryDirectory() as tmp:
            for name, reqs in (("tp-1-python", "numpy\nmatplotlib\n"),
                               ("tp-2-python", "numpy\nscipy\n")):
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "requirements.txt").write_text(reqs)
            text = binder_requirements([Path(tmp) / "tp-1-python", Path(tmp) / "tp-2-python"])
        self.assertEqual(text.splitlines().count("numpy"), 1)  # dédupliqué
        self.assertLess(text.index("matplotlib"), text.index("numpy"))  # dans l'ordre
        self.assertIn("scipy", text)

    def binder(self, **pythons: str | None) -> dict[str, str]:
        """The files of binder/, for practical works in Python with this requires-python
        (None: a requirements.txt alone)."""
        with tempfile.TemporaryDirectory() as tmp:
            tree, tps = Path(tmp) / "tree", []
            tree.mkdir()
            for name, requires in pythons.items():
                folder = Path(tmp) / name
                folder.mkdir()
                (folder / "requirements.txt").write_text("numpy==2.4.6\n")
                if requires:
                    (folder / "pyproject.toml").write_text(
                        f'[project]\nname = "x"\nversion = "0"\nrequires-python = "{requires}"\n')
                tps.append(folder)
            publish.write_binder(tree, tps)
            return {f.name: f.read_text() for f in (tree / "binder").iterdir()}

    def test_binder_takes_the_python_of_the_practical_works(self):
        # regression: without runtime.txt, Binder takes its default Python (3.10), for which the
        # locked packages of a practical work that asks for 3.11 do not exist
        self.assertEqual(self.binder(tp1=">=3.11")["runtime.txt"], "python-3.11\n")

    def test_binder_takes_the_highest_python_asked_for(self):
        files = self.binder(tp1=">=3.9", tp2=">= 3.12.1, <3.15", tp3=">=3.11")
        self.assertEqual(files["runtime.txt"], "python-3.12\n")  # 3.12 > 3.9: not as text

    def test_binder_keeps_its_python_when_none_is_asked_for(self):
        self.assertNotIn("runtime.txt", self.binder(tp1=None))


class TestLicence(unittest.TestCase):
    """LICENSE.md, à la racine, dit les licences des règles communes (rules/RULES.md, section
    Licenses) : contenu CC BY 4.0, code MIT. La vitrine publique en reçoit la copie."""

    def setUp(self):
        self.text = publish.LICENSE.read_text()

    def test_le_contenu_est_sous_cc_by(self):
        self.assertIn("(CC BY 4.0)", self.text)
        self.assertIn("creativecommons.org/licenses/by/4.0/", self.text)

    def test_pas_de_partage_dans_les_memes_conditions(self):
        # regression : la vitrine disait CC BY-SA, que les règles communes ne prévoient pas
        self.assertNotIn("CC BY-SA", self.text)
        self.assertNotIn("by-sa", self.text)

    def test_le_code_reste_sous_mit(self):
        self.assertIn("licence MIT", self.text)
        self.assertIn("Copyright (c)", self.text)  # la notice que la licence MIT demande

    def test_les_fichiers_de_tiers_sont_nommes(self):
        logos = {f.stem for f in (publish.ROOT / "tools/render/assets/langs").glob("*.svg")}
        self.assertTrue(logos)
        for name in logos:
            self.assertIn(name.capitalize(), self.text)


if __name__ == "__main__":
    unittest.main()
