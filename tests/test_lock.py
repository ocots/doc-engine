"""Tests of the lock of a build (lock.py): two processes, a temporary folder."""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import lock  # noqa: E402

# another build: it says that it has the lock, then keeps it until its input closes
OTHER = f"""
import sys
sys.path.insert(0, {str(TOOLS)!r})
import lock
from pathlib import Path
with lock.one_build(Path(sys.argv[1]), "pdf"):
    print("held", flush=True)
    sys.stdin.read()
"""


@unittest.skipIf(lock.fcntl is None, "no lock on Windows")
class TestLock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "internal/build.lock"

    def other(self) -> subprocess.Popen:
        p = subprocess.Popen([sys.executable, "-c", OTHER, str(self.path)], text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline(), "held\n")
        return p

    def test_the_second_build_says_so_and_waits(self):
        other = self.other()
        said = io.StringIO()

        class Said(io.StringIO):
            def write(self, text):  # once it waits, the other build ends
                said.write(text)
                if not other.stdin.closed:
                    other.stdin.close()
                return len(text)
        with contextlib.redirect_stdout(Said()), lock.one_build(self.path, "site", pause=0.01):
            self.assertEqual(other.wait(timeout=10), 0)  # not before its end
        self.assertRegex(said.getvalue(), r"\(\./build pdf, \d\d:\d\d:\d\d\)")
        self.assertEqual(said.getvalue().strip().count("\n"), 0)

    def test_alone_it_says_nothing(self):
        for _ in range(2):  # freed at the end of the first one
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    lock.one_build(self.path, "pdf"):
                pass
            self.assertEqual(out.getvalue(), "")

    def test_a_build_that_fails_or_is_killed_frees_it(self):
        with self.assertRaises(RuntimeError), lock.one_build(self.path, "pdf"):
            raise RuntimeError
        other = self.other()
        other.kill()
        other.wait()
        other.stdin.close()
        with contextlib.redirect_stdout(io.StringIO()) as out, lock.one_build(self.path, "pdf"):
            pass
        self.assertEqual(out.getvalue(), "")

    def test_clean_removes_its_file(self):
        with lock.one_build(self.path, "clean"):
            self.path.unlink()
        self.other()  # the next one makes it again


if __name__ == "__main__":
    unittest.main()
