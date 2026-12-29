"""Contrat de numbering.json (#53) : ce que l'assembleur écrit et que lisent le filtre, la
recherche, le contrôle des numéros et le build.

tools/tests/contract/numbering.json en est un exemple committé, qui contient chaque champ. Du
côté de l'assembleur, un petit cours doit le produire à l'identique ; du côté de chaque lecteur,
l'exemple doit se lire ; et docs/numbering.md doit décrire ses champs, ni plus ni moins.

Après un changement voulu du format : cd tools && OCOTS_UPDATE=1 python3 -m tests.test_contrat, puis
relire le diff de l'exemple et mettre à jour docs/numbering.md.
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import host  # noqa: E402
import check_numbering  # noqa: E402
import search_index  # noqa: E402
from assembler.lang import words  # noqa: E402  (chemin posé par search_index)
from tests.test_filtre import assemble, assembly_dir, render  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path(__file__).parent / "contract/numbering.json"
DOC = ROOT / "tools/docs/numbering.md"
# les niveaux dont les clés sont des données (labels, langages, clés de références…)
MAPS = {"entries", "bricks", "bricks.*.hypotheses", "citations", "lang.names", "lang.strings",
        "files[].exercises", "files[].programming-pages"}

LEAN = {"toolchain": "leanprover/lean4:v4.35.0", "mathlib": "v4.35.0", "declarations": {
    "Essai.principal": {"kind": "theorem", "module": "Essai.Abs", "file": "lean/Essai/Abs.lean",
                        "first": 3, "last": 5, "axioms": ["propext"],
                        "code": "theorem principal (x : ℝ) : 0 ≤ |x| := abs_nonneg x",
                        "statement": "theorem principal (x : ℝ) : 0 ≤ |x|",
                        "proof": " := abs_nonneg x"}}}


def contract_course(content: Path) -> None:
    """Le cours d'essai, avec de quoi remplir chaque champ : une partie, une traduction, un TP en
    deux langages, une figure interactive avec ses données, un énoncé en Lean, une référence, un chapitre de
    Compléments."""
    root = content.parent

    def write(path: str, text: str) -> None:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def change(path: str, old: str, new: str) -> None:
        text = (root / path).read_text()
        assert text.count(old) == 1, (path, old)
        write(path, text.replace(old, new))

    change("content/metadata.toml", 'language = "fr"', 'language = "fr"\ntranslations = ["en"]')
    change("content/structure.toml", "[[section]]", '''[[part]]
id = "part:une"
file = "partie.qmd"
status = "published"
short = "Une"

[[part.section]]''')
    write("content/structure.toml", (content / "structure.toml").read_text() + '''
[[supplement]]
id = "chap:outils"
file = "complements/outils.qmd"
status = "published"

[[tp]]
id = "tp:1"
file = "tp/tp1.qmd"
status = "published"
programming-languages = ["julia", "python"]

[[exam]]
id = "exam:2026-2027-s1"
year = "2026-2027"
session = "1"
file = "exams/s1.qmd"
status = "published"
''')
    write("content/exams/s1.qmd", """# Un sujet {#exam:2026-2027-s1}

::: {.instructions duration="1 h" documents="aucun" calculator="interdite"}
:::

