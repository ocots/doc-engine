"""Tests of the assembler on a small content tree (tests/fixture).

Run from the repository root: ./build test (they call `quarto pandoc`).
"""

import tempfile
import tomllib
import unittest
from pathlib import Path

from assembler.tree import AssemblyError, build_tree
from assembler.views import View, check_references, decide_all

FIXTURE = Path(__file__).parent / "fixture"
STRUCTURE = tomllib.loads((FIXTURE / "content/structure.toml").read_text())


def view(fmt="html", defaults=None, blocks=None, omit_numbered=False, name="v"):
    return View(name, fmt, omit_numbered, defaults or {}, blocks or {})


class TestNumbering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = build_tree(FIXTURE, STRUCTURE, "dev")

    def number(self, label):
        return self.tree.entries[label].number

    def test_parts_sections_subsections(self):
        self.assertEqual(self.number("part:one"), "I")
        self.assertEqual(self.number("sec:first"), "1")
        self.assertEqual(self.number("sec:sub"), "1.1")
        self.assertEqual(self.number("sec:second"), "2")

    def test_statements_share_a_counter_reset_per_section(self):
        self.assertEqual(self.number("def:object"), "1.1")
        self.assertEqual(self.number("thm:main"), "1.2")
        self.assertEqual(self.number("prop:next"), "1.3")
        self.assertEqual(self.number("lem:later"), "2.1")

    def test_remarks_and_equations_have_their_own_counters(self):
        self.assertEqual(self.number("rem:aside"), "1.1")
        self.assertEqual(self.number("rem:later"), "2.1")
        self.assertEqual(self.number("eq:one"), "1.1")

    def test_pages(self):
        self.assertEqual(self.tree.entries["thm:main"].page, "sec-first.html")
        self.assertEqual(self.tree.entries["part:one"].page, "part-one.html")

    def test_a_short_title_for_the_menus(self):
        files = {f["label"]: f for f in self.tree.files}
        self.assertEqual(files["sec:first"]["short"], "First")
        self.assertEqual(files["sec:second"]["short"], "")   # none: the menu takes the title

    def test_variants_and_proofs(self):
        bricks = {b.label: b for b in self.tree.bricks}
        self.assertEqual(bricks["proof:thm:main"].variants, ["short", "full"])
        self.assertEqual(bricks["proof:thm:main"].target, "thm:main")
        self.assertEqual(bricks["p:motivation"].variants, ["full", "short"])
        self.assertEqual(bricks["def:object"].title, "Object")
        self.assertEqual(bricks["p:motivation"].refs["full"], {"rem:aside"})

    def test_references_are_known(self):
        self.assertEqual(check_references(self.tree), [])

    def test_public_edition_leaves_drafts_out(self):
        tree = build_tree(FIXTURE, STRUCTURE, "public")
        self.assertNotIn("lem:later", tree.entries)
        self.assertEqual([f["label"] for f in tree.files], ["part:one", "sec:first"])


class TestViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = build_tree(FIXTURE, STRUCTURE, "dev")

    def test_default_variants_fall_back_on_what_a_brick_has(self):
        v = view(defaults={"proof": {"variants": ["short", "full"]},
                           "prose": {"variant": "slide"}})
        d, errors, _ = decide_all(v, self.tree)
        self.assertEqual(errors, [])
        self.assertEqual(d["proof:thm:main"].variants, ["short", "full"])
        self.assertEqual(d["p:motivation"].variants, ["full"])  # no slide: first variant

    def test_an_explicit_choice_is_strict(self):
        v = view(blocks={"p:motivation": {"variant": "slide"}})
        _, errors, _ = decide_all(v, self.tree)
        self.assertEqual(len(errors), 1)
        self.assertIn("no variant slide", errors[0])

    def test_short_proof_with_appendix(self):
        v = view("latex", blocks={"proof:thm:main": {"variant": "short", "appendix": "full"}})
        d, errors, _ = decide_all(v, self.tree)
        self.assertEqual(errors, [])
        self.assertEqual(d["proof:thm:main"].variants, ["short"])
        self.assertEqual(d["proof:thm:main"].appendix, "full")
        self.assertEqual(d["proof:thm:main"].summary(), "short · full in appendix")

    def test_proof_in_appendix_only(self):
        v = view("latex", blocks={"proof:thm:main": {"variant": "none", "appendix": "full"}})
        d, errors, _ = decide_all(v, self.tree)
        self.assertEqual(errors, [])
        self.assertEqual(d["proof:thm:main"].variants, [])

    def test_a_pdf_has_no_tabs_and_a_site_no_appendix(self):
        _, errors, _ = decide_all(view("latex", defaults={"proof": {"variants": ["short", "full"]}}),
                                  self.tree)
        self.assertTrue(any("tabs" in e for e in errors))
        _, errors, _ = decide_all(view("html", blocks={"proof:thm:main": {"appendix": "full"}}),
                                  self.tree)
        self.assertTrue(any("no appendix" in e for e in errors))

    def test_numbered_objects_cannot_be_omitted_unless_allowed(self):
        _, errors, _ = decide_all(view(blocks={"rem:aside": {"omit": True}}), self.tree)
        self.assertTrue(any("cannot omit" in e for e in errors))
        _, errors, warnings = decide_all(
            view(blocks={"rem:aside": {"omit": True}}, omit_numbered=True), self.tree)
        self.assertEqual(errors, [])
        # thm:main and the motivation cite the omitted remark
        self.assertEqual(len(warnings), 2)

    def test_a_missing_variant_may_omit_the_brick(self):
        v = view("revealjs", defaults={"prose": {"variant": "slide", "missing": "omit"},
                                       "remark": {"variant": "slide", "missing": "omit"}},
                 omit_numbered=True)
        d, errors, warnings = decide_all(v, self.tree)
        self.assertEqual(errors, [])
        self.assertTrue(d["p:motivation"].omit)
        self.assertTrue(d["rem:aside"].omit)
        # the slides link to the site for what they omit: no warning
        self.assertEqual(warnings, [])
        self.assertEqual(d["thm:main"].variants, ["full"])

    def test_missing_is_for_defaults_only(self):
        from assembler.views import load_view
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "slides.toml"
            path.write_text('[view]\nformat = "revealjs"\n[blocks."thm:main"]\nmissing = "omit"\n')
            with self.assertRaisesRegex(AssemblyError, "defaults only"):
                load_view(path)
            path.write_text('[view]\nformat = "revealjs"\n[defaults.prose]\nmissing = "never"\n')
            with self.assertRaisesRegex(AssemblyError, "first or omit"):
                load_view(path)

    def test_what_a_pdf_shows_of_lean(self):
        from assembler.views import load_view
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "v.toml"

            def view(text):
                path.write_text(f"[view]\n{text}\n")
                return load_view(path)

            self.assertEqual(view('format = "latex"').lean, "none")
            self.assertEqual(view('format = "latex"\nlean = "appendix"').lean, "appendix")
            with self.assertRaisesRegex(AssemblyError, "lean must be one of none, mark, appendix"):
                view('format = "latex"\nlean = "annexe"')
            with self.assertRaisesRegex(AssemblyError, "lean is for a latex view"):
                view('format = "html"\nlean = "mark"')

    def test_unknown_block_in_a_view(self):
        _, errors, _ = decide_all(view(blocks={"thm:none": {"fold": True}}), self.tree)
        self.assertTrue(any("is not a brick" in e for e in errors))


class TestContentErrors(unittest.TestCase):
    def build(self, text, tmp_name):
        root = Path(self._tmp) / tmp_name
        (root / "content").mkdir(parents=True)
        (root / "content/p.qmd").write_text("# P {#part:p}\n")
        (root / "content/s.qmd").write_text(text)
        structure = {"part": [{"id": "part:p", "file": "p.qmd", "status": "published",
                               "section": [{"id": "sec:s", "file": "s.qmd",
                                            "status": "published"}]}]}
        return build_tree(root, structure, "dev")

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._tmp = self._tmpdir.name

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_duplicate_label(self):
        with self.assertRaisesRegex(AssemblyError, "defined twice"):
            self.build("# S {#sec:s}\n\n::: {#thm:a}\nA.\n:::\n\n::: {#thm:a}\nB.\n:::\n", "dup")

    def test_labelled_equation_inside_a_variant(self):
        text = ("# S {#sec:s}\n\n::: {#p:x}\n:::: {variant=\"full\"}\n$$\n\\label{eq:x}\nx\n$$\n"
                "::::\n:::\n")
        with self.assertRaisesRegex(AssemblyError, "labelled equation"):
            self.build(text, "eq")

    def test_brick_inside_a_brick(self):
        text = "# S {#sec:s}\n\n::: {#rem:a}\n:::: {#thm:b}\nB.\n::::\n:::\n"
        with self.assertRaisesRegex(AssemblyError, "cannot contain another brick"):
            self.build(text, "nested")

    def test_unknown_reference(self):
        tree = self.build("# S {#sec:s}\n\nSee @thm:nothing.\n", "ref")
        self.assertEqual(check_references(tree), ["s.qmd: unknown reference thm:nothing"])


if __name__ == "__main__":
    unittest.main()
