"""An exam, from its source to its pages and PDFs, and what the publication refuses
(ocourses/demo-course.dev#197): the small course of tools/tests/course, with an exam.

Run by ./build test and bin/test (they call `quarto pandoc`).
"""

import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import search_index  # noqa: E402
from publish import check_tree  # noqa: E402

from tests.test_filtre import assemble, assemble_run, assembly_dir, render  # noqa: E402

EXAM = """# Un sujet {#exam:2026-2027-s1}

::: {.instructions duration="1 h 30" documents="aucun" calculator="interdite"}
Les exercices sont indépendants.
:::

## Une partie {#sec:exam-une}

::: {#exo:secret points="3"}
Une question d'examen.

1. Montrer un.

   :::: {.answer points="0.5"}
   Réponse un, avec la @def:objet.
   ::::

2. Montrer deux.

   :::: {.answer points="2.5"}
   Réponse deux.
   ::::
:::

::: {#exo:autre points="4"}
Voir aussi l'@exo:secret.
:::
"""


def with_exam(status="published", solutions="draft", text=EXAM, year="2026-2027", extra=""):
    def change(content: Path):
        (content / "exams").mkdir()
        (content / "exams/s1.qmd").write_text(text)
        structure = content / "structure.toml"
        structure.write_text(structure.read_text() + f'''
[[exam]]
id = "exam:2026-2027-s1"
year = "{year}"
session = "1"
file = "exams/s1.qmd"
status = "{status}"
solutions = "{solutions}"
{extra}''')
    return change


