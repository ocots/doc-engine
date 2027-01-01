"""Tests du verrou des paquets d'un TP en Python (#125) : pyproject.toml et uv.lock, ./build lock,
l'environnement fait depuis le verrou, et le requirements.txt de l'archive.

`uv` est remplacé par un faux, en tête du PATH, qui note ses appels ; un seul test lance le
vrai, hors réseau, quand il est installé.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import environments  # noqa: E402
import host  # noqa: E402
import publish  # noqa: E402

FAKE_UV = f"""#!{sys.executable}
import json, os, pathlib, sys
here = pathlib.Path(__file__).parent
args = sys.argv[1:]
with (here / "calls").open("a") as f:
    f.write(json.dumps(args) + "\\n")
folder = pathlib.Path(args[args.index("--project") + 1])
if args[0] == "lock" and "--check" in args:
    sys.exit((folder / "stale").exists())
elif args[0] == "lock":
    (folder / "uv.lock").write_text({'''[[package]]
name = "jupyter"
[[package]]
name = "ipykernel"
'''!r})
elif args[0] == "sync":
    (pathlib.Path(os.environ["UV_PROJECT_ENVIRONMENT"]) / "bin").mkdir(parents=True)
elif args[0] == "export":
    print("numpy==2.1.0")
"""


class Verrou(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / "content/tp/tp1"
        self.folder.mkdir(parents=True)
        (self.folder / "pyproject.toml").write_text('[project]\nname = "tp1"\nversion = "0"\n')
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.uv = self.bin / "uv"
        self.uv.write_text(FAKE_UV)
        self.uv.chmod(0o755)
        self.store = self.root / "store"
        for p in (mock.patch.object(host, "ROOT", self.root),
                  mock.patch.object(environments, "PYTHON_STORE", self.store),
                  mock.patch.object(environments, "_checked_locks", set()),
                  mock.patch.dict(os.environ, {"PATH": str(self.bin)}),
                  mock.patch.dict(host.ENV, {"PATH": str(self.bin)})):
            p.start()
            self.addCleanup(p.stop)

    def calls(self, command: str) -> list[list[str]]:
        log = self.bin / "calls"
        lines = log.read_text().splitlines() if log.exists() else []
        return [c for c in map(json.loads, lines) if c[0] == command]

    def build(self, *args: str) -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = build.main(list(args))
        return code, err.getvalue()

    def refused(self) -> str:
        with contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(host.BuildError) as e:
            environments.python_env(self.folder)
        return str(e.exception)


class TestBuildLock(Verrou):
    def test_ecrit_le_verrou(self):
        self.assertEqual(self.build("lock")[0], 0)
        self.assertTrue((self.folder / "uv.lock").exists())
        self.assertNotIn("--upgrade", self.calls("lock")[0])

    def test_upgrade_seulement_sur_demande(self):
        self.build("lock", "--upgrade")
        self.assertIn("--upgrade", self.calls("lock")[0])

    def test_sans_pyproject_rien_a_faire(self):
        (self.folder / "pyproject.toml").unlink()
        self.assertEqual(self.build("lock")[0], 0)
        self.assertEqual(self.calls("lock"), [])

    def test_sans_uv_echec_clair(self):
        self.uv.unlink()
        code, err = self.build("lock")
        self.assertEqual(code, 1)
        self.assertIn("uv is not installed", err)


class TestEnvironnement(Verrou):
    def setUp(self):
        super().setUp()
        self.build("lock")

    def test_cree_depuis_le_verrou_puis_reutilise(self):
        python = environments.python_env(self.folder)
        self.assertTrue(python.startswith(str(self.store)))
        self.assertIn("--frozen", self.calls("sync")[0])
        self.assertEqual(environments.python_env(self.folder), python)
        self.assertEqual(len(self.calls("sync")), 1)

    def test_la_cle_suit_le_verrou(self):
        first = environments.python_env(self.folder)
        lock = self.folder / "uv.lock"
        text = lock.read_text()
        lock.write_text(text + '[[package]]\nname = "numpy"\n')
        self.assertNotEqual(environments.python_env(self.folder), first)
        lock.write_text(text)
        self.assertEqual(environments.python_env(self.folder), first)

    def test_un_verrou_perime(self):
        (self.folder / "stale").touch()
        message = self.refused()
        self.assertIn("uv.lock does not follow pyproject.toml", message)
        self.assertIn("./build lock", message)
        self.assertEqual(self.calls("sync"), [])

    def test_pas_de_verrou(self):
        (self.folder / "uv.lock").unlink()
        self.assertIn("no uv.lock: ./build lock", self.refused())

    def test_sans_uv_pas_de_repli(self):
        self.uv.unlink()
        self.assertIn("uv is not installed", self.refused())
        self.assertFalse(self.store.exists())

    def test_sans_jupyter_dans_le_verrou(self):
        (self.folder / "uv.lock").write_text('[[package]]\nname = "ipykernel"\n')
        self.assertIn("has no jupyter", self.refused())

    def test_deux_sources_refusees(self):
        (self.folder / "requirements.txt").write_text("numpy\n")
        self.assertIn("keep pyproject.toml", self.refused())

    def test_un_requirements_seul_reste_accepte(self):
        for name in ("pyproject.toml", "uv.lock"):
            (self.folder / name).unlink()
        (self.folder / "requirements.txt").write_text("numpy\n")
        self.assertFalse(environments.python_locked(self.folder))

    def test_the_kernel_is_the_one_of_the_practical_work(self):
        """A kernel python3 installed for the user must not take the place of the one of the
        environment: Jupyter looks in the folder of the user first, unless told otherwise."""
        env = environments.quarto_env({"folder": "tp/tp1", "proglang": "python"})
        self.assertTrue(env["QUARTO_PYTHON"].startswith(str(self.store)))
        self.assertEqual(env.get("JUPYTER_PREFER_ENV_PATH"), "1")

    def test_only_python_gets_a_new_kernel(self):
        """What it changes with the real Quarto: tests/jupyter/test_kernel.py."""
        self.assertEqual(environments.quarto_options({"folder": "tp/tp1", "proglang": "python"}),
                         ["--no-execute-daemon"])
        self.assertEqual(environments.quarto_options({"folder": "tp/tp1", "proglang": "julia"}), [])
        self.assertEqual(environments.quarto_options(None), [])

    def test_other_documents_keep_the_environment_of_the_user(self):
        self.assertEqual(environments.quarto_env(None), {})
        self.assertEqual(environments.quarto_env({"folder": "tp/tp1", "proglang": "julia"}), {})


class TestArchive(Verrou):
    """./build tp, Quarto remplacé par une copie : le contenu du dossier de chaque langage."""

    def archive(self, proglang: str) -> set[str]:
        for name in ("Project.toml", "Manifest.toml", "data.txt", "tp1.qmd"):
            (self.folder / name).write_text("x")
        (self.folder / ".venv/bin").mkdir(parents=True)
        (self.folder / ".venv/bin/python").write_text("x")
        name = f"tp-1-{proglang}"
        render = self.root / "render"
        doc = {"name": f"{name}-notebook", "format": "ipynb", "notebook": name,
               "folder": "tp/tp1", "proglang": proglang}

        def quarto(cmd, **kw):
            (render / build.SCRATCH).mkdir(parents=True, exist_ok=True)
            (render / build.SCRATCH / f"{name}.ipynb").write_text('{"cells": []}')
        (self.root / "content/macros.tex").write_text("")
        with (mock.patch.object(host, "RENDER", render),
              mock.patch.object(build, "part"), mock.patch.object(build, "assemble"),
              mock.patch.object(environments, "quarto_julia"),
              mock.patch.object(environments, "quarto_env", return_value={}),
              mock.patch.object(host, "documents", return_value=[doc]),
              mock.patch.object(host, "tp_dir", return_value=self.root / "out"),
              mock.patch.object(host, "run", quarto),
              contextlib.redirect_stdout(io.StringIO())):
            build.build_tp()
        self.out = self.root / "out" / name
        return {f.relative_to(self.out).as_posix() for f in self.out.rglob("*") if f.is_file()}

    def test_python_a_le_verrou_et_un_requirements_genere(self):
        self.build("lock")
        self.assertEqual(self.archive("python"), {
            "tp-1-python.ipynb", "pyproject.toml", "uv.lock", "requirements.txt", "data.txt"})
        text = (self.out / "requirements.txt").read_text()
        self.assertIn("numpy==2.1.0\n", text)
        self.assertIn("Généré depuis uv.lock", text)
        self.assertIn("--no-dev", self.calls("export")[0])

    def test_julia_n_a_aucun_fichier_python(self):
        self.build("lock")
        self.assertEqual(self.archive("julia"),
                         {"tp-1-julia.ipynb", "Project.toml", "Manifest.toml", "data.txt"})


class TestBinder(unittest.TestCase):
    def merge(self, *files: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            folders = []
            for i, text in enumerate(files, 1):
                folders.append(Path(tmp) / f"tp-{i}")
                folders[-1].mkdir()
                (folders[-1] / "requirements.txt").write_text(text)
            return publish.binder_requirements(folders)

    def test_deux_versions_d_un_paquet_sont_refusees(self):
        with self.assertRaises(publish.PublishError) as e:
            self.merge("numpy==2.1.0\n", "NumPy==2.2.0\n")
        for word in ("2.1.0 (tp-1)", "2.2.0 (tp-2)"):
            self.assertIn(word, str(e.exception))

    def test_la_meme_version_et_les_conditions(self):
        text = ("numpy==2.1.0 ; python_version < '3.12'\n"
                "numpy==2.2.0 ; python_version >= '3.12'\n")
        self.assertEqual(len(self.merge(text, text).splitlines()), 2)


@unittest.skipUnless(shutil.which("uv"), "uv is not installed")
class TestVraiUv(unittest.TestCase):
    """Ce que build.py attend de uv : --check refuse un verrou qui ne suit pas pyproject.toml.
    Sans paquet à résoudre, uv n'a pas besoin du réseau."""

    def test_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "pyproject.toml"
            text = '[project]\nname = "x"\nversion = "0"\nrequires-python = ">=3.11"\n'
            project.write_text(text)

            def lock(*args):
                return subprocess.run(["uv", "lock", "--offline", "-q", "--project", tmp, *args],
                                      capture_output=True, check=False).returncode
            self.assertEqual(lock(), 0)
            self.assertEqual(lock("--check"), 0)
            project.write_text(text.replace("3.11", "3.12"))
            self.assertNotEqual(lock("--check"), 0)


if __name__ == "__main__":
    unittest.main()
