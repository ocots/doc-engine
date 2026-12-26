"""The live progress of ./build (console.progress), in a real terminal (a pty) and out of one,
with rich and without it."""

import importlib.util
import os
import pty
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
RICH = importlib.util.find_spec("rich") is not None
STEPS = """
    REPORT.part("Public site", "en")
    with REPORT.working("", 3) as update:
        for i, page in enumerate(["index", "chap-a", "td-1"]):
            update(page, i)
            time.sleep(0.25)
    REPORT.result("3 pages refaites", 1)
    REPORT.done([])
"""


def run(code: str, terminal: bool, rich: bool = True, **env) -> str:
    """What a program prints, in a terminal or in a file."""
    program = "\n".join([
        "import sys, time", f"sys.path.insert(0, {str(TOOLS)!r})",
        "" if rich else "sys.modules['rich'] = None", "import build, console, host, report",
        "host.REPORT = REPORT = report.Report('fr')", textwrap.dedent(code)])
    env = {k: v for k, v in os.environ.items()
           if k not in ("NO_COLOR", "CLICOLOR_FORCE", "FORCE_COLOR")} | {
               "TERM": "xterm", "COLUMNS": "80", "LINES": "24"} | env
    if not terminal:
        return subprocess.run([sys.executable, "-c", program], env=env, text=True, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
    master, slave = pty.openpty()
    proc = subprocess.Popen([sys.executable, "-c", program], stdin=subprocess.DEVNULL,
                            stdout=slave, stderr=slave, env=env, close_fds=True)
    os.close(slave)
    out = b""
    while True:
        try:
            data = os.read(master, 4096)
        except OSError:  # Linux: the other side is closed
            break
        if not data:
            break
        out += data
    os.close(master)
    if proc.wait(timeout=10) != 0:
        raise AssertionError(out.decode(errors="replace"))
    return out.decode(errors="replace").replace("\r\n", "\n")


class TestPlain(unittest.TestCase):
    """No line is rewritten out of a terminal, nor without rich."""

    def test_in_a_file(self):
        shown = run(STEPS, terminal=False)
        self.assertNotIn("\x1b", shown)
        self.assertNotIn("chap-a", shown)
        self.assertNotIn("rich", shown)  # no advice in a CI
        self.assertIn("✓ 3 pages refaites", shown)

    def test_a_terminal_without_rich(self):
        shown = run(STEPS, terminal=True, rich=False, NO_COLOR="1")
        self.assertNotIn("\x1b", shown)
        self.assertIn("✓ 3 pages refaites", shown)
        self.assertRegex(shown, r"Pour voir la progression en direct : \S+ -m pip install .*rich\n")

    def test_a_dumb_terminal(self):
        shown = run(STEPS, terminal=True, TERM="dumb")
        self.assertNotIn("\x1b", shown)
        self.assertNotIn("rich", shown)

    def test_a_step_with_a_text_is_announced(self):
        shown = run("with REPORT.working('Lean…'): pass", terminal=False)
        self.assertEqual(shown, "  Lean…\n")

    def test_rich_is_not_read_when_it_is_not_needed(self):
        shown = run("with REPORT.working('x'): pass\nprint('rich' in sys.modules)", terminal=False)
        self.assertIn("False", shown)


@unittest.skipUnless(RICH, "rich is not installed")
class TestLive(unittest.TestCase):
    def test_the_pages_are_followed_then_erased(self):
        shown = run(STEPS, terminal=True)
        for text in ("index", "chap-a", "td-1", "1/3", "2/3"):
            self.assertIn(text, shown)
        self.assertIn("\x1b[2K", shown)      # the line is erased
        self.assertIn("\x1b[?25h", shown)    # the cursor is back
        self.assertNotIn("Pour voir", shown)
        self.assertLess(shown.rindex("td-1"), shown.index("3 pages refaites"))

    def test_the_log_of_a_failure_is_not_cut(self):
        long = "/a/very/long path/" * 12
        shown = run(f"""
            try:
                with REPORT.working("page", 2):
                    host.run([sys.executable, "-c", "print({long!r}); raise SystemExit(1)"])
            except host.BuildError:
                print("stopped")
            """, terminal=True, NO_COLOR="1")
        self.assertIn(long, shown)
        self.assertIn("\x1b[?25h", shown)
        self.assertIn("stopped", shown)


if __name__ == "__main__":
    unittest.main()
