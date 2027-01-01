"""Tests of ./build phone (phone.py), without a real browser: a small program takes its place.

It does what the page of the browser does: it asks for the page, and posts what `plan.json` says
it found. What the page itself measures is tested with a real Chrome, apart
(tests/browser/test_phone.py).
"""

import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import host  # noqa: E402
import phone  # noqa: E402

FAKE_BROWSER = f"""#!{sys.executable}
import json
import sys
import time
import urllib.request
from pathlib import Path

plan = json.loads((Path(__file__).parent / "plan.json").read_text())
url = sys.argv[-1]
page = urllib.request.urlopen(url).read().decode()
(Path(__file__).parent / "harness.html").write_text(page)
if plan.get("hang"):
    time.sleep(60)
base = url.rsplit("/", 1)[0] + "/"
def post(name, body):
    urllib.request.urlopen(urllib.request.Request(base + name, json.dumps(body).encode()))
for result in plan["results"]:
    post("result", result)
post("done", {{}})
"""


class TestPages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        for name in ("index.html", "poly/chap-1.html", "en/index.html", "site_libs/x/y.html",
                     ".hidden/z.html", "poly/style.css"):
            (self.site / name).parent.mkdir(parents=True, exist_ok=True)
            (self.site / name).write_text("")

    def test_the_pages_of_the_site_without_its_libraries(self):
        self.assertEqual(phone.pages(self.site), ["en/index.html", "index.html", "poly/chap-1.html"])

    def test_only_the_pages_whose_path_contains_the_word(self):
        self.assertEqual(phone.pages(self.site, "chap"), ["poly/chap-1.html"])


class TestBrowser(unittest.TestCase):
    def test_chrome_is_the_variable_first(self):
        with mock.patch.dict(os.environ, {"CHROME": "/x/chrome"}):
            self.assertEqual(phone.find_browser(), "/x/chrome")

    def test_no_browser(self):
        with mock.patch.dict(os.environ, {"CHROME": "", "PATH": ""}), \
                mock.patch.object(phone, "CHROME_MACOS", "/nowhere"):
            self.assertIsNone(phone.find_browser())


class TestPhone(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.browser = self.bin / "chrome"
        self.browser.write_text(FAKE_BROWSER)
        self.browser.chmod(self.browser.stat().st_mode | stat.S_IEXEC)
        self.site = self.root / "render/_site"
        for name in ("index.html", "poly.html"):
            (self.site / name).parent.mkdir(parents=True, exist_ok=True)
            (self.site / name).write_text("<p>page</p>")
        for module, name, value in ((host, "ROOT", self.root), (host, "RENDER", self.root / "render")):
            p = mock.patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(phone, "find_browser", lambda: str(self.browser))
        p.start()
        self.addCleanup(p.stop)

    def plan(self, results, hang=False):
        (self.bin / "plan.json").write_text(json.dumps({"results": results, "hang": hang}))

    def run_phone(self, word=None):
        out = io.StringIO()
        error = None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                phone.run(word)
            except host.BuildError as e:
                error = str(e)
        return out.getvalue(), error

    def test_no_built_site(self):
        (self.site / "index.html").unlink()
        (self.site / "poly.html").unlink()
        self.site.rmdir()
        _, error = self.run_phone()
        self.assertIn("no built site", error)

    def test_without_a_browser_it_is_skipped_and_never_passed(self):
        with mock.patch.object(phone, "find_browser", lambda: None):
            said, error = self.run_phone()
        self.assertIsNone(error)
        self.assertIn("skipped", said)
        self.assertNotIn("✓", said)

    def test_the_browser_gets_the_page_that_lists_every_page(self):
        self.plan([])
        self.run_phone()
        harness = (self.bin / "harness.html").read_text()
        self.assertIn('["index.html", "poly.html"]', harness)
        self.assertIn("W = 390, H = 844", harness)

    def test_no_page_is_too_wide(self):
        self.plan([{"page": "index.html", "width": 390, "offenders": []},
                   {"page": "poly.html", "width": 390, "offenders": []}])
        said, error = self.run_phone()
        self.assertIsNone(error)
        self.assertIn("no page is wider than a phone (2 pages)", said)

    def test_a_page_too_wide_is_reported_with_its_label_and_its_width(self):
        self.plan([{"page": "index.html", "width": 390, "offenders": []},
                   {"page": "poly.html", "width": 512, "offenders": [
                       {"label": "tab:valeurs", "tag": "table", "right": 512, "width": 500,
                        "text": "Terme Valeur"}]}])
        said, error = self.run_phone()
        self.assertIn("1 of 2 pages", error)
        self.assertIn("poly.html: 512 px wide, the screen is 390", said)
        self.assertIn("tab:valeurs  <table> reaches 512 px", said)
        self.assertNotIn("index.html: ", said)
        self.assertNotIn("✓", said)

    def test_a_page_that_could_not_be_measured_is_not_a_pass(self):
        self.plan([{"page": "index.html", "width": 390, "offenders": []},
                   {"page": "poly.html", "error": "Error: did not load"}])
        said, error = self.run_phone()
        self.assertIn("1 of 2 pages", error)
        self.assertIn("poly.html: could not be measured (Error: did not load)", said)

    def test_only_the_pages_whose_path_contains_the_word(self):
        self.plan([{"page": "poly.html", "width": 390, "offenders": []}])
        said, error = self.run_phone("poly")
        self.assertIsNone(error)
        self.assertIn('["poly.html"]', (self.bin / "harness.html").read_text())
        self.assertIn("(1 pages)", said)

    def test_no_page_matches(self):
        _, error = self.run_phone("nothing")
        self.assertIn("no page of render/_site contains 'nothing'", error)

    def test_a_browser_that_does_not_finish_is_an_error(self):
        self.plan([], hang=True)
        with mock.patch.object(phone, "PAGE_SECONDS", 0), mock.patch.object(phone, "SETTLE_MS", 0), \
                mock.patch.object(phone.threading.Event, "wait", lambda self, timeout=None: False):
            _, error = self.run_phone()
        self.assertIn("the browser did not finish: 0 of 2 pages measured", error)


if __name__ == "__main__":
    unittest.main()