::: {#exo:examen points="5"}
Une question.
:::
""")
    write("content/complements/outils.qmd", "# Des outils {#chap:outils}\n\n## Un lemme {#sec:lemme}\n\n"
          "Une phrase.\n\n::: {#lem:outil}\nPour le @thm:principal.\n:::\n")
    write("content/partie.qmd", "# Une partie {#part:une}\n\nUne phrase.\n")
    write("content/partie.en.qmd", "# A part {#part:une}\n\nA sentence.\n")
    write("content/tp/tp1.qmd", "# Un TP {#tp:1}\n\nUne phrase.\n")
    write("content/1-chap/chap.slides.en.qmd", (content / "1-chap/chap.slides.qmd").read_text())
    change("content/1-chap/chap.qmd", "::: {#thm:principal}",
           '::: {#thm:principal lean="Essai.principal"}')
    change("content/1-chap/chap.qmd", "Pour tout objet $x$, ", 'Pour tout [objet]{.hyp name="objet"} $x$, ')
    change("content/1-chap/chap.qmd", "Une phrase avant l'exercice.", """Une phrase.

::: {#exa:contre of="thm:principal" drops="objet" place="collection"}
### Un contraire
Le contre-modèle.
:::

Une phrase avant l'exercice.""")
    change("content/1-chap/chap.qmd", 'entry="Objet"',
           'entry="Objet" synonyms="chose"')
    change("content/1-chap/chap.qmd", "Une phrase d'ouverture.", "Une phrase d'ouverture [@livre].")
    write("content/references.bib", "@book{livre, author = {Alpha, Ann}, title = {Livre}, year = {1999}}\n")
    write("content/figures/essai.tex", "\\addplot table {essai.csv};\n")
    write("content/figures/essai.ojs", 'FileAttachment("essai.csv")\n')
    write("data/essai.csv", "x,y\n0,0\n")
    write("code/experiments/essai.jl", "# écrit data/essai.csv\n")
    change("content/1-chap/chap.qmd", "Une phrase avant l'exercice.",
           "### Une sous-section {#sec:sous}\n\nUne phrase avant l'exercice.")
    # une activité ; la page et la vignette existent, le chapitre la place
    change("content/metadata.toml", 'pdf = "poly"', 'pdf = "poly"\nsite = "https://exemple.org/cours"\n'
           'repository = "o/c"')
    write("content/activities.toml", """[[activity]]
name = "atelier"
about = "def:objet"
type = "manipulate"
short = "reglage"
minutes = 5
title = { fr = "L'atelier", en = "The workshop" }
summary = { fr = "On règle.", en = "Try it." }
""")
    write("render/activites/atelier.html", "")
    write("render/activites/atelier.svg", "")
    change("content/1-chap/chap.qmd", "Une phrase avant le théorème,",
           '::: {activity="atelier"}\nOn peut essayer.\n:::\n\nUne phrase avant le théorème,')
    write("out/internal/lean/status.json", json.dumps(LEAN))


def produced(root: Path) -> dict:
    """Le numbering.json du cours ; des mots de la langue (lang.py), un seul : ils ont leurs
    propres tests, et l'exemple n'a pas à changer avec eux."""
    data = json.loads((assembly_dir(root) / "numbering.json").read_text())
    data["lang"]["strings"] = {"proof": data["lang"]["strings"]["proof"]}
    return data


def paths(value, prefix: str = "") -> set[str]:
    """Les champs d'une valeur : « entries.*.number », « files[].page »."""
    out: set[str] = set()
    if isinstance(value, dict):
        for key, x in value.items():
            path = ".".join(p for p in (prefix, "*" if prefix in MAPS else key) if p)
            out |= {path} | paths(x, path)
    elif isinstance(value, list):
        for x in value:
            out |= paths(x, prefix + "[]")
    return out


def documented() -> set[str]:
    """La première colonne des tableaux « Champ » de docs/numbering.md."""
    out, fields = set(), False
    for line in DOC.read_text().splitlines():
        if not line.startswith("|"):
            fields = False
        elif line.startswith("| Champ |"):
            fields = True
        elif fields:
            out |= set(re.findall(r"`([^`]+)`", line.split("|")[1]))
    return out


class TestContrat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public", contract_course)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.produced = produced(cls.root)
        cls.example = json.loads(EXAMPLE.read_text())
        # les lecteurs reçoivent l'exemple committé, pas ce que l'assembleur vient d'écrire
        # (avec tous les mots de la langue, que l'exemple abrège)
        cls.assembly = assembly_dir(cls.root)
        lang = cls.example["lang"] | {"strings": words("fr")["strings"]}
        (cls.assembly / "numbering.json").write_text(json.dumps(cls.example | {"lang": lang}))

    def test_l_assembleur_ecrit_l_exemple(self):
        self.maxDiff = None
        self.assertEqual(self.produced, self.example)

    def test_chaque_champ_est_documente(self):
        # une traduction a des champs de plus : le même cours, en anglais, dans son dossier ; et
        # son activité n'a de titre qu'en anglais, donc le français n'a pas la page (missing)
        # (l'assemblage écrit aussi les pages de render/, que lisent les autres tests)
        root = Path(tempfile.mkdtemp(prefix="ocots-contrat-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        shutil.copytree(self.root, root, dirs_exist_ok=True)
        toml = root / "content/activities.toml"
        toml.write_text(toml.read_text().replace('fr = "L\'atelier", ', "").replace('fr = "On règle.", ', ""))
        r = subprocess.run([sys.executable, str(ROOT / "tools/assembler/assemble.py"), "--root",
                            str(root), "--edition", "public", "--language", "en",
                            "--assembly-dir", str(root / "en")],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        translation = json.loads((root / "en/numbering.json").read_text())
        fields = paths(self.example) | paths(translation)
        self.assertEqual({p for p in fields if not p.endswith(".*")}, documented())

    def test_le_filtre_le_lit(self):
        page = render(self.root, "chap-un.qmd", "html", "ocots-macros=../content/macros.tex")
        for expected in ("Théorème 1.1.2", "Essai.principal", "Lean v4.35.0", 'href="bibliographie.html#ref-livre"',
                         "code/experiments/essai.jl", 'hreflang="en"'):
            self.assertIn(expected, page)
        tex = render(self.root, "poly.qmd", "latex")
        self.assertIn("{thm:principal}\n\nPour tout objet", tex)
        self.assertIn("\\part{Une partie}", tex)
        # le TD inclut l'exercice du chapitre : entries donne son numéro dans le poly
        self.assertIn("label=exo:premier, note={Exercice 1.1.1 du poly}",
                      render(self.root, "td-1-enonce.qmd", "latex"))

    def test_la_recherche_le_lit(self):
        sections = [e["section"] for e in search_index.entries(self.assembly)]
        self.assertIn("Théorème 1.1.2 — Principal", sections)
        self.assertEqual(search_index.supports(self.example)["tp-1-python.html"]["title"],
                         "TP 1 — Un TP (Python)")

    def test_le_controle_des_numeros_le_lit(self):
        def check(number: str) -> int:
            aux = self.root / "poly.aux"
            aux.write_text("".join(
                f"\\newlabel{{{label}}}{{{{{number if label == 'thm:principal' else e['number']}}}"
                "{1}{}{}{}}\n" for label, e in self.example["entries"].items() if "number" in e))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return check_numbering.main(["", str(aux), str(EXAMPLE), "1-chap/chap.qmd"])
        self.assertEqual(check("1.1.2"), 0)
        self.assertEqual(check("9.9.9"), 1)

    def test_le_build_le_lit(self):
        # la page d'une figure est refaite quand le tracé ou les données de celle-ci changent
        with (mock.patch.object(host, "ROOT", self.root),
              mock.patch.object(host, "RENDER", self.root / "render"),
              mock.patch.object(build, "GLOBAL_INPUTS", [])):
            inputs = build.page_inputs("chap-un.qmd", self.example["bricks"], self.assembly)
        for name in ("content/figures/essai.tex", "content/figures/essai.ojs",
                     "code/experiments/essai.jl"):
            self.assertIn(self.root / name, inputs)


if __name__ == "__main__":
    if os.environ.get("OCOTS_UPDATE"):
        course = assemble("public", contract_course)
        EXAMPLE.write_text(json.dumps(produced(course), indent=1, ensure_ascii=False) + "\n")
        shutil.rmtree(course)
    else:
        unittest.main()
