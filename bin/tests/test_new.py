"""Tests of bin/new, with the real example and without the network.

Local repositories stand for those of GitHub: git reads them in place of https://github.com/."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2]
STYLE = "render/ocots-style"
PIECES = ["ocots/latex-template", "ocots/agent-rules", "ocots/publish-tool",
          "ocourses/conventions", "oresearchlab/conventions"]


class TestNew(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        config = cls.root / "gitconfig"
        config.write_text(f'[url "file://{cls.root}/github/"]\n  insteadOf = https://github.com/\n'
                          '[protocol "file"]\n  allow = always\n[init]\n  defaultBranch = main\n'
                          '[user]\n  name = Test\n  email = test@example.org\n')
        cls.env = os.environ | {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
        for name in PIECES:
            # the order of the versions is not that of the letters, nor that of the commits
            cls.publish(name, "v0.10.0", "v0.9.0", "v0.11.0-rc1")
        style = cls.publish("ocots/design-tokens", "v0.1.0", "v0.2.0")
        cls.style = cls.git(style, "rev-parse", "v0.1.0^{commit}")

        engine = cls.root / "github/ocots/doc-engine"
        for folder in ("bin", "example", "kinds"):
            shutil.copytree(ENGINE / folder, engine / folder,
                            ignore=shutil.ignore_patterns("ocots-style", "__pycache__"))
        cls.git(engine, "init", "-q")
        cls.git(engine, "add", ".")
        cls.git(engine, "update-index", "--add", "--cacheinfo",
                f"160000,{cls.style},example/{STYLE}")
        cls.git(engine, "commit", "-qm", "one")
        cls.git(engine, "tag", "v1.0.0")

    def setUp(self):
        self.tmp = self.root / self.id().rsplit(".", maxsplit=1)[1]
        self.tmp.mkdir()
        self.engine = self.tmp / "clone"
        self.git(self.tmp, "clone", "-q", "https://github.com/ocots/doc-engine", "clone")

    @classmethod
    def git(cls, folder, *args):
        return subprocess.run(["git", *args], cwd=folder, env=cls.env, text=True, check=True,
                              capture_output=True).stdout.strip()

    @classmethod
    def publish(cls, name, *versions):
        folder = cls.root / "github" / name
        folder.mkdir(parents=True)
        cls.git(folder, "init", "-q")
        for version in versions:
            cls.git(folder, "commit", "-q", "--allow-empty", "-m", version)
            cls.git(folder, "tag", version)
        return folder

    def new(self, folder, *args):
        return subprocess.run([sys.executable, str(self.engine / "bin/new"), folder, *args],
                              cwd=self.engine, env=self.env, text=True, capture_output=True,
                              check=False)

    def made(self, folder, *args):
        r = self.new(folder, *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return (self.engine / folder).resolve(), r

    def refused(self, why, folder, *args):
        r = self.new(folder, *args)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(why, r.stderr)

    def metadata(self, repo):
        return tomllib.loads((repo / "content/metadata.toml").read_text(encoding="utf-8"))

    def test_course(self):
        repo, r = self.made("../calcul-integral.dev", "--kind", "course")
        self.assertTrue((repo / "content/td").is_dir())
        metadata = self.metadata(repo)
        self.assertEqual(metadata["title"], "Calcul integral")
        self.assertEqual(metadata["repository"], "ocourses/calcul-integral")
        self.assertEqual(metadata["site"], "https://ocourses.github.io/calcul-integral")
        self.assertIn('"../calcul-integral"', (repo / "publication.toml").read_text())
        readme = (repo / "README.md").read_text()
        self.assertTrue(readme.startswith("# Calcul integral\n"))
        self.assertIn("https://github.com/ocourses/calcul-integral.dev\ncd calcul-integral.dev\n",
                      readme)
        self.assertEqual(r.stderr, "")

    def test_nothing_of_the_example_is_left(self):
        for kind in ("course", "document"):
            repo, _ = self.made(f"../{kind}.dev", "--kind", kind)
            for path in self.git(repo, "ls-files").splitlines():
                if (repo / path).is_file():
                    text = (repo / path).read_text(encoding="utf-8")
                    self.assertIsNone(re.search(r"organisation[/.]|\bexemple\.dev|\.\./exemple", text),
                                      path)

    def test_document_with_a_title_and_a_repository(self):
        title = 'Le "temps" : \\alpha, été'
        repo, _ = self.made("../essai", "--kind", "document", "--title", title,
                            "--repository", "quelqu-un/temps")
        self.assertFalse((repo / "content/td").exists())
        metadata = self.metadata(repo)
        self.assertEqual([metadata["title"], metadata["short-title"]], [title, title])
        self.assertEqual(metadata["repository"], "quelqu-un/temps")
        self.assertIn(r'title: "Le \"temps\" : \\alpha, été"',
                      (repo / "render/_quarto.yml").read_text(encoding="utf-8"))
        # the title of the chapter is not that of the document
        self.assertEqual((repo / "content/moyenne/moyenne.qmd").read_bytes(),
                         (ENGINE / "example/content/moyenne/moyenne.qmd").read_bytes())
        self.assertIn("https://github.com/oresearchlab/conventions",
                      (repo / ".gitmodules").read_text())

    def test_submodules(self):
        repo, _ = self.made("../essai.dev", "--kind", "course")
        self.assertIn("https://github.com/ocourses/conventions", (repo / ".gitmodules").read_text())
        for path in ("template", "rules", "publication", "conventions"):
            self.assertEqual(self.git(repo / path, "describe", "--tags"), "v0.10.0", path)
        self.assertEqual(self.git(repo / STYLE, "rev-parse", "HEAD"), self.style)
        self.assertEqual(self.git(repo / "tools", "describe", "--tags"), "v1.0.0")
        # what the first commit will record is what is checked out
        self.assertEqual(self.git(repo, "diff", "--name-only"), "")

    def test_it_stops_before_the_first_commit(self):
        repo, _ = self.made("../essai.dev", "--kind", "course")
        self.assertEqual(self.git(repo, "for-each-ref"), "")
        self.assertEqual(self.git(repo, "ls-files", "--others", "--exclude-standard"), "")
        self.assertEqual(self.git(repo, "config", "core.hooksPath"), ".githooks")
        self.assertTrue(os.access(repo / ".githooks/pre-commit", os.X_OK))
        self.assertTrue(os.access(repo / "build", os.X_OK))

    def test_refused_folder(self):
        folder = self.tmp / "essai.dev"
        folder.mkdir()
        (folder / "mine").write_text("text")
        self.refused("is not an empty folder", str(folder), "--kind", "course")
        self.assertEqual([p.name for p in folder.iterdir()], ["mine"])
        (folder / "mine").unlink()
        self.made(str(folder), "--kind", "course")

    def test_refused_names(self):
        self.refused("needs another name", "../essai", "--kind", "course")
        self.refused("is not a repository of GitHub", "../essai.dev", "--kind", "course",
                     "--repository", "essai")
        self.refused("one line", "../essai.dev", "--kind", "course", "--title", "a\nb")
        self.assertFalse((self.tmp / "essai.dev").exists())
        self.assertFalse((self.tmp / "essai").exists())

    def test_the_commit_of_the_clone(self):
        readme = self.engine / "example/README.md"
        readme.write_text(readme.read_text() + "\nmore\n")
        self.refused("uncommitted changes", "../essai.dev", "--kind", "course")
        self.git(self.engine, "commit", "-qam", "two")
        self.refused("not published", "../essai.dev", "--kind", "course")
        self.assertFalse((self.tmp / "essai.dev").exists())
        # published, but in no branch and without a version: a pull request under test
        self.git(self.engine, "push", "-q", "origin", "HEAD:refs/pull/1/merge")
        self.git(self.engine, "fetch", "-q", "origin", "refs/pull/1/merge:refs/remotes/pull/1/merge")
        repo, r = self.made("../essai.dev", "--kind", "course")
        self.assertIn("not at a published version", r.stderr)
        self.assertEqual(self.git(repo / "tools", "rev-parse", "HEAD"),
                         self.git(self.engine, "rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()
