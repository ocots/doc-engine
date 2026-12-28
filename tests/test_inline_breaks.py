"""Where an inline formula may be cut (render/assets/inline-breaks.js), on a small copy of the tree
that MathJax gives to a filter: no network and no package to install."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "render/assets/inline-breaks.js"

# A formula is a list of symbols: "=" and "+" are signs, "(" and ")" open and close, "big(" is the
# ordinary parenthesis of \big, "quad" and "thin" are spaces. The answer: the symbols after which
# the formula may be cut.
PAGE = r"""
globalThis.window = globalThis;
class Node {
  constructor(kind, text, texClass, extra) {
    Object.assign(this, { kind, text, texClass, isToken: true, childNodes: [], isInferred: false,
                          isEmbellished: kind === "mo" }, extra);
    const values = new Map(Object.entries({ linebreak: "auto", linebreakstyle: "before", ...extra }));
    const own = new Map();
    this.attributes = { get: (k) => own.get(k) ?? values.get(k), set: (k, v) => own.set(k, v),
                        unset: (k) => own.delete(k) };
  }
  isKind(k) { return this.kind === k; }
  coreMO() { return this; }
  getText() { return this.text; }
  setTeXclass() {}
  walkTree(f) { f(this); this.childNodes.forEach((c) => c.walkTree(f)); }
}
const SIGNS = { "=": 3, "+": 2, "-": 2, "(": 4, ")": 5 };
const symbol = (s) => s === "quad" ? new Node("mspace", "", 0, { width: "1em" })
  : s === "thin" ? new Node("mspace", "", 0, { width: "0.167em" })
  : s.startsWith("big") ? new Node("mo", s.slice(3), 0)
  : s in SIGNS ? new Node("mo", s, SIGNS[s]) : new Node("mi", s, 0);
const filters = [];
SCRIPT
globalThis.MathJax = { startup: { ...MathJax.startup, defaultReady() {},
  document: { inputJax: [{ postFilters: { add: (f) => filters.push(f) } }], outputJax: {} } } };
MathJax.startup.ready();
const cuts = (formula, display) => {
  const line = new Node("mrow", "", 0, { isToken: false, isInferred: true });
  line.childNodes = formula.split(" ").map(symbol);
  const root = new Node("math", "", 0, { isToken: false });
  root.childNodes = [line];
  filters.forEach((f) => f({ math: { display }, data: { root } }));
  return line.childNodes.filter((n) => (n.kind === "mo" || n.kind === "mspace")
      && n.attributes.get("linebreak") !== "nobreak")
    .map((n) => n.kind === "mspace" ? "quad" : n.attributes.get("linebreakstyle") + n.text);
};
console.log(JSON.stringify(FORMULAS.map((f) => cuts(f, false)).concat([cuts("a = b", true)])));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestInlineBreaks(unittest.TestCase):
    def cuts(self, *formulas):
        page = PAGE.replace("SCRIPT", SCRIPT.read_text()).replace("FORMULAS", json.dumps(formulas))
        r = subprocess.run(["node", "-"], input=page, text=True, capture_output=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_after_a_relation_and_not_in_a_parenthesis(self):
        # it was cut before any sign: "x(1) = (1" / "- s) u"
        relation, inside, big, *_ = self.cuts("x = ( 1 - s ) u", "( a = b )", "big( a = b big)")
        self.assertEqual(relation, ["after="])
        self.assertEqual(inside, [])
        self.assertEqual(big, [])  # \big( is an ordinary symbol for TeX

    def test_a_wide_space_and_not_a_thin_one(self):
        # a thin space comes before the "dt" of an integral
        wide, thin, *_ = self.cuts("a quad b", "a thin d t")
        self.assertEqual(wide, ["quad"])
        self.assertEqual(thin, [])

    def test_a_long_part_may_be_cut_after_a_sign(self):
        long_part = " ".join("abcdefghij")
        short, long, *_ = self.cuts("x = a + b", f"x = {long_part} + ( c - d ) {long_part}")
        self.assertEqual(short, ["after="])
        self.assertEqual(long, ["after=", "after+"])  # on a phone, it was wider than the column

    def test_a_displayed_formula_is_left_alone(self):
        self.assertEqual(self.cuts()[-1], ["before="])


if __name__ == "__main__":
    unittest.main()