class Exam(unittest.TestCase):
    def course(self, edition="public", **options) -> Path:
        root = assemble(edition, with_exam(**options))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root

    def refused(self, message: str, **options):
        r, root = assemble_run("public", with_exam(**options))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(message, r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class TestEditions(Exam):
    def pages(self, root):
        return sorted(f.stem for f in (root / "render").glob("exam-*.qmd"))

    def test_a_draft_exam_is_only_in_the_teachers_edition(self):
        root = self.course(status="draft", solutions="published")
        self.assertEqual(self.pages(root), [])
        self.assertNotIn("exo:secret", (assembly_dir(root) / "numbering.json").read_text())
        self.assertNotIn("Examens", (root / "render/_quarto-generated.yml").read_text())
        self.assertEqual(self.pages(self.course("dev", status="draft")),
                         ["exam-2026-2027-s1", "exam-2026-2027-s1-corrige",
                          "exam-2026-2027-s1-sujet"])

    def test_an_exam_is_a_draft_by_default(self):
        def change(content):
            with_exam()(content)
            structure = content / "structure.toml"
            head, exam = structure.read_text().split("[[exam]]")
            structure.write_text(head + "[[exam]]" + exam.replace('status = "published"\n', ""))
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(self.pages(root), [])

    def test_the_paper_without_its_solutions(self):
        root = self.course()
        self.assertEqual(self.pages(root), ["exam-2026-2027-s1", "exam-2026-2027-s1-sujet"])
        self.assertNotIn("solution:exo:secret",
                         (assembly_dir(root) / "numbering.json").read_text())
        for page, to in (("exam-2026-2027-s1.qmd", "html"),
                         ("exam-2026-2027-s1-sujet.qmd", "latex")):
            self.assertNotIn("Réponse", render(root, page, to))

    def test_the_paper_and_its_solutions(self):
        root = self.course(solutions="published")
        self.assertIn("exam-2026-2027-s1-corrige", self.pages(root))
        self.assertNotIn("Réponse", render(root, "exam-2026-2027-s1-sujet.qmd", "latex"))

    def test_the_menu_and_the_home_page(self):
        root = self.course()
        menu = (root / "render/_quarto-generated.yml").read_text()
        self.assertIn('''      - section: "Examens"
        contents:
          - href: exam-2026-2027-s1.qmd
            text: "2026-2027, session 1"''', menu)
        self.assertNotIn("exam-", (root / "render/index.qmd").read_text())


class TestRendering(Exam):
    def test_the_page(self):
        root = self.course(solutions="published")
        html = render(root, "exam-2026-2027-s1.qmd", "html")
        self.assertIn("Examen 2026-2027, session 1", html)
        for words in ("Durée\u00a0:</strong> 1 h 30", "Calculatrice\u00a0:</strong> interdite",
                      "Barème\u00a0:</strong> 7\u00a0points", "Les exercices sont indépendants.",
                      "(3\u00a0points)", "(0,5\u00a0point)", "(2,5\u00a0points)"):
            self.assertIn(words, html)
        # each solution folded after its question
        self.assertEqual(html.count('data-solution-of="exo:secret"'), 2)
        self.assertLess(html.index("Réponse un"), html.index("Montrer deux"))
        source = (root / "render/exam-2026-2027-s1.qmd").read_text()
        self.assertIn('href: "exam-2026-2027-s1-sujet.pdf"', source)
        self.assertIn('href: "exam-2026-2027-s1-corrige.pdf"', source)

    def test_the_paper_in_latex(self):
        root = self.course()
        source = (root / "render/exam-2026-2027-s1-sujet.qmd").read_text()
        for line in ("exam: true", 'exam-duration: "1 h 30"', 'exam-documents: "aucun"',
                     'exam-calculator: "interdite"', "solutions: none", 'year: "2026-2027"'):
            self.assertIn(line, source)
        self.assertNotIn("work-status", source)
        tex = render(root, "exam-2026-2027-s1-sujet.qmd", "latex")
        self.assertIn("\\begin{docpart}\nUne partie\n\\end{docpart}", tex)
        self.assertIn("\\begin{exercise}[label=exo:secret, points=3]", tex)
        self.assertNotIn("Les exercices sont indépendants", tex)  # in its head, not in its text

    def test_the_solutions_in_latex(self):
        tex = render(self.course(solutions="published"), "exam-2026-2027-s1-corrige.qmd", "latex")
        self.assertEqual(tex.count("\\begin{correction}"), 2)
        self.assertRegex(tex, r"\\emph\{\(0,5.point\)\} Réponse un")
        self.assertIn("Définition 1.1.1 du poly", tex)

    def test_the_title_says_that_it_holds_the_solutions(self):
        # regression: the solutions of a tutorial had the title of its statement
        root = self.course("dev")
        for name in ("td-1", "exam-2026-2027-s1"):
            with self.subTest(name):
                title = {view: re.search(r'^title: "(.*)"$', (
                    root / f"render/{name}-{view}.qmd").read_text(), re.M)[1]
                    for view in ("corrige", "enonce" if name == "td-1" else "sujet")}
                paper = title.pop("enonce" if name == "td-1" else "sujet")
                self.assertEqual(title["corrige"], paper + " — Corrigé")

    def test_a_solution_starts_on_the_line_of_its_mark(self):
        # regression: a blank line after \\begin{correction} is a paragraph, which left the
        # mark of the template alone on its line; the solutions of a tutorial too
        root = self.course("dev")
        for page in ("exam-2026-2027-s1-corrige.qmd", "td-1-corrige.qmd"):
            with self.subTest(page):
                tex = render(root, page, "latex")
                self.assertIn("\\begin{correction}", tex)
                self.assertNotRegex(tex, r"\\begin\{correction\}[ \t]*\n[ \t]*\n")

    def test_the_template(self):
        template = (Path(__file__).parents[1] / "render/templates/td.latex").read_text()
        self.assertIn("$if(exam)$ocots-exam$else$ocots-td$endif$", template)
        self.assertIn("\\examnote{$exam-note$}", template)

    def test_the_search_groups_the_exams(self):
        root = self.course()
        numbering = __import__("json").loads((assembly_dir(root) / "numbering.json").read_text())
        found = search_index.supports(numbering)["exam-2026-2027-s1.html"]
        self.assertEqual(found["support"], {"label": "Examen", "order": 3})
        self.assertEqual(found["title"], "Examen 2026-2027, session 1 — Un sujet")


class TestRefused(Exam):
    def test_the_paper_cites_the_course(self):
        self.refused("the paper of an exam does not cite the course (def:objet)",
                     text=EXAM.replace("Montrer deux.", "Montrer deux avec la @def:objet."))
        self.refused("the paper of an exam does not cite the course (def:objet)",
                     text=EXAM + "\nVoir la @def:objet.\n")

    def test_the_points_do_not_add_up(self):
        self.refused("its answers add up to 3 points, the exercise is worth 5",
                     text=EXAM.replace('exo:secret points="3"', 'exo:secret points="5"'))

    def test_points_that_are_missing_or_wrong(self):
        self.refused("no points for exo:autre", text=EXAM.replace(' points="4"', ""))
        self.refused("an answer has no points",
                     text=EXAM.replace('{.answer points="2.5"}', "answer"))
        self.refused("not a positive number", text=EXAM.replace('points="4"', 'points="quatre"'))
        self.refused("a whole number", text=EXAM.replace('points="4"', 'points="4.5"'))

    def test_the_instructions(self):
        self.refused("do not give: duration", text=EXAM.replace('duration="1 h 30" ', ""))
        self.refused("an exam has one div .instructions", text=EXAM.replace(".instructions", ".x"))

    def test_the_structure(self):
        self.refused("academic year", year="2026-2028")
        self.refused("is not 'published' or 'draft'", solutions="publié")
        # a misspelt status must not pass for a draft in silence
        self.refused("is not 'published' or 'draft'", status="publihsed")

    def test_an_exam_includes_no_exercise_of_the_course(self):
        self.refused("only a tutorial includes an exercise",
                     text=EXAM + '\n::: {exercise="exo:premier"}\n:::\n')

    def test_points_outside_an_exam(self):
        def change(content):
            chapter = content / "1-chap/chap.qmd"
            text = chapter.read_text()
            self.assertIn("{#exo:premier}", text)
            chapter.write_text(text.replace("{#exo:premier}", '{#exo:premier points="2"}'))
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertIn("only an exercise of an exam has points", r.stderr)

    def test_a_translation_keeps_the_points(self):
        def change(content):
            with_exam()(content)
            meta = content / "metadata.toml"
            meta.write_text(meta.read_text().replace(
                'language = "fr"', 'language = "fr"\ntranslations = ["en"]'))
            (content / "exams/s1.en.qmd").write_text(EXAM.replace('points="4"', 'points="6"'))
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        import subprocess
        from tests.test_filtre import ROOT
        r = subprocess.run([sys.executable, str(ROOT / "tools/assembler/assemble.py"), "--root",
                            str(root), "--edition", "public", "--language", "en"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not the skeleton of", r.stderr)


class TestPublication(Exam):
    SOLUTION = '<div class="ocots-solution" data-solution-of="exo:secret"></div>'

    def check(self, files: dict[str, str], **options) -> str:
        root = self.course(**options)
        tree = Path(tempfile.mkdtemp(prefix="ocots-publication-"))
        self.addCleanup(shutil.rmtree, tree, ignore_errors=True)
        for name, text in {"site/index.html": "<p>Accueil</p>", **files}.items():
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            (tree / name).write_text(text)
        return "\n".join(check_tree(tree, root))

    def test_a_draft_exam_leaves_no_trace(self):
        draft = {"status": "draft", "solutions": "published"}
        self.assertEqual(self.check({}, **draft), "")
        for name, text in (("pdf/exam-2026-2027-s1-sujet.pdf", "%PDF"),
                           ("pdf/en/exam-2026-2027-s1-corrige.pdf", "%PDF"),
                           ("site/exam-2026-2027-s1.html", "<p>Le sujet</p>"),
                           ("site/index.html", '<a href="exam-2026-2027-s1.html">Examen</a>'),
                           ("site/search.json", '[{"href": "x.html#exo:secret"}]')):
            with self.subTest(name):
                self.assertIn(f"{name} : un examen non publié", self.check({name: text}, **draft))

    def test_another_exam_with_a_longer_name(self):
        other = '''
[[exam]]
id = "exam:2026-2027-s1-bis"
year = "2026-2027"
session = "1 bis"
file = "exams/bis.qmd"
status = "published"
'''
        def change(content):
            with_exam(status="draft", extra=other)(content)
            (content / "exams/bis.qmd").write_text(re.sub(
                "exo:secret", "exo:bis", EXAM.replace("s1}", "s1-bis}")).replace("exo:autre", "exo:der"))
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        tree = Path(tempfile.mkdtemp(prefix="ocots-publication-"))
        self.addCleanup(shutil.rmtree, tree, ignore_errors=True)
        (tree / "site").mkdir()
        (tree / "site/exam-2026-2027-s1-bis.html").write_text('<div id="exo:bis"></div>')
        self.assertEqual(check_tree(tree, root), [])

    def test_the_solutions_of_a_published_exam(self):
        pdf = {"pdf/exam-2026-2027-s1-corrige.pdf": "%PDF"}
        page = {"site/exam-2026-2027-s1.html": self.SOLUTION}
        self.assertIn("un corrigé non publié", self.check(pdf))
        self.assertIn("corrigé non publié dans le site (exo:secret)", self.check(page))
        self.assertEqual(self.check(pdf | page, solutions="published"), "")


if __name__ == "__main__":
    unittest.main()
