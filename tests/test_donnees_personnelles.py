"""Tests of the check of personal data: made-up data, written here."""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import donnees_personnelles  # noqa: E402
from donnees_personnelles import faults_of  # noqa: E402

CONFIG = {"domaines": ["example.org"], "autorises": ["data/exemple.csv"]}
LIST = "nom,prenom,note\nDupont,Jean,12\n"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


def check(path, text="", **where):
    return faults_of(path, text if isinstance(text, bytes) else text.encode(), CONFIG, **where)


class TestPaths(unittest.TestCase):
    def test_folders_of_the_year(self):
        for path in ["prive/a.md", "exams/2026/notes/s1.txt", "td/Emargement/x.pdf",
                     "rendus/tp1/Nom_tp1.jl"]:
            self.assertTrue(check(path), path)

    def test_spreadsheets(self):
        for path in ["exams/2026-2027/session1/notes.csv", "x.xlsx", "x.ods", "x.tsv"]:
            self.assertTrue(check(path), path)

    def test_accepted_paths(self):
        self.assertEqual(check("data/exemple.csv", LIST), [])
        self.assertEqual(check("data/exemple.csv", PNG), [])

    def test_ordinary_content(self):
        self.assertEqual(check("content/1-suites/suites.qmd",
                               "La note de bas de page cite le nom d'un théorème."), [])


