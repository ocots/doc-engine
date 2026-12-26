"""Tests of the models and counter-models of a statement (assembler/models.py)."""

import tempfile
import unittest
from pathlib import Path

from assembler import lean, models
from assembler.lang import words
from assembler.tree import AssemblyError, build_tree, check_translation
from assembler.views import View, check_references, decide_all

TEXT = """# S {#sec:s}

::: {#thm:a lean="M.a"}
### Limit
An [increasing]{.hyp name="up"} and [[bounded]{.idxdef}]{.hyp name="bounded"} sequence converges.
:::

::: {#exa:one}
An example of nothing.
:::

::: {#exa:n of="thm:a" drops="bounded" place="collection"}
### The integers
The sequence $n$.
:::

::: {#exa:sign of="thm:a" drops="up" lean="M.sign"}
### Alternating signs
The sequence $(-1)^n$.
:::

::: {#exa:two of="thm:a" place="collection"}
### A model
A sequence.
:::
"""


def declaration(name):
    return {"kind": "theorem", "module": "M", "file": "lean/M.lean", "first": 1, "last": 1,
            "axioms": [], "code": f"theorem {name} : True := trivial"}


STATUS = {"toolchain": "leanprover/lean4:v4.35.0", "mathlib": "v4.35.0",
          "declarations": {"M.a": declaration("a"), "M.sign": declaration("sign")}}


class TestModels(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "content").mkdir()

    def build(self, *changes, text=TEXT):
        for old, new in changes:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        (self.root / "content/s.qmd").write_text(text)
        return build_tree(self.root, {"section": [{"id": "sec:s", "file": "s.qmd",
                                                   "status": "published"}]}, "dev")

    def refused(self, message, *changes):
        with self.assertRaisesRegex(AssemblyError, message):
            self.build(*changes)

    def test_what_is_read(self):
        b = {x.label: x for x in self.build().bricks}
        self.assertEqual(b["thm:a"].hypotheses, {"up": "increasing", "bounded": "bounded"})
        self.assertEqual((b["exa:n"].of, b["exa:n"].drops, b["exa:n"].place),
                         ("thm:a", "bounded", "collection"))
        self.assertEqual((b["exa:sign"].place, b["exa:two"].drops), ("prose", None))
        self.assertEqual((b["exa:one"].of, b["exa:one"].place), (None, None))

    def test_the_collection_takes_no_number(self):
        entries = self.build().entries
        self.assertEqual((entries["exa:one"].number, entries["exa:sign"].number), ("1.1", "1.2"))
        self.assertNotIn("exa:n", entries)

    def test_from_the_collection_to_the_text_only_the_place_changes(self):
        entries = self.build(('drops="bounded" place="collection"', 'drops="bounded"')).entries
        self.assertEqual((entries["exa:n"].number, entries["exa:sign"].number), ("1.2", "1.3"))

    def test_the_collection_is_not_in_the_flow(self):
        flow = [label for kind, label in self.build().flow["s.qmd"] if kind == "brick"]
        self.assertEqual(flow, ["thm:a", "exa:one", "exa:sign"])

    def test_what_is_refused(self):
        self.refused("exa:n: of: thm:b is not a statement",
                     ('#exa:n of="thm:a"', '#exa:n of="thm:b"'))
        self.refused("exa:n: of: exa:one is not a statement",
                     ('#exa:n of="thm:a"', '#exa:n of="exa:one"'))
        self.refused(r"no hypothesis nothing \(named: up, bounded\)",
                     ('drops="bounded"', 'drops="nothing"'))
        self.refused('drops without of=', ('#exa:n of="thm:a"', "#exa:n"))
        self.refused("place 'here' is not prose or collection",
                     ('drops="bounded" place="collection"', 'drops="bounded" place="here"'))
        self.refused("only an example has the attribute of", ('#thm:a', '#thm:a of="thm:a"'))
        self.refused("named twice", ('name="up"', 'name="bounded"'))
        self.refused("has no name", (' name="up"', ""))
        self.refused("only a statement names its hypotheses",
                     ("An example of nothing.", '[An]{.hyp name="x"} example.'))
        self.refused(r"no \\label in it", ("The sequence $n$.", "$$\n\\label{eq:n} n\n$$"))
        self.refused("an example is exa:", ("#exa:one", "#ex:one"))
        self.refused("or a model of one", ("#exa:one", '#exa:one lean="M.a"'))

    def test_a_reference_to_the_collection(self):
        tree = self.build(("An example of nothing.", "See @exa:n."))
        self.assertEqual(check_references(tree), [
            's.qmd: exa:one (full): exa:n is in the collection: it has no number to refer to '
            '(place="prose" gives it one)'])

    def test_only_the_site_has_the_collection(self):
        tree = self.build()
        for fmt, omitted in (("latex", True), ("revealjs", True), ("html", False)):
            decisions, errors, _ = decide_all(View("v", fmt, False, {}, {}), tree)
            self.assertEqual(errors, [])
            self.assertEqual(decisions["exa:n"].omit, omitted, fmt)
            self.assertFalse(decisions["exa:sign"].omit)

    def test_a_translation_keeps_the_attachments(self):
        self.build()
        (self.root / "content/s.en.qmd").write_text(TEXT.replace("sequence", "suite"))
        check_translation(self.root, "s.qmd", "s.en.qmd")
        for old, new in (('drops="up"', 'drops="bounded"'), ('name="up"', 'name="down"'),
                         ('lean="M.a"', 'lean="M.b"')):
            (self.root / "content/s.en.qmd").write_text(TEXT.replace(old, new))
            with self.assertRaisesRegex(AssemblyError, "not the skeleton"):
                check_translation(self.root, "s.qmd", "s.en.qmd")

    def test_models_first_then_counter_models_in_the_order_of_the_hypotheses(self):
        self.assertEqual([b.label for b in models.models_of(self.build().bricks, "thm:a")],
                         ["exa:two", "exa:sign", "exa:n"])

    def page(self, tree, status=STATUS):
        links, errors = lean.link(tree.bricks, status)
        self.assertEqual(errors, [])
        return lean.page_markdown(tree, links, status, words("en")["strings"])

    def test_the_page(self):
        page = self.page(self.build())
        for row in ("| [@thm:a] (Limit) | `M.a` | Checked |",
                    "| Model: [@thm:a] ([A model](sec-s.html#exa:two)) |  | Not formalised |",
                    "| Counter-model, without “increasing”: [@thm:a] "
                    "([Alternating signs](sec-s.html#exa:sign)) | `M.sign` | Checked |",
                    "| [@thm:a] | increasing | [Alternating signs](sec-s.html#exa:sign) |",
                    "| [@thm:a] | bounded | [The integers](sec-s.html#exa:n) |"):
            self.assertIn(row, page)

    def test_a_hypothesis_without_counter_model_is_an_empty_cell(self):
        tree = self.build(('drops="bounded" place="collection"', 'place="collection"'))
        self.assertIn("| [@thm:a] | bounded |  |", self.page(tree))

    def test_the_page_without_lean(self):
        page = self.page(self.build((' lean="M.a"', ""), (' lean="M.sign"', "")), None)
        self.assertNotIn("Lean v4", page)
        self.assertIn("Statements formalised: 0 of 1.", page)
        self.assertIn("[The integers](sec-s.html#exa:n)", page)


if __name__ == "__main__":
    unittest.main()
