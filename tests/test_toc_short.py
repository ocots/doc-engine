"""Short titles of the sections in the outline "Sur cette page" (render/assets/toc-short.html):
the script, run by node on a fake document, and the attribute `short`, which pandoc keeps on the
heading for the site and drops from the PDF. Without node, the test of the script is skipped.
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assembler"))
from assembler import quarto  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/render/assets/toc-short.html"

DRIVER = r"""
const vm = require("vm");
const code = process.argv[1];
const scenario = JSON.parse(process.argv[2]);
function node(text) { return { text }; }
function link(href, parts) {
  const a = { href, title: "", children: parts.map((p) => (p.number ? { number: p.number } : node(p))) };
  a.getAttribute = (k) => (k === "href" ? href : null);
  a.querySelector = (s) => (s === ".ocots-secnum" ? a.children.find((c) => c.number) || null : null);
  Object.defineProperty(a, "lastChild", { get: () => a.children[a.children.length - 1] });
  Object.defineProperty(a, "textContent", { get: () => a.children.map((c) => c.number || c.text).join("") });
  a.removeChild = (c) => { a.children.splice(a.children.indexOf(c), 1); };
  a.appendChild = (c) => { a.children.push(c); };
  return a;
}
const links = scenario.links.map((l) => link(l.href, l.parts));
const heads = scenario.heads;
const nav = { querySelectorAll: () => links };
const doc = {
  querySelector: (s) => (scenario.nav === false ? null : nav),
  getElementById: (id) => (id in heads ? { getAttribute: (k) => (k === "data-short" ? heads[id] : null) } : null),
  createTextNode: (text) => node(text),
};
vm.runInNewContext(code, { document: undefined });
const sandbox = {};
vm.runInNewContext(code, sandbox);
sandbox.ocotsTocShort.apply(doc);
console.log(JSON.stringify(links.map((a) => ({ title: a.title, text: a.textContent }))));
"""


def run(scenario: dict) -> list[dict]:
    code = re.search(r"<script>(.*)</script>", SCRIPT.read_text(), re.S).group(1)
    out = subprocess.run(["node", "-e", DRIVER, code, json.dumps(scenario)],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


@unittest.skipUnless(shutil.which("node"), "node absent")
class TestScript(unittest.TestCase):
    def test_a_short_title_replaces_the_text_and_keeps_the_number(self):
        out = run({"links": [{"href": "#sec:a", "parts": [{"number": "1.1"}, " A long title"]}],
                   "heads": {"sec:a": "Short"}})
        self.assertEqual(out, [{"title": "1.1 A long title", "text": "1.1 Short"}])

    def test_a_heading_without_number_gets_the_short_title_alone(self):
        out = run({"links": [{"href": "#sub", "parts": ["A long title"]}], "heads": {"sub": "Short"}})
        self.assertEqual(out, [{"title": "A long title", "text": "Short"}])

    def test_a_heading_without_short_title_is_unchanged(self):
        out = run({"links": [{"href": "#sec:b", "parts": [{"number": "1.2"}, " Title"]}],
                   "heads": {"sec:b": None}})
        self.assertEqual(out, [{"title": "", "text": "1.2 Title"}])

    def test_a_page_without_outline_is_left_alone(self):
        self.assertEqual(run({"links": [], "heads": {}, "nav": False}), [])


class TestAttribute(unittest.TestCase):
    SOURCE = "# Chapter\n\n## A long title {#sec:long short=\"Short\"}\n\nText.\n"

    def pandoc(self, to: str) -> str:
        return subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", to], input=self.SOURCE,
                              capture_output=True, text=True, check=True).stdout

    def test_the_site_keeps_the_short_title_on_the_heading(self):
        self.assertIn('data-short="Short"', self.pandoc("html"))

    def test_the_pdf_does_not_show_it(self):
        self.assertNotIn("Short", self.pandoc("latex"))


if __name__ == "__main__":
    unittest.main()
