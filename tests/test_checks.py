"""out/internal/checks.json (docs/checks.md): what ./build test writes for a program.

./build test runs for real, as a user runs it, in copies of the host repository.
tests/contract/checks.json is a committed example with every field; after a change of the format
on purpose: cd tools && OCOTS_UPDATE=1 python3 -m tests.test_checks, then read its diff and
update docs/checks.md.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path(__file__).parent / "contract/checks.json"
DOC = ROOT / "tools/docs/checks.md"
CHAPTER = "content/1-chap/chap.qmd"
P2 = "\n## Deux {#sec:deux}\n\nUn texte.\n\n::: {#def:p}\nP.\n:::\n\n::: {#prop:q}\nQ.\n:::\n\nUn texte.\n"
EXEMPTED = ("\n<!-- ocots-lint: ignore P5 — quatre remarques indépendantes -->\n\n"
            + "".join(f"::: {{#rem:r{i}}}\nR.\n:::\n\n" for i in range(4)))
UNKNOWN = "\n::: {#rem:perdue}\nVoir le @thm:absent.\n:::\n"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", *args],
                          cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def build_test(files: dict[str, str]) -> tuple[int, str, dict, str]:
    """./build test in a copy of the host, with this text ADDED to its files: its status, its
    output, the file that it writes, and the commit."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "host"
        shutil.copytree(ROOT, root, symlinks=True,
                        ignore=shutil.ignore_patterns("out", "__pycache__", ".git"))
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text((path.read_text() if path.exists() else "") + text)
        git(root, "init", "-q")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "x", "--no-verify")
        # an older file: it must not survive
        (root / "out/internal").mkdir(parents=True)
        (root / "out/internal/checks.json").write_text("old")
        r = subprocess.run([sys.executable, "tools/build.py", "test"], cwd=root, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        written = (root / "out/internal/checks.json").read_text()
        assert tmp not in written, "a folder of this machine"
        return r.returncode, r.stdout, json.loads(written), git(root, "rev-parse", "HEAD")


CASES = {
    "plain": {},
    "p2": {CHAPTER: P2},
    "unknown": {CHAPTER: P2 + EXEMPTED + UNKNOWN},
    "refused": {"content/prive/Camille-Exemple.md": "x\n"},
    "toml": {"build.toml": "\n[other]\n"},
    "structure": {"content/structure.toml": "\n[[section\n"},
}


def paths(value, prefix: str = "") -> set[str]:
    """The fields of a value: `checks[].name`."""
    out: set[str] = set()
    if isinstance(value, dict):
        for key, x in value.items():
            path = f"{prefix}.{key}" if prefix else key
            out |= {path} | paths(x, path)
    elif isinstance(value, list):
        for x in value:
            out |= paths(x, prefix + "[]")
    return out


class TestChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {k: v for k, v in CASES.items() if k != "toml"}
        with ThreadPoolExecutor(3) as pool:
            cls.runs = dict(zip(cases, pool.map(build_test, cases.values())))

    def check(self, case, name):
        return next(c for c in self.runs[case][2]["checks"] if c["name"] == name)

    def test_a_text_without_fault(self):
        status, output, data, commit = self.runs["plain"]
        self.assertEqual(status, 0, output)
        self.assertEqual((data["format"], data["commit"], data["modified"]), (1, commit, False))
        self.assertEqual(self.check("plain", "boxes-in-a-row"),
                         {"name": "boxes-in-a-row", "rule": "P2", "status": "ran", "findings": []})
        # off, told apart from a check that found nothing
        julia = self.check("plain", "julia-tests")
        self.assertEqual((julia["status"], julia["reason"]), ("skipped", "off in build.toml"))
        # a build that went to its end leaves no check behind
        self.assertNotIn("an earlier check stopped the build",
                         [c.get("reason") for c in data["checks"]])

    def test_the_rule_and_the_place_of_a_planted_fault(self):
        status, output, data, _ = self.runs["p2"]
        self.assertEqual(status, 0, output)
        found = [(c["rule"], f["label"], f["file"], f["level"]) for c in data["checks"]
                 if c["rule"] for f in c["findings"]]
        self.assertEqual(found, [("P2", "prop:q", CHAPTER, "warning")])
        # the sentence of the file is the one of the terminal
        self.assertIn(self.check("p2", "boxes-in-a-row")["findings"][0]["message"], output)

    def test_an_unknown_reference_stops_the_build(self):
        status, _, data, _ = self.runs["unknown"]
        self.assertEqual(status, 1)
        references = self.check("unknown", "references")
        self.assertEqual((references["rule"], references["status"],
                          references["findings"][0]["label"]), ("C5", "failed", "rem:perdue"))
        self.assertEqual(self.check("unknown", "pages")["status"], "skipped")
        self.assertEqual(self.check("unknown", "remarks-in-a-row")["ignored"],
                         [{"file": CHAPTER, "reason": "quatre remarques indépendantes"}])

    def test_a_refused_file_is_counted_and_not_named(self):
        status, output, data, _ = self.runs["refused"]
        self.assertEqual(status, 1)
        self.assertIn("Camille", output)
        self.assertNotIn("Camille", json.dumps(data))
        refused = self.check("refused", "personal-data")
        self.assertEqual(refused["status"], "failed")
        self.assertIn("1 file(s) refused", refused["findings"][0]["message"])
        self.assertEqual(self.check("refused", "references")["status"], "skipped")

    def test_a_text_that_cannot_be_read(self):
        sources = self.check("structure", "sources")
        self.assertEqual(sources["status"], "failed")
        self.assertIn("structure.toml", sources["findings"][0]["message"])

    def test_no_older_file_when_the_settings_stop_the_build(self):
        with self.assertRaises(FileNotFoundError):
            build_test(CASES["toml"])

    def test_the_example(self):
        self.maxDiff = None
        data = self.runs["unknown"][2] | {"engine": "v0.35.0", "commit": "0" * 40}
        if os.environ.get("OCOTS_UPDATE"):
            EXAMPLE.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        self.assertEqual(data, json.loads(EXAMPLE.read_text()))

    def test_every_field_is_documented(self):
        rows = re.findall(r"^\| `([^`]+)` \|", DOC.read_text(), re.MULTILINE)
        self.assertEqual(paths(json.loads(EXAMPLE.read_text())), set(rows))


if __name__ == "__main__":
    unittest.main()
