"""Tests of assembler/quarto.py: the pandoc of Quarto without Deno, and a crash of Deno. Quarto is
a fake one, a script in a temporary folder."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from assembler import quarto


class TestPandoc(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name).resolve() / "bin"
        self.quarto = self.program("quarto")

    def program(self, name: str, mode: int = 0o755) -> str:
        file = self.bin / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("#!/bin/sh\n")
        file.chmod(mode)
        return str(file)

    def test_the_one_of_the_machine(self):
        arm = self.program("tools/aarch64/pandoc")
        intel = self.program("tools/x86_64/pandoc")
        self.assertEqual(quarto.find_pandoc(self.quarto, "arm64"), [arm])
        self.assertEqual(quarto.find_pandoc(self.quarto, "x86_64"), [intel])

    def test_through_a_link(self):
        # /usr/local/bin/quarto is a link to the installation
        file = self.program("tools/aarch64/pandoc")
        link = self.bin.parent / "quarto"
        link.symlink_to(self.quarto)
        self.assertEqual(quarto.find_pandoc(str(link), "arm64"), [file])

    def test_another_installation(self):
        self.assertEqual(quarto.find_pandoc(self.quarto, "arm64"), ["quarto", "pandoc"])
        self.program("tools/aarch64/pandoc", 0o644)  # not a program
        self.assertEqual(quarto.find_pandoc(self.quarto, "arm64"), ["quarto", "pandoc"])
        self.assertEqual(quarto.find_pandoc(None, "arm64"), ["quarto", "pandoc"])


class TestAgain(unittest.TestCase):
    def run_script(self, body: str):
        """A command that counts its runs in $1, then does `body` ($n: the run)."""
        with tempfile.TemporaryDirectory() as tmp:
            count = Path(tmp) / "count"
            said: list[str] = []
            script = f'echo x >> "$1"; n=$(grep -c x "$1"); {body}'
            r = quarto.again(lambda: subprocess.run(["sh", "-c", script, "sh", str(count)],
                                                    check=False), said.append)
            return r.returncode, count.read_text().count("x"), said

    def test_a_crash_is_run_again(self):
        for crash in ("exit 139", "kill -SEGV $$"):  # through the script of Quarto, or directly
            with self.subTest(crash):
                code, runs, said = self.run_script(f'[ "$n" -gt 1 ] || {crash}')
                self.assertEqual((code, runs), (0, 2))
                self.assertEqual(said, ["quarto: Deno crashed, run again (2 of 3)"])

    def test_it_does_not_go_on_for_ever(self):
        code, runs, _ = self.run_script("exit 139")
        self.assertEqual((code, runs), (139, 3))

    def test_an_error_is_not_run_again(self):
        self.assertEqual(self.run_script("exit 1"), (1, 1, []))


if __name__ == "__main__":
    unittest.main()