class TestComputedData(unittest.TestCase):
    """data/<name>.csv, with the script that computes it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        experiments = Path(tmp.name) / "code/experiments"
        experiments.mkdir(parents=True)
        (experiments / "gradient.jl").write_text("# writes data/gradient.csv\n")
        p = mock.patch.object(donnees_personnelles, "ROOT", Path(tmp.name))
        p.start()
        self.addCleanup(p.stop)

    NUMBERS = "k,norm,bound\n0,1.5,NaN\n1,2e-3,\n"

    def test_accepted(self):
        self.assertEqual(check("data/gradient.csv", self.NUMBERS), [])
        self.assertEqual(check("render/generated/data/gradient.csv", self.NUMBERS, in_git=False), [])

    def test_refused(self):
        for path, text in [("data/other.csv", self.NUMBERS),       # no script
                           ("gradient.csv", self.NUMBERS),         # elsewhere
                           ("td/data/gradient.csv", self.NUMBERS),
                           ("data/gradient.xlsx", self.NUMBERS),
                           ("data/gradient.csv", ""),
                           ("data/gradient.csv", "a,b\nDupont,12\n"),  # not only numbers
                           ("data/gradient.csv", "n,x,y\n21000001,12,3\n")]:  # student numbers
            with self.subTest(path=path, text=text):
                self.assertTrue(check(path, text))


class TestContents(unittest.TestCase):
    def test_header_of_a_list(self):
        self.assertTrue(check("a.md", "| Nom | Prénom | Groupe |\n|---|---|---|\n"))
        self.assertTrue(check("a.txt", "NOM;PRENOM;NOTE\n"))
        self.assertTrue(check("a.txt", "nom,note_examen,groupe\n"))
        self.assertTrue(check("a.csv.txt", "numero_etudiant,nom,prenom,email,note_td\n"))

    def test_a_list_under_any_name(self):
        for path in ["a.dat", "a", "a.pdf", "a.png", "a.log", "a.csv.bak"]:
            self.assertTrue(check(path, LIST), path)

    def test_a_list_in_the_encodings_of_spreadsheets(self):
        for encoding in ("utf-8-sig", "utf-16", "cp1252"):
            faults = check("a.dat", "Nom;Prénom;Note\n".encode(encoding))
            self.assertEqual(faults, ["line 1: header of a list of names"], encoding)

    def test_a_sentence_that_describes_the_rule(self):
        self.assertEqual(check("a.md", "- en-tête nom/prénom ou nom/note, adresse, numéro\n"), [])

    def test_addresses(self):
        self.assertTrue(check("a.md", "Écrire à jean.dupont@etu.univ.fr"))
        self.assertEqual(check("a.md", "Écrire à enseignant@example.org"), [])
        self.assertEqual(check("a.yml", "uses: ocourses/agents/x.yml@v0.6.0"), [])

    def test_no_address_in_the_message(self):
        faults = check("a.md", "jean.dupont@etu.univ.fr")
        self.assertNotIn("jean.dupont", " ".join(faults))

    def test_student_number_in_a_table(self):
        self.assertTrue(check("a.txt", "21000001;X;Y\n"))
        self.assertEqual(check("a.md", "En 21000001 cas sur cent."), [])

    def test_the_size_of_a_package_is_not_a_student_number(self):
        self.assertEqual(check("uv.lock", '{ url = "x", hash = "y", size = 29334381, z = 1 }'), [])


class TestNotText(unittest.TestCase):
    CONTENTS = {"a.png": PNG, "a.pdf": b"%PDF-1.7\n1 0 obj\n", "a.zip": b"PK\x03\x04",
                "a.md": b"a\x00b", "a": "nom;prenom".encode("utf-16-le")}

    def test_refused_in_git(self):
        for path, data in self.CONTENTS.items():
            self.assertEqual(check(path, data), [donnees_personnelles.UNREADABLE], path)

    def test_accepted_in_what_is_published(self):
        for path, data in self.CONTENTS.items():
            self.assertEqual(check(path, data, in_git=False), [], path)

    def test_a_control_character_does_not_hide_a_text(self):
        self.assertTrue(check("a.html", b"\x01 jean@etu.univ.fr", in_git=False))

    def test_the_libraries_of_quarto_name_their_authors(self):
        script = "// jean@univ.fr"
        self.assertEqual(check("out/site/site_libs/a.js", script, in_git=False), [])
        self.assertTrue(check("out/site/site_libs/a.html", script, in_git=False))
        self.assertTrue(check("out/site/a.js", script, in_git=False))
        self.assertTrue(check("site_libs/a.js", script))


class TestCommand(unittest.TestCase):
    """The command, in a repository made for the test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # run by a hook, the tests would have the repository of the hook
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for patch in (mock.patch.object(donnees_personnelles, "ROOT", self.root),
                      mock.patch.object(donnees_personnelles, "CONFIG", self.root / "none"),
                      mock.patch.dict(os.environ, clean, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.org",
                               "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout.strip()

    def add(self, name, content):
        data = content if isinstance(content, bytes) else content.encode()
        (self.root / name).write_bytes(data)
        self.git("add", "-f", name)

    def run_check(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = donnees_personnelles.main(list(argv))
        return status, out.getvalue()

    def test_both_ways_refuse_the_same_files(self):
        self.add("sound é.md", "Bonjour.")
        for way in ([], ["--staged"]):
            self.assertEqual(self.run_check(*way)[0], 0, way)
        for name, content in {"list.dat": LIST, "list": LIST, "a.png": PNG}.items():
            self.add(name, content)
            for way in ([], ["--staged"]):
                status, said = self.run_check(*way)
                self.assertEqual(status, 1, (name, way))
                self.assertIn(name, said)
            self.git("rm", "-q", "--cached", name)

    def test_what_is_staged_is_read_and_not_the_working_copy(self):
        self.add("a.md", LIST)
        (self.root / "a.md").write_text("Bonjour.")
        self.assertEqual(self.run_check("--staged")[0], 1)

    def test_a_tracked_file_without_working_copy(self):
        self.add("a.md", LIST)
        (self.root / "a.md").unlink()
        self.assertEqual(self.run_check()[0], 1)

    def test_a_deletion_is_accepted(self):
        self.add("a.csv", LIST)
        self.git("commit", "-q", "-m", "one")
        self.git("rm", "-q", "a.csv")
        self.assertEqual(self.run_check("--staged")[0], 0)

    def test_a_link_that_becomes_a_file(self):
        (self.root / "a").symlink_to("b")
        self.git("add", "a")
        self.git("commit", "-q", "-m", "one")
        (self.root / "a").unlink()
        self.add("a", LIST)
        self.assertEqual(self.run_check("--staged")[0], 1)

    def test_a_link_is_not_followed(self):
        with tempfile.TemporaryDirectory() as outside:
            (Path(outside) / "list").write_text(LIST)
            (self.root / "a").symlink_to(Path(outside) / "list")
            self.git("add", "a")
            self.assertEqual(self.run_check()[0], 0)

    def test_the_pin_of_a_submodule_is_accepted(self):
        self.git("commit", "-q", "--allow-empty", "-m", "one")
        commit = self.git("rev-parse", "HEAD")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{commit},tools")
        for way in ([], ["--staged"]):
            self.assertEqual(self.run_check(*way)[0], 0, way)

    def test_a_content_that_git_cannot_read_is_refused(self):
        self.add("a.md", "Bonjour.")
        blob = self.git("rev-parse", ":a.md")
        (self.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
        status, said = self.run_check("--staged")
        self.assertEqual(status, 1)
        self.assertIn("nothing could be checked", said)

    def test_outside_git_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(donnees_personnelles, "ROOT", Path(tmp)):
            self.assertEqual(self.run_check()[0], 1)

    def test_what_is_published_says_what_was_not_read(self):
        (self.root / "a.pdf").write_bytes(b"%PDF-1.7\n")
        (self.root / "a.html").write_text("Bonjour.")
        status, said = self.run_check(str(self.root / "a.pdf"), str(self.root / "a.html"))
        self.assertEqual(status, 0)
        self.assertIn("1 file(s) not read", said)


if __name__ == "__main__":
    unittest.main()
