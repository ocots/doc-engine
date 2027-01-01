"""Which Python runs the cells of a practical work, with the real Quarto and Jupyter.

Heavy: it makes a virtual environment from PyPI, so it is not in `bin/test`; its own job runs it:

    python3 -m unittest tests.jupyter.test_kernel

It is skipped where Quarto is not installed, unless OCOTS_NEED_JUPYTER is set (the CI).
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

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import build  # noqa: E402
import environments  # noqa: E402
import host  # noqa: E402

DOC = {"name": "tp-1-python-notebook", "format": "ipynb", "notebook": "tp-1-python",
       "folder": "tp/tp1", "proglang": "python"}
# the kernel of the user says who it is through its environment
SOURCE = """---
jupyter: python3
output-file: tp-1-python.ipynb
---

```{python}
import os, sys
print(sys.executable, os.environ.get("KERNEL_OF", "the practical work"), sep="|")
```
"""


@unittest.skipUnless(shutil.which("quarto") or os.environ.get("OCOTS_NEED_JUPYTER"),
                     "Quarto is not installed")
class TestKernel(unittest.TestCase):
    """The user has a kernel python3 of their own, which Jupyter prefers on some machines."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name).resolve()
        cls.root = cls.base / "host"
        folder = cls.root / "content/tp/tp1"
        folder.mkdir(parents=True)
        (cls.root / "content/macros.tex").write_text("")
        user = cls.base / "user"
        # Jupyter reads JUPYTER_DATA_DIR as the folder of the user
        for p in (mock.patch.object(host, "ROOT", cls.root),
                  mock.patch.object(environments, "PYTHON_STORE", cls.base / "store"),
                  mock.patch.dict(host.ENV, {"JUPYTER_DATA_DIR": str(user)})):
            p.start()
            cls.addClassCleanup(p.stop)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cls.python = environments.python_env(folder)
        kernel = user / "kernels/python3"
        kernel.mkdir(parents=True)
        (kernel / "kernel.json").write_text(json.dumps({
            "argv": [cls.python, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
            "display_name": "Python 3", "language": "python",
            "env": {"KERNEL_OF": "the user"}}))

    def setUp(self):
        # a folder of its own: Quarto keeps a kernel per file
        self.render = Path(tempfile.mkdtemp(dir=self.base))
        (self.render / "_quarto.yml").write_text(f"project:\n  output-dir: {build.SCRATCH}\n")
        (self.render / f"{DOC['name']}.qmd").write_text(SOURCE)

    def ran_by(self, notebook: Path) -> list[str]:
        cells = json.loads(notebook.read_text())["cells"]
        text = "".join("".join(o.get("text", "")) for c in cells for o in c.get("outputs", []))
        return text.strip().split("|")

    def build_tp(self) -> list[str]:
        out = self.render / "out"
        with (mock.patch.object(host, "RENDER", self.render),
              mock.patch.object(build, "part"), mock.patch.object(build, "assemble"),
              mock.patch.object(environments, "quarto_julia"),
              mock.patch.object(host, "documents", return_value=[DOC]),
              mock.patch.object(host, "tp_dir", return_value=out),
              contextlib.redirect_stdout(io.StringIO())):
            build.build_tp()
        return self.ran_by(out / "tp-1-python/tp-1-python.ipynb")

    def test_the_environment_of_the_practical_work(self):
        self.assertEqual(self.build_tp(), [self.python, "the practical work"])

    def test_a_kernel_kept_from_an_earlier_render(self):
        """Quarto keeps the kernel of a file for a while: one started by hand, which took the
        kernel of the user, must not run the cells of the build."""
        subprocess.run(["quarto", "render", f"{DOC['name']}.qmd", "--to", "ipynb",
                        "--execute-daemon", "60"], cwd=self.render, check=True,
                       capture_output=True,
                       # without the variable, what Jupyter prefers depends on the machine
                       env={**host.ENV, "QUARTO_PYTHON": self.python,
                            "JUPYTER_PREFER_ENV_PATH": "0"})
        before = self.ran_by(self.render / build.SCRATCH / "tp-1-python.ipynb")
        self.assertEqual(before[1], "the user")  # else this test shows nothing
        self.assertEqual(self.build_tp(), [self.python, "the practical work"])


if __name__ == "__main__":
    unittest.main()
