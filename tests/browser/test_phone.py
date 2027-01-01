"""What the page of ./build phone measures, with a real Chrome (phone.py).

Heavy: it starts a browser, so it is not in `bin/test`; its own job runs it:

    python3 -m unittest tests.browser.test_phone

It is skipped where no Chrome is found (the variable CHROME, or the usual places).
"""

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TOOLS))
import phone  # noqa: E402

CELLS = "".join(f"<td>column {i}</td>" for i in range(12))
TABLE = f'<table id="tab:valeurs" style="white-space:nowrap"><tr>{CELLS}</tr></table>'

PAGES = {
    "narrow.html": "<h1 id=\"chap:un\">A chapter</h1><p>Short text.</p>",
    "wide.html": f'<h1 id="chap:deux">A chapter</h1><div id="exa:exemple">{TABLE}</div>',
    "scrolls.html": f'<h1 id="chap:trois">A chapter</h1><div style="overflow-x:auto">{TABLE}</div>',
    "clipped.html": f'<h1 id="chap:quatre">A chapter</h1><div style="overflow-x:hidden">{TABLE}</div>',
    "responsive.html": ('<style>.box{width:600px}@media (max-width:500px){.box{width:auto}}</style>'
                        '<div class="box" id="fig:adapte">a figure</div>'),
    "long-title.html": '<h2 id="sec:long" style="white-space:nowrap">' + "a very long title " * 12 + "</h2>",
}


@unittest.skipUnless(phone.find_browser(), "no Chrome found (CHROME)")
class TestWithChrome(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        site = Path(tmp.name)
        for name, body in PAGES.items():
            (site / name).write_text(f"<!doctype html><meta charset=utf-8><body>{body}")
        cls.found = {r["page"]: r for r in phone.measure(site, sorted(PAGES), phone.find_browser())}

    def test_every_page_is_measured(self):
        self.assertEqual(sorted(self.found), sorted(PAGES))
        self.assertFalse([r for r in self.found.values() if "error" in r])

    def test_a_short_page_passes(self):
        self.assertEqual(self.found["narrow.html"]["offenders"], [])

    def test_a_table_too_wide_is_found_with_its_label(self):
        wide = self.found["wide.html"]
        self.assertGreater(wide["width"], 390)
        self.assertEqual([(o["label"], o["tag"]) for o in wide["offenders"]],
                         [("tab:valeurs", "table")])  # the table, not each cell
        self.assertGreater(wide["offenders"][0]["right"], 390)

    def test_the_same_table_in_a_scrolling_box_is_accepted(self):
        self.assertEqual(self.found["scrolls.html"]["offenders"], [])

    def test_a_box_that_clips_it_does_not_make_the_page_wider(self):
        self.assertEqual(self.found["clipped.html"]["offenders"], [])

    def test_the_media_queries_answer_for_the_width_of_a_phone(self):
        self.assertEqual(self.found["responsive.html"]["offenders"], [])

    def test_a_long_title_is_found_with_its_own_label(self):
        offenders = self.found["long-title.html"]["offenders"]
        self.assertEqual([(o["label"], o["tag"]) for o in offenders], [("sec:long", "h2")])


if __name__ == "__main__":
    unittest.main()
