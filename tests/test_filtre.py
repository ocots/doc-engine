"""Tests du filtre de rendu (render/filters/ocots.lua), sur un petit cours écrit ici
(tools/tests/course) : l'assembleur l'assemble dans un dossier temporaire, puis le pandoc de
Quarto rend ses pages avec le filtre, dans chaque format. Quarto est remplacé par une
fausse table `quarto` (tools/tests/quarto.lua) : le filtre n'en utilise que
quarto.doc.is_format.

Lancés par ./build test (ils appellent `quarto pandoc`).
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import search_index  # noqa: E402
from assembler import quarto  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
COURSE = Path(__file__).parent / "course"
FILTER = ROOT / "tools/render/filters/ocots.lua"
FAKE_QUARTO = Path(__file__).parent / "quarto.lua"
# a file of the course, or the source of a practical work in one programming language
INCLUDE = re.compile(r"\{\{< include (\.\./\S+|proglang/\S+) >\}\}")


def assemble_run(edition: str, change=None):
    """Le cours d'essai, assemblé dans un dossier temporaire : le résultat brut et sa racine."""
    root = Path(tempfile.mkdtemp(prefix="ocots-filtre-"))
    shutil.copytree(COURSE / "content", root / "content")
    if change:
        change(root / "content")
    (root / "render").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "render/_slides.yml", root / "render/_slides.yml")
    r = subprocess.run([sys.executable, str(ROOT / "tools/assembler/assemble.py"),
                        "--root", str(root), "--edition", edition],
                       capture_output=True, text=True, check=False)
    return r, root


def assemble(edition: str, change=None) -> Path:
    """Le cours d'essai, assemblé dans un dossier temporaire (avec les vues du dépôt) ;
    `change(content)` le modifie avant."""
    r, root = assemble_run(edition, change)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return root


def assembly_dir(root: Path) -> Path:
    """Le seul assemblage du cours d'essai (édition/langue)."""
    found = list((root / "out/internal/assembly").glob("*/*"))
    if len(found) != 1:
        raise RuntimeError(f"assemblages trouvés : {found}")
    return found[0]


def render(root: Path, page: str, to: str, *meta: str, options: tuple[str, ...] = ()) -> str:
    """Une page générée, ses inclusions faites, rendue par pandoc avec le filtre ; `meta` :
    des métadonnées de plus (« clé=valeur ») ; `options` : des options de pandoc. Ce que le filtre ajoute par
    quarto.doc.include_text est écrit dans root/includes.txt."""
    render_dir = root / "render"
    text = INCLUDE.sub(lambda m: (render_dir / m.group(1)).read_text(),
                       (render_dir / page).read_text())
    generated = (render_dir / "_quarto-generated.yml").read_text()
    match = re.search(r'^ocots-assembly: ("(?:[^"\\]|\\.)*")$', generated, re.MULTILINE)
    if not match:
        raise RuntimeError("ocots-assembly manque dans _quarto-generated.yml")
    assembly = json.loads(match.group(1))
    r = subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", to, *options,
                        "-M", f"ocots-assembly={assembly}",
                        *[a for m in meta for a in ("-M", m)],
                        "--lua-filter", str(FAKE_QUARTO)],
                       input=text, capture_output=True, text=True, cwd=render_dir,
                       env=dict(os.environ, OCOTS_FILTER=str(FILTER),
                                OCOTS_INCLUDES=str(root / "includes.txt")), check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stdout


# les deux éditions du cours d'essai, assemblées une fois pour tous les tests
ROOTS: dict[str, Path] = {}


class Cours:
    @staticmethod
    def root(edition: str) -> Path:
        if edition not in ROOTS:
            ROOTS[edition] = assemble(edition)
        return ROOTS[edition]


def tearDownModule():
    for root in ROOTS.values():
        shutil.rmtree(root, ignore_errors=True)


class TestNotationsInvalides(unittest.TestCase):
    def test_l_erreur_est_explicite_sans_traceback(self):
        def change(content):
            (content / "notations.toml").write_text('[[notation]]\nsymbol = "\\\\R"\n')

        r, root = assemble_run("public", change)
        try:
            self.assertEqual(r.returncode, 1)
            self.assertIn("entrée 1", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestPoly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tex = render(Cours.root("public"), "poly.qmd", "latex")

    def test_les_numeros_imposes(self):
        # la définition puis le théorème : \setcounter avant chaque boîte
        self.assertIn("\\setcounter{theorem}{0}\n\n\\begin{definition}{Objet}{def:objet}",
                      self.tex)
        self.assertIn("\\setcounter{theorem}{1}\n\n\\begin{theorem}{Principal}{thm:principal}",
                      self.tex)

    def test_les_renvois(self):
        # le nom et le numéro font un seul lien
        self.assertIn("\\hyperref[def:objet]{Définition~\\ref*{def:objet}}", self.tex)

    def test_qedhere_quand_la_preuve_finit_par_une_equation(self):
        # régression : le symbole de fin de preuve passait seul sur sa ligne
        self.assertRegex(self.tex, r"\\abs\{x\} = -x > 0\. \\qedhere\s*\\\]\s*\\end\{proof\}")

    def test_une_table_des_matieres_par_chapitre(self):
        # #73 : \minitoc juste après le titre de chaque chapitre (ici \section : le pandoc
        # d'essai n'applique pas top-level-division, que Quarto passe au rédacteur)
        self.assertIn("\\section{Un chapitre}\\label{chap:un}\n\n\\minitoc\n", self.tex)
        self.assertEqual(self.tex.count("\\minitoc"), 1)

    def test_le_corrige_apres_l_exercice(self):
        statement, solution = self.tex.split("\\solution", 1)
        self.assertIn("Montrer que \\(\\abs{x} \\ge x\\)", statement)
        self.assertNotIn("Réponse à la question 1", statement)
        self.assertIn("\\setcounter{question}{1}\n\n\\begin{question}\n\nRéponse à la question 2",
                      solution)
        self.assertIn("\\ocotsprintsolutions", self.tex)

    def test_the_solutions_have_a_heading_per_chapter_only_in_a_book(self):
        # without chapters, latex-template would write one heading, "Chapter 0"
        self.assertIn("\\ocotscollectsolutions[headings=chapter]\n", self.tex)
        article = render(Cours.root("public"), "poly.qmd", "latex", "top-level-division=section")
        self.assertIn("\\ocotscollectsolutions\n", article)

    def test_l_index_des_notions(self):
        # #74 : une définition marquée indexe sa page en gras ; l'index termine le poly
        self.assertIn("\\index{Objet|textbf}\\keyword{objet}", self.tex)
        self.assertIn("\\backmatter\n\n\\printindex", self.tex)
        self.assertNotIn("\\idxdef", self.tex)
        self.assertLess(self.tex.index("\\index{Objet|textbf}"),
                        self.tex.index("\\backmatter\n\n\\printindex"))

    def test_les_notations_sont_generees_depuis_leur_source_unique(self):
        generated = Cours.root("public") / "render/generated/notations.tex"
        self.assertTrue(generated.exists())
        text = generated.read_text()
        self.assertIn("\\chapter*{Notations}%", text)
        self.assertIn("\\notarow{\\R}{nombres réels}", text)
        self.assertIn("\\notarow{\\abs{x}}{valeur absolue de $x$}", text)


class TestGuillemets(unittest.TestCase):
    def test_the_spaces_inside_guillemets_do_not_break(self):
        # regression: a line of the lecture notes ended with a guillemet alone
        def change(content):
            chapter = content / "1-chap/chap.qmd"
            text = chapter.read_text()
            before = "Une phrase avant l'exercice."
            assert text.count(before) == 1
            chapter.write_text(text.replace(before, (
                "Dire « aussi près », « tend vers $0$ », « *penché* » et (« fin »). " + before)))
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        tex = " ".join(render(root, "poly.qmd", "latex").split())
        self.assertIn(r"Dire «~aussi près~», «~tend vers \(0\)~», «~\emph{penché}~» et "
                      "(«~fin~»).", tex)


class TestFrenchSpaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def change(content):
            chapter = content / "1-chap/chap.qmd"
            text = chapter.read_text()
            before = "Une phrase avant l'exercice."
            assert text.count(before) == 1
            chapter.write_text(text.replace(before, (
                "On a deux cas : $x$ ; « $y$ » ou *z* ? Non ! Avec `a : b`, $c : d$ et 1 :2. "
                + before)))
        cls.root = assemble("public", change)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def text(self, page, *meta):
        html = " ".join(render(self.root, page, "html", *meta).split(" "))
        return re.sub(r"<[^>]+>", "", html).replace("\n", " ").replace("&nbsp;", "\u00a0")

    def test_no_mark_starts_a_line_of_the_site(self):
        # regression: ":" was alone at the start of a line, on the home page of a course
        text = self.text("chap-un.qmd", "lang=fr")
        self.assertIn("deux cas\u00a0: x\u2060\u00a0; «\u00a0\u2060y\u2060\u00a0» ou z\u00a0? Non\u00a0! ", text)
        self.assertIn("a : b", text)  # neither code nor a formula
        self.assertIn("et 1 :2.", text)

    def test_english_has_none(self):
        self.assertIn("deux cas : x ; ", self.text("chap-un.qmd", "lang=en"))


class TestTd(unittest.TestCase):
    def test_l_enonce_sans_corrige(self):
        root = Cours.root("dev")
        tex = render(root, "td-1-enonce.qmd", "latex")
        self.assertIn("\\begin{exercise}[label=exo:premier, note={Exercice 1.1.1 du poly}]", tex)
        self.assertNotIn("Réponse", tex)

    def journal(self, known: bool, page: str) -> str:
        """L'en-tête d'un TD d'un cours qui a un site, avec un template qui connaît ou non
        la notice des TD."""
        def change(content):
            meta = content / "metadata.toml"
            meta.write_text('site = "https://org.github.io/cours"\n' + meta.read_text())
            if known:
                carrier = content.parent / "template/tex/carrier/ocots-carrier-article.sty"
                carrier.parent.mkdir(parents=True)
                carrier.write_text("\\newcommand{\\notice}[1]{}\n")
        root = assemble("dev", change)
        try:
            return (root / "render" / page).read_text().split("\n---\n")[0]
        finally:
            shutil.rmtree(root)

    def test_le_journal_dans_le_pied_de_page(self):
        # #127 : le lien quitte la ligne sous le titre, dans l'énoncé et dans le corrigé
        link = "[journal des versions](https://org.github.io/cours/journal.html)"
        for page in ("td-1-enonce.qmd", "td-1-corrige.qmd"):
            front = self.journal(True, page)
            self.assertIn(f'\nnotice: "{link}"', front)
            status = next(l for l in front.splitlines() if l.startswith("work-status:"))
            self.assertNotIn("journal", status)
            self.assertIn("2026-2027", status)

    def test_le_journal_reste_sous_le_titre_sans_notice(self):
        front = self.journal(False, "td-1-enonce.qmd")
        self.assertNotIn("\nnotice:", front)
        self.assertRegex(front, r"work-status: .*journal des versions")

    def test_le_gabarit_pose_la_notice_avant_le_titre(self):
        tpl = Path(__file__).parents[2] / "tools/render/templates/td.latex"

        def run(*meta):
            return subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", "latex", "-s",
                                   "--template", str(tpl), "-M", "title=T", *meta],
                                  input="x", capture_output=True, text=True, check=True).stdout
        self.assertIn("\\notice{NOTICECHECK}\n", run("-M", "notice=NOTICECHECK")
                      .partition("\\maketitle")[0])
        self.assertNotIn("\\notice", run())

    def test_le_corrige_apres_chaque_question(self):
        tex = render(Cours.root("dev"), "td-1-corrige.qmd", "latex")
        self.assertRegex(tex, r"(?s)Montrer que \\\(\\abs\{x\} \\ge x\\\)\.\s*\\end\{question\}"
                              r"\s*\\begin\{correction\}\s*Réponse à la question 1")
        self.assertIn("Manipuler la Définition 1.1.1 du poly", tex)

    def test_l_edition_publique_n_a_pas_le_corrige(self):
        # le TD ne publie pas ses corrigés : ni PDF corrigé, ni réponses sur sa page
        root = Cours.root("public")
        self.assertFalse((root / "render/td-1-corrige.qmd").exists())
        self.assertNotIn("Réponse", render(root, "td-1.qmd", "html"))


class TestSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = render(Cours.root("public"), "chap-un.qmd", "html")

    def test_le_corrige_replie_avec_son_exercice(self):
        self.assertIn('data-solution-of="exo:premier"', self.html)
        self.assertIn("<summary>Corrigé</summary>", self.html)

    def test_les_preuves_en_onglets(self):
        self.assertIn('class="panel-tabset" data-group="proof"', self.html)

    def test_pas_de_lien_vers_le_transparent(self):
        # régression : l'icône « transparent » ne doit plus revenir sur les énoncés
        # ni dans les légendes ; le lien par chapitre reste dans « Ce chapitre ailleurs »
        self.assertNotIn("ocots-slide-link", self.html)
        self.assertNotIn('href="slides.html#/slide-thm-principal"', self.html)
        self.assertNotIn('href="slides.html#/slide-fig-essai"', self.html)


class TestShortSolution(unittest.TestCase):
    """The first answer of the exercise has a short version, the second has one version."""

    @classmethod
    def setUpClass(cls):
        def change(content):
            f = content / "1-chap/chap.qmd"
            text = f.read_text()
            old = "   Réponse à la question 1.\n"
            assert old in text
            f.write_text(text.replace(old, '''\
   ::::: {variant="short"}
   Courte 1.
   :::::
   ::::: {variant="full"}
   Complète 1.
   :::::
'''))
        cls.root = assemble("dev", change)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_the_poly_has_the_full_version(self):
        tex = render(self.root, "poly.qmd", "latex")
        self.assertIn("Complète 1.", tex)
        self.assertIn("Réponse à la question 2.", tex)
        self.assertNotIn("Courte 1.", tex)

    def test_the_tutorial_has_the_short_version(self):
        tex = render(self.root, "td-1-corrige.qmd", "latex")
        self.assertRegex(tex, r"\\begin\{correction\}\s*Courte 1\.")
        self.assertIn("Réponse à la question 2.", tex)
        self.assertNotIn("Complète 1.", tex)

    def test_the_site_has_both_in_tabs(self):
        for page in ("chap-un.qmd", "td-1.qmd"):
            html = render(self.root, page, "html")
            self.assertEqual(html.count('class="panel-tabset" data-group="solution"'), 1, page)
            self.assertLess(html.index("Courte 1."), html.index("Complète 1."))
            # an answer with one version is written once, without tabs
            self.assertEqual(html.count("Réponse à la question 2."), 1, page)

    def test_the_statement_has_none(self):
        tex = render(self.root, "td-1-enonce.qmd", "latex")
        self.assertNotIn("Courte 1.", tex)
        self.assertNotIn("Complète 1.", tex)


class TestFigureAgrandie(unittest.TestCase):
    # la figure statique s'ouvre dans la visionneuse de Quarto (classe lightbox) sur le
    # site, pas dans les transparents
    IMG = 'src="generated/essai.svg" class="ocots-figure-img'

    def test_sur_le_site(self):
        html = render(Cours.root("public"), "chap-un.qmd", "html")
        self.assertIn(self.IMG + ' lightbox"', html)

    def test_pas_dans_les_transparents(self):
        html = render(Cours.root("public"), "slides.qmd", "revealjs")
        self.assertIn(self.IMG + '"', html)
        self.assertNotIn("lightbox", html)


def avec_fabrication(content: Path) -> None:
    """La figure d'essai avec sa version interactive, ses données et le script qui les écrit."""
    root = content.parent
    (content / "figures/essai.tex").write_text(
        "\\begin{tikzpicture}\\begin{axis}\n"
        "\\addplot table[col sep=comma] {essai-points.csv};\n"
        "\\end{axis}\\end{tikzpicture}\n")
    (content / "figures/essai.ojs").write_text(
        'essaiPoints = FileAttachment("essai-points.csv").csv()\n')
    (root / "data").mkdir()
    (root / "data/essai-points.csv").write_text("x,y\n0,0\n1,1\n2,4\n")
    (root / "code/experiments").mkdir(parents=True)
    (root / "code/experiments/essai.jl").write_text('# écrit data/essai-points.csv\n')


class TestUneSeuleVersion(unittest.TestCase):
    # #63 : sur le site, une figure qui a une version interactive ne montre qu'elle (plus
    # d'onglets « Interactive / Statique ») ; les transparents aussi
    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public", avec_fabrication)
        cls.html = render(cls.root, "chap-un.qmd", "html")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_l_interactive_seule(self):
        self.assertIn('class="ocots-interactive"', self.html)
        self.assertNotIn('data-group="figure"', self.html)
        self.assertNotIn('src="generated/essai.svg"', self.html)

    def test_la_statique_sans_version_interactive(self):
        html = render(Cours.root("public"), "chap-un.qmd", "html")
        self.assertIn('src="generated/essai.svg"', html)
        self.assertNotIn('data-group="figure"', html)


class TestCoulisses(unittest.TestCase):
    # #63 : la fabrication d'une figure derrière un bouton « Coulisses » : l'expérience, les
    # données (liens), le code du tracé (la version affichée d'abord) ; plus de tiroir « Code »
    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public", avec_fabrication)
        cls.html = render(cls.root, "chap-un.qmd", "html")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def figure(self, html: str) -> str:
        start = html.index('id="fig:essai"')
        return html[start:html.index('<summary>Coulisses</summary>', start) + 4000]

    def test_le_bouton_replie_sous_la_legende(self):
        fig = self.figure(self.html)
        self.assertIn('<details class="ocots-making-of"><summary>Coulisses</summary>', fig)
        self.assertLess(fig.index("ocots-caption"), fig.index("ocots-making-of"))
        self.assertNotIn("ocots-code", self.html)
        self.assertNotIn('<details class="ocots-making-of" open', self.html)

    def test_les_trois_parties_dans_l_ordre(self):
        fig = self.figure(self.html)
        titres = re.findall(r'<p class="ocots-making-of-title">([^<]+)</p>', fig)
        self.assertEqual(titres, ["Expérience", "Données", "Tracé"])
        self.assertIn("code/experiments/essai.jl", fig)

    def test_les_donnees_a_telecharger(self):
        self.assertIn('<a href="generated/data/essai-points.csv" download>essai-points.csv</a> '
                      '<span class="ocots-making-of-rows">3 lignes</span>', self.html)

    def test_une_seule_ligne_au_singulier(self):
        def une_ligne(content: Path) -> None:
            avec_fabrication(content)
            (content.parent / "data/essai-points.csv").write_text("x,y\n0,0\n")
        root = assemble("public", une_ligne)
        try:
            html = render(root, "chap-un.qmd", "html")
        finally:
            shutil.rmtree(root, ignore_errors=True)
        self.assertIn('<span class="ocots-making-of-rows">1 ligne</span>', html)

    def test_le_trace_affiche_d_abord(self):
        fig = self.figure(self.html)
        self.assertIn('data-group="drawing"', fig)
        self.assertLess(fig.index("Interactive (Observable JS)"), fig.index("Imprimée (pgfplots)"))

    def test_une_figure_sans_donnees(self):
        html = render(Cours.root("public"), "chap-un.qmd", "html")
        fig = self.figure(html)
        self.assertIn("Ni expérience ni données : la figure trace des formules.", fig)
        titres = re.findall(r'<p class="ocots-making-of-title">([^<]+)</p>', fig)
        self.assertEqual(titres, ["Tracé"])
        self.assertNotIn('data-group="drawing"', fig)

    def test_pas_dans_les_transparents(self):
        html = render(self.root, "slides.qmd", "revealjs")
        self.assertNotIn("ocots-making-of", html)

    def test_en_anglais(self):
        def anglais(content: Path) -> None:
            avec_fabrication(content)
            meta = content / "metadata.toml"
            meta.write_text(meta.read_text().replace('language = "fr"', 'language = "en"'))
        root = assemble("public", anglais)
        try:
            html = render(root, "chap-un.qmd", "html")
        finally:
            shutil.rmtree(root, ignore_errors=True)
        self.assertIn("<summary>Behind the scenes</summary>", html)
        self.assertEqual(re.findall(r'<p class="ocots-making-of-title">([^<]+)</p>', html),
                         ["Experiment", "Data", "Drawing"])
        self.assertIn('<span class="ocots-making-of-rows">3 rows</span>', html)


class TestTitres(unittest.TestCase):
    # le titre d'une page en deux temps (« Chapitre 1 », puis le titre), hors de « Sur
    # cette page » ; plus de barre d'outils dans la page (revue de style, lot 3)
    def test_le_chapitre(self):
        html = render(Cours.root("public"), "chap-un.qmd", "html")
        self.assertIn('<div class="ocots-kicker">\nChapitre 1\n</div>\n'
                      '<h1 id="chap:un" class="ocots-page-title">Un chapitre</h1>', html)
        # les sections gardent leur numéro, et sont des titres de pandoc
        self.assertRegex(html, r'<span\s+class="ocots-secnum">1\.1</span> Une section')
        self.assertNotIn("ocots-toolbar", html)

    def test_le_td(self):
        html = render(Cours.root("public"), "td-1.qmd", "html")
        self.assertIn('<div class="ocots-kicker">\nTD 1\n</div>\n<h1 id="td:1" '
                      'class="ocots-page-title">', html)
        self.assertNotIn("TD 1. ", html)

    def test_le_selecteur_des_langages_du_tp_a_droite_du_titre(self):
        # #47 : les logos des langages sont sur la ligne du titre, à sa droite
        root = Cours.root("public")
        page = (root / "render/td-1.qmd").read_text()
        head, sep, body = page.partition("-->\n")
        (root / "render/langages.qmd").write_text(
            head + sep + "\n::: {.ocots-tp-langs}\nLes langages.\n:::\n" + body)
        html = render(root, "langages.qmd", "html")
        row = html[html.index('<div class="ocots-title-row">'):]
        self.assertLess(row.index('class="ocots-kicker"'), row.index('class="ocots-page-title"'))
        self.assertLess(row.index('class="ocots-page-title"'), row.index("Les langages."))
        self.assertLess(row.index("Les langages."), row.index("</div>\n</div>"))

    def test_pas_dans_le_pdf(self):
        tex = render(Cours.root("public"), "poly.qmd", "latex")
        self.assertNotIn("ocots-kicker", tex)
        self.assertIn("\\section{Un chapitre}\\label{chap:un}", tex)

class TestMenu(unittest.TestCase):
    # le menu en groupes : le cours, les TD, puis ses ressources par usage (de quoi retrouver,
    # de quoi travailler, ce qu'on sait du cours lui-même) ; la marque mène à l'accueil
    MENU = """\
      - section: "Cours"
        contents:
          - href: chap-un.qmd
            text: "1 Un chapitre"
      - section: "Travaux dirigés"
        contents:
          - href: td-1.qmd
            text: "TD 1 - Un TD"
      - text: "---"
      - section: "Repères"
        contents:
          - href: sommaire.qmd
            text: "Table des matières"
          - href: notations.qmd
            text: "Notations"
          - href: index-notions.qmd
            text: "Index des notions"
      - text: "---"
      - section: "Ressources"
        contents:
          - href: poly.pdf
            text: "Polycopié (PDF)"
          - href: slides.qmd
            text: "Transparents"
      - section: "À propos"
        contents:
          - href: journal.qmd
            text: "Journal des versions"
          - href: apropos.qmd
            text: "Comment ce cours est fait"
"""

    def generated(self, root: Path) -> str:
        return (root / "render/_quarto-generated.yml").read_text()

    def test_les_groupes(self):
        self.assertIn("    contents:\n" + self.MENU + "ocots-assembly:",
                      self.generated(Cours.root("public")))

    def test_le_titre_court_d_un_td_ou_d_un_tp_au_menu(self):
        def change(content):
            TestAilleurs.avec_tp(content)
            p = content / "structure.toml"
            p.write_text(p.read_text().replace(
                'id = "td:1"\n', 'id = "td:1"\nshort = "Court"\n', 1))
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        yml = self.generated(root)
        self.assertIn('text: "TD 1 - Court"', yml)
        self.assertIn('text: "TP 1 - Un TP"', yml)

    def test_un_groupe_vide_n_est_pas_au_menu(self):
        # ni notations, ni référence citée, ni mot d'index : « Repères » ne garde que la table des matières
        def change(content):
            (content / "notations.toml").unlink()
            path = content / "1-chap/chap.qmd"
            path.write_text(re.sub(r"\.idx(def)?\b", ".mot", path.read_text()))
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        yml = self.generated(root)
        self.assertNotIn("notations", yml)
        self.assertNotIn("index-notions", yml)
        self.assertLess(yml.index('"Repères"'), yml.index('"Ressources"'))
        self.assertLess(yml.index('"Ressources"'), yml.index('"À propos"'))

    def test_l_assemblage_de_l_edition_et_de_la_langue(self):
        self.assertIn('ocots-assembly: "../out/internal/assembly/public/fr"',
                      self.generated(Cours.root("public")))

    def test_le_titre_court_dans_la_barre(self):
        yml = self.generated(Cours.root("public"))
        self.assertIn('website:\n  title: "Essai"\n', yml)
        self.assertNotIn("logo", yml)

    def test_l_auteur_dans_chaque_page(self):
        # #102 : `<meta name="author">` dans chaque page du site, que le pied de page
        # d'ocots-style lit ; `author-meta` et non `author`, qui l'afficherait sous le titre
        yml = self.generated(Cours.root("public"))
        self.assertIn('\nauthor-meta: "Auteur"\n', yml)
        self.assertNotIn("\nauthor:", yml)

    def test_la_licence_dans_chaque_page(self):
        # #106 : <link rel="license"> dans l'en-tête de chaque page ; rien sans [license]
        self.assertNotIn("rel=", self.generated(Cours.root("public")))
        url = "https://creativecommons.org/licenses/by/4.0/"

        def license(content):
            meta = content / "metadata.toml"
            meta.write_text(meta.read_text() + f'\n[license]\nname = "CC BY 4.0"\nurl = "{url}"\n')
            (content.parent / "LICENSE.md").write_text(f"[CC BY 4.0]({url})")
        root = assemble("public", license)
        try:
            self.assertIn("format:\n  html:\n    include-in-header:\n      - text: "
                          f'"<link rel=\\"license\\" href=\\"{url}\\" title=\\"CC BY 4.0\\">"\n',
                          self.generated(root))
        finally:
            shutil.rmtree(root)

    def test_le_logo(self):
        def logo(content):
            (content / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
            meta = content / "metadata.toml"
            meta.write_text('logo = "logo.svg"\n' + meta.read_text())
        root = assemble("public", logo)
        try:
            self.assertIn('  navbar:\n    logo: "generated/logo.svg"\n', self.generated(root))
            self.assertTrue((root / "render/generated/logo.svg").is_file())
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_un_logo_absent_est_refuse(self):
        def logo(content):
            meta = content / "metadata.toml"
            meta.write_text('logo = "absent.svg"\n' + meta.read_text())
        with self.assertRaises(RuntimeError) as e:
            assemble("public", logo)
        self.assertIn("no file content/absent.svg", str(e.exception))


class TestTitresComplets(unittest.TestCase):
    # précédent / suivant : le titre complet de chaque page, en JSON dans la page, que le
    # script d'ocots-style (chrome.html) met à la place du texte du menu (revue de style)
    TITRES = re.compile(r'<script type="application/json" id="ocots-page-titles">(.*?)</script>')

    def titres(self, page: str, to: str = "html") -> list[str]:
        return self.TITRES.findall(render(Cours.root("public"), page, to))

    def test_dans_chaque_page_du_site(self):
        for page in ("chap-un.qmd", "td-1.qmd", "index.qmd"):
            found = self.titres(page)
            self.assertEqual(len(found), 1, page)
            self.assertEqual(json.loads(found[0]), {"chap-un.html": "Chapitre 1 · Un chapitre",
                                                    "td-1.html": "TD 1 · Un TD"})

    def test_ni_dans_les_transparents_ni_dans_le_pdf(self):
        self.assertEqual(self.titres("slides.qmd", "revealjs"), [])
        self.assertNotIn("ocots-page-titles", render(Cours.root("public"), "poly.qmd", "latex"))


class TestProposerOuSignaler(unittest.TestCase):
    # ce qu'il faut au bouton « Proposer ou signaler » (demo-course.dev#213), en JSON dans la
    # page : le script d'ocots-style (explorer.html) en fait le bouton et l'adresse de l'issue
    DONNEES = re.compile(r'<script type="application/json" id="ocots-discuss">(.*?)</script>')

    @classmethod
    def setUpClass(cls):
        def change(content):
            p = content / "metadata.toml"
            p.write_text('repository = "o/c"\nsite = "https://exemple.org/c"\n' + p.read_text())

        cls.cours = assemble("public", change)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.cours, ignore_errors=True)

    def donnees(self, page: str) -> dict:
        found = self.DONNEES.findall(render(self.cours, page, "html"))
        self.assertEqual(len(found), 1, page)
        return json.loads(found[0])

    def test_les_enonces_de_la_page(self):
        d = self.donnees("chap-un.qmd")
        self.assertEqual(d["page"], "https://exemple.org/c/chap-un.html")
        self.assertIn("template=1-erreur.yml", d["forms"]["error"])
        self.assertEqual(d["items"]["thm:principal"]["name"], "Théorème 1.1.2")
        self.assertEqual(d["items"]["thm:principal"]["title"], "Principal")

    def test_chaque_cle_est_une_ancre_de_la_page(self):
        for page in ("chap-un.qmd", "td-1.qmd"):
            sortie = render(self.cours, page, "html")
            cles = self.donnees(page)["items"]
            self.assertTrue(cles)
            for cle in cles:
                self.assertIn(f'id="{cle}"', sortie, page)

    def test_une_page_sans_enonce(self):
        self.assertNotIn("items", self.donnees("index.qmd"))

    def test_ni_sans_depot_public_ni_hors_du_site(self):
        self.assertNotIn("ocots-discuss", render(Cours.root("public"), "chap-un.qmd", "html"))
        self.assertNotIn("ocots-discuss", render(self.cours, "slides.qmd", "revealjs"))
        self.assertNotIn("ocots-discuss", render(self.cours, "poly.qmd", "latex"))


class TestAilleurs(unittest.TestCase):
    # « Ce chapitre ailleurs » sous « Sur cette page » : le polycopié et les transparents,
    # par les other-links de Quarto (revue de style, D4)
    LIENS = """\
other-links:
  - text: "Polycopié (PDF)"
    href: "poly.pdf#nameddest=chap:un"
    icon: file-earmark-pdf
  - text: "Transparents"
    href: "slides.html#/{ancre}"
    icon: easel
language:
  other-links-title: "Ce chapitre ailleurs"
---
"""

    @staticmethod
    def sans_transparents(content):
        p = content / "structure.toml"
        p.write_text(p.read_text().replace('slides = "1-chap/chap.slides.qmd"\n', ""))

    @staticmethod
    def avec_tp(content):
        folder = content / "tp/tp1"
        folder.mkdir(parents=True)
        (folder / "tp1.qmd").write_text("# Un TP {#tp:1}\n\nUn énoncé.\n")
        p = content / "structure.toml"
        p.write_text(p.read_text() + '\n[[tp]]\nid = "tp:1"\n'
                     'file = "tp/tp1/tp1.qmd"\nstatus = "published"\n')
        meta = content / "metadata.toml"
        meta.write_text('repository = "o/c"\n' + meta.read_text())

    @staticmethod
    def avec_page_du_poly(content):
        aux = content.parent / "out/internal/assembly/public/fr/poly.aux"
        aux.parent.mkdir(parents=True)
        aux.write_text("\\newlabel{chap:un}{{1}{7}{Un chapitre}{chapter.1}{}}\n")

    @classmethod
    def avec_page_du_poly_et_un_brouillon(cls, content):
        cls.avec_page_du_poly(content)
        pdf = content.parent / "out/fr/pdf/poly-drafts.pdf"
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF")

    def test_le_chapitre(self):
        root = Cours.root("public")
        page = (root / "render/chap-un.qmd").read_text()
        self.assertIn(self.LIENS.format(ancre="slides-chap-un"), page)
        # l'ancre est celle du transparent qui ouvre le chapitre
        self.assertIn('<section id="slides-chap-un"', render(root, "slides.qmd", "revealjs"))

    def test_la_page_du_polycopie(self):
        root = assemble("public", self.avec_page_du_poly)
        try:
            page = (root / "render/chap-un.qmd").read_text()
            liens = self.LIENS.format(ancre="slides-chap-un").replace(
                'text: "Polycopié (PDF)"', 'text: "Polycopié, p. 7"')
            self.assertIn(liens, page)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_page_in_the_pdf_file(self):
        # the printed numbers start again at 1 after the front matter: both, when they differ
        for place, text in (("13", "Polycopié, p. 7 (13 du PDF)"), ("7", "Polycopié, p. 7")):
            def with_place(content, place=place):
                self.avec_page_du_poly(content)
                aux = content.parent / "out/internal/assembly/public/fr/poly.aux"
                aux.write_text(aux.read_text() + f"\\ocotspdfpage{{chap:un}}{{{place}}}\n")
            root = assemble("public", with_place)
            try:
                self.assertIn(f'text: "{text}"', (root / "render/chap-un.qmd").read_text())
            finally:
                shutil.rmtree(root, ignore_errors=True)

    def test_la_page_du_polycopie_dans_la_relecture(self):
        root = assemble("dev", self.avec_page_du_poly)
        try:
            page = (root / "render/chap-un.qmd").read_text()
            self.assertIn('text: "Polycopié, p. 7"', page)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_la_relecture_ne_prend_pas_la_page_publique_dun_brouillon(self):
        root = assemble("dev", self.avec_page_du_poly_et_un_brouillon)
        try:
            page = (root / "render/chap-un.qmd").read_text()
            self.assertIn('text: "Polycopié (PDF)"', page)
            self.assertNotIn('text: "Polycopié, p. 7"', page)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_un_chapitre_sans_transparents_a_lui(self):
        root = assemble("public", self.sans_transparents)
        try:
            page = (root / "render/chap-un.qmd").read_text()
            self.assertIn(self.LIENS.format(ancre="chap:un"), page)
            self.assertIn('<section id="chap:un"', render(root, "slides.qmd", "revealjs"))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_le_td(self):
        root = Cours.root("public")
        page = (root / "render/td-1.qmd").read_text()
        self.assertIn("""\
other-links:
  - text: "Énoncé (PDF)"
    href: "td-1-enonce.pdf"
    icon: file-earmark-pdf
language:
  other-links-title: "Ce TD ailleurs"
---
""", page)
        self.assertNotIn("td-1-corrige.pdf", page)

    def test_le_corrige_du_td_dans_l_edition_des_enseignants(self):
        page = (Cours.root("dev") / "render/td-1.qmd").read_text()
        self.assertIn("""\
  - text: "Corrigé (PDF)"
    href: "td-1-corrige.pdf"
    icon: file-earmark-pdf
""", page)

    def test_le_tp(self):
        root = assemble("public", self.avec_tp)
        try:
            # #47 : sans déclaration, un TP est en Julia seul, suffixé comme les autres ;
            # Binder et Colab pour chaque langage
            page = (root / "render/tp-1-julia.qmd").read_text()
            self.assertIn("""\
other-links:
  - text: "Archive (notebook et fichiers)"
    href: "tp-1-julia.zip"
    icon: file-earmark-zip
  - text: "Ouvrir dans Binder"
    href: "https://mybinder.org/v2/gh/o/c/HEAD?labpath=tp/tp-1-julia/tp-1-julia.ipynb"
    icon: box-arrow-up-right
  - text: "Ouvrir dans Colab"
    href: "https://colab.research.google.com/github/o/c/blob/main/tp/tp-1-julia/tp-1-julia.ipynb"
    icon: box-arrow-up-right
language:
  other-links-title: "Ce TP ailleurs"
---
""", page)
            # the notebook alone misses the files beside it: only the archive is offered
            self.assertNotIn('href: "tp-1-julia.ipynb"', page)
            # plus de boutons sous le titre : les liens sont à droite
            self.assertNotIn('ocots-tp-links', page)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_ni_l_accueil_ni_le_journal(self):
        root = Cours.root("public")
        for page in ("index.qmd", "journal.qmd"):
            self.assertNotIn("other-links", (root / "render" / page).read_text(), page)


class TestRessources(unittest.TestCase):
    """Les pages de ressources du site (#120) et la bibliographie du poly : ce que l'assembleur
    calcule (numéros des références, ancres de l'index) est ce que le filtre écrit."""

    @classmethod
    def setUpClass(cls):
        def change(content):
            (content / "references.bib").write_text(
                "@book{zeta2001, author = {Zeta, Zoe}, title = {Livre}, year = {2001}}\n"
                "@book{alpha1999, author = {Alpha, Ann}, title = {Manuel}, year = {1999}}\n")
            for name, text in (
                    ("1-chap/chap.qmd", "Voir [@zeta2001, chap. 2] et [@alpha1999; @zeta2001].\n\n"
                     "Un [mot *très [rare]{.idx entry=\"Rare\"}*]{.idx entry=\"Mot\"}.\n"),
                    ("td/td1.qmd", "Voir [@alpha1999].\n")):
                path = content / name
                path.write_text(path.read_text() + "\n" + text)
        cls.root = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.chap = render(cls.root, "chap-un.qmd", "html")
        cls.tex = render(cls.root, "poly.qmd", "latex")

    def test_les_citations_du_site(self):
        link = '<a href="bibliographie.html#ref-{}" class="ocots-ref">{}</a>'
        zeta, alpha = link.format("zeta2001", 2), link.format("alpha1999", 1)
        text = self.chap.replace("\n", " ")
        self.assertIn(f"[{zeta}, chap. 2]", text.replace("\u00a0", " "))
        self.assertIn(f"[{alpha}, {zeta}]", text)

    def test_la_page_de_bibliographie(self):
        html = render(self.root, "bibliographie.qmd", "html")
        self.assertLess(html.index('id="ref-alpha1999"'), html.index('id="ref-zeta2001"'))
        self.assertIn("[1]", html)
        self.assertEqual(html.count('id="refs"'), 1)

    def test_le_poly_bibliographie_puis_index(self):
        self.assertIn("\\citeproc{ref-alpha1999}{1}", self.tex)
        order = [self.tex.index(x) for x in
                 ("\\backmatter", "*{Bibliographie}\\label", "\\markboth{Bibliographie}",
                  "\\begin{CSLReferences}", "\\bibitem[\\citeproctext]{ref-alpha1999}",
                  "\\printindex")]
        self.assertEqual(order, sorted(order))
        self.assertEqual(self.tex.count("\\backmatter"), 1)

    def test_un_td_renvoie_au_poly(self):
        # le PDF d'un TD n'a pas de bibliographie : le numéro, sans lien
        tex = render(self.root, "td-1-enonce.qmd", "latex")
        self.assertIn("{[}1{]} du poly", tex)
        self.assertNotIn("citeproc", tex)

    def test_chaque_lien_de_l_index_a_son_ancre(self):
        page = (self.root / "render/index-notions.qmd").read_text()
        links = re.findall(r"\]\(([^)#]+)#([^)]+)\)", page)
        self.assertEqual(len(links), 3)
        for href, anchor in links:
            self.assertEqual(href, "chap-un.html")
            self.assertEqual(self.chap.count(f'id="{anchor}"'), 1, anchor)
        # une marque dans une autre : l'extérieure d'abord, comme l'assembleur
        self.assertRegex(self.chap, r'id="idx-2"[^>]*>mot')
        self.assertRegex(self.chap, r'id="idx-3"[^>]*>rare')

    def test_le_menu(self):
        yml = (self.root / "render/_quarto-generated.yml").read_text()
        order = [yml.index(f"href: {p}.qmd") for p in
                 ("notations", "bibliographie", "index-notions", "slides", "journal")]
        self.assertEqual(order, sorted(order))

    def test_une_ressource_vide_n_a_pas_de_page(self):
        root = Cours.root("public")  # son references.bib est vide
        self.assertFalse((root / "render/bibliographie.qmd").exists())
        self.assertNotIn("bibliographie", (root / "render/_quarto-generated.yml").read_text())
        self.assertNotIn("Bibliographie", render(root, "poly.qmd", "latex"))

    def test_une_reference_et_un_renvoi_ensemble_sont_refuses(self):
        def change(content):
            (content / "references.bib").write_text("@book{a, title = {A}, year = {2000}}\n")
            path = content / "1-chap/chap.qmd"
            path.write_text(path.read_text() + "\nVoir [@a; @thm:principal].\n")
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("1-chap/chap.qmd: a reference and a cross-reference in the same brackets: "
                      "@a; @thm:principal", r.stderr)

    def test_a_reference_after_a_cross_reference(self):
        # regression: pandoc makes one citation of both, and the build stopped
        def change(content):
            (content / "references.bib").write_text(
                "@book{a, title = {A}, year = {2000}}\n@book{b, title = {B}, year = {2001}}\n")
            path = content / "1-chap/chap.qmd"
            path.write_text(path.read_text() + "\nPar le @thm:principal [@a, chap. 2; @b], et fin.\n")
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        page = render(root, "chap-un.qmd", "html")
        self.assertRegex(page, r'Théorème\s1\.1\.2</a>\s\[<a[^>]*>1</a>,\schap\.\s2;\s<a[^>]*>2</a>\],\set\sfin')
        self.assertRegex(render(root, "poly.qmd", "latex"),
                         r"\\ref\*\{thm:principal\}\}\s\{\[\}\\citeproc\{ref-a\}\{1\}")


class TestBibliographyEntries(unittest.TestCase):
    """The layout of an entry: three lines on the site, one in the PDF."""

    @classmethod
    def setUpClass(cls):
        def change(content):
            (content / "references.bib").write_text(
                "@article{doi, author = {Alpha, Ann}, title = {{With DOI}}, journal = {Revue}, "
                "volume = {3}, year = {1999}, doi = {10.1000/xyz}}\n"
                "@book{plain, author = {Beta, Bob}, title = {{Without address}}, year = {2000}}\n"
                "@book{url, title = {{No author}}, year = {2001}, url = {https://example.org/x}}\n")
            path = content / "1-chap/chap.qmd"
            path.write_text(path.read_text() + "\nVoir [@doi; @plain; @url].\n")
        cls.root = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.html = " ".join(render(cls.root, "bibliographie.qmd", "html").split())
        cls.tex = " ".join(render(cls.root, "poly.qmd", "latex").split())

    def entry(self, key: str) -> str:
        return self.html.split(f'id="ref-{key}"')[1].split('id="ref-')[0]

    def test_the_title_comes_first_and_leads_to_the_doi(self):
        entry = self.entry("doi")
        order = [entry.index(f'class="ocots-bib-{x}"') for x in ("title", "authors", "details")]
        self.assertEqual(order, sorted(order))
        self.assertRegex(entry, r'ocots-bib-title"><a href="https://doi\.org/10\.1000/xyz"[^>]*>.*With DOI')
        self.assertEqual(entry.count('href="https://doi.org/10.1000/xyz"'), 2)

    def test_the_title_leads_to_the_url_without_a_doi(self):
        entry = self.entry("url")  # and without an author, no empty line
        self.assertRegex(entry, r'ocots-bib-title"><a href="https://example\.org/x"')
        self.assertNotIn("ocots-bib-authors", entry)

    def test_without_an_address_no_link(self):
        entry = self.entry("plain")
        self.assertIn("Without address", entry)
        self.assertNotIn("<a ", entry)

    def test_the_pdf_keeps_one_line(self):
        self.assertRegex(self.tex, r"A\. Alpha, .*With DOI.*, \\emph\{Revue\} 3, 1999, "
                         r"DOI~\\href\{https://doi\.org/10\.1000/xyz\}\{10\.1000/xyz\}\.")
        self.assertNotIn("CSLBlock", self.tex)
        self.assertNotIn("CSLIndent", self.tex.split("\\begin{CSLReferences}")[1])


class TestSubsections(unittest.TestCase):
    """A reference to a title of level 3."""

    @classmethod
    def setUpClass(cls):
        def change(content):
            path = content / "1-chap/chap.qmd"
            path.write_text(path.read_text()
                            + "\n### Une première\n\nUn texte.\n"
                            + "\n### À part {.unnumbered}\n\nUn texte.\n"
                            + "\n### Le prix de $x^2$ {#sec:prix}\n\nUn texte, voir la @sec:prix.\n")
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text(slides.read_text() + "\n### Un renvoi\n\nVoir la @sec:prix.\n")
        cls.root = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)

    def test_the_pdf_gives_its_number(self):
        entry = json.loads((assembly_dir(self.root) / "numbering.json").read_text())["entries"]["sec:prix"]
        self.assertEqual(entry["number"], "1.1.2")  # the title without a label counts
        tex = render(self.root, "poly.qmd", "latex")
        self.assertIn("\\hyperref[sec:prix]{Section~\\ref*{sec:prix}}", tex)
        self.assertIn("\\setcounter{subsection}{1}", tex)

    def test_the_site_gives_its_title(self):
        page = render(self.root, "chap-un.qmd", "html").replace("\n", " ")
        self.assertRegex(page, r'<a href="#sec:prix"[^>]*>Section\u00a0«\u00a0Le prix de '
                               r'<span class="math inline">[^»]*</span>\u00a0»</a>')
        self.assertNotIn("1.1.2</span> Le prix", page)

    def test_the_slides(self):
        self.assertRegex(render(self.root, "slides.qmd", "revealjs").replace("\n", " "),
                         r'<a href="chap-un.html#sec:prix"[^>]*>Section\u00a0«\u00a0Le prix de ')
        self.assertIn("Voir la Section 1.1.2",
                      render(self.root, "transparents-16x9.qmd", "latex").replace("\u00a0", " "))


class TestTransparents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = render(Cours.root("public"), "slides.qmd", "revealjs")

    def test_les_elements(self):
        for cls_ in ("ocots-opening", "ocots-invite-prompt", "ocots-flash", "ocots-idea",
                     'class="ocots-bonus"'):
            self.assertIn(cls_, self.html)
        self.assertIn("<strong>Théorème 1.1.2</strong>", self.html)

    def test_les_reponses_apres_une_pause(self):
        self.assertIn('<div class="fragment ocots-answer">\n<p><strong>Réponse :</strong> Une réponse.</p>',
                      self.html)

    def test_un_renvoi_mene_au_transparent(self):
        # régression : le lien était #//slide-... (pandoc ajoute lui-même le /)
        self.assertIn('href="#/slide-thm-principal"', self.html)
        self.assertNotIn("#//", self.html)

    def test_un_bloc_absent_des_transparents_renvoie_au_site(self):
        self.assertIn('href="chap-un.html#exo:premier"', self.html)


class TestCells(unittest.TestCase):
    """An executed cell, as Jupyter gives it to the filter."""

    def test_only_a_random_id_is_removed(self):
        root = assemble("public")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        page = root / "render/chap-un.qmd"
        page.write_text(page.read_text() + """
::: {#c3a07d67 .cell execution_count="1"}
one
:::

::: {#my-cell .cell execution_count="2"}
two
:::
""")
        html = render(root, "chap-un.qmd", "html")
        self.assertNotIn("c3a07d67", html)
        self.assertRegex(html, r'<div class="cell"[^>]*>\s*<p>one')
        self.assertRegex(html, r'<div id="my-cell" class="cell"[^>]*>\s*<p>two')


class TestQuiz(unittest.TestCase):
    """Une question du chapitre : répondue sur le site, corrigée à la fin du poly, et une
    question éclair sur un transparent, sans dire laquelle est juste."""

    QUESTION = """
::: {.quiz about="def:objet"}
Un objet est-il un réel $x$ ?

- [x] Oui
- [ ] Non

    On confond avec autre chose.

:::: answer
Oui, par définition.
::::
:::
"""

    @classmethod
    def setUpClass(cls):
        def change(content):
            chap = content / "1-chap/chap.qmd"
            chap.write_text(chap.read_text() + cls.QUESTION)
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text(slides.read_text() + "\n### Une autre question\n" + cls.QUESTION)
        cls.course = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.course, ignore_errors=True)
        # pandoc coupe ses lignes où il veut
        cls.html, cls.tex, cls.slides = (
            re.sub(r"\s+", " ", render(cls.course, page, to)) for page, to in
            (("chap-un.qmd", "html"), ("poly.qmd", "latex"), ("slides.qmd", "revealjs")))

    def test_sur_le_site_les_choix_sont_des_boutons_eteints_sans_script(self):
        choices = re.findall(r'data-right="(\w+)">\s*<button type="button" disabled>(\w+)</button>',
                             self.html)
        self.assertEqual(choices, [("true", "Oui"), ("false", "Non")])
        self.assertRegex(self.html, r'<div class="ocots-quiz-why" hidden="">\s*<p>On confond')
        self.assertIn('data-several="false"', self.html)

    def test_the_attributes_are_always_in_the_same_order(self):
        tag = re.search(r'<div class="ocots-quiz"[^>]*>', self.html).group(0)
        self.assertEqual(re.findall(r"(data-[\w-]+)=", tag),
                         ["data-several", "data-check", "data-text-right", "data-text-wrong"])

    def test_sur_le_site_la_reponse_est_repliee_avec_quoi_relire(self):
        answer = self.html.split('<details class="ocots-quiz-answer">')[1].split("</details>")[0]
        self.assertIn("Oui, par définition.", answer)
        self.assertIn('<a href="#def:objet" class="ocots-ref">Définition 1.1.1</a>', answer)

    def test_le_poly_ne_repond_qu_a_la_fin(self):
        question, answer = (self.tex.index(x) for x in
                            ("\\label{ocots-quiz-1}", "\\label{ocots-answer-1}"))
        printed = self.tex.index("\\ocotsprintsolutions")
        self.assertLess(question, printed)
        self.assertLess(printed, answer)
        self.assertGreater(self.tex.index("Oui, par définition."), answer)
        self.assertGreater(self.tex.index("On confond"), answer)
        # la bonne réponse n'est cochée que là
        self.assertEqual(self.tex[question:printed].count("\\item[$\\square$]"), 2)
        self.assertNotIn("\\boxtimes", self.tex[:printed])
        self.assertIn("\\item[$\\boxtimes$] Oui", self.tex[answer:])

    def test_un_transparent_ne_montre_pas_le_choix_juste(self):
        slide = self.slides.split("Une autre question")[1]
        self.assertIn("ocots-flash", slide)
        self.assertIn("<li>Oui</li>", slide)
        self.assertNotIn("On confond", slide)
        for tick in ("☐", "☒", "checkbox"):
            self.assertNotIn(tick, slide)
        self.assertRegex(slide, r'fragment ocots-answer">\s*<p><strong>Réponse :</strong> Oui')


class TestPonctuationDesTitres(unittest.TestCase):
    # une seule règle sur les trois supports : le nom d'un bloc non numéroté est suivi
    # d'un point devant son titre, et le nom d'une preuve est suivi d'un point (#71)
    @staticmethod
    def avec_bloc_simplifie(content):
        p = content / "1-chap/chap.slides.qmd"
        p.write_text(p.read_text().replace(
            "### Un segment",
            "### Une forme simplifiée\n\n"
            "::: {simplifies=\"thm:principal\"}\n"
            "### Somme simplifiée\n"
            "Un cas particulier.\n"
            ":::\n\n"
            "### Un segment"))

    @staticmethod
    def preuve_dans_le_poly(content):
        p = content / "1-chap/chap.slides.qmd"
        p.write_text(p.read_text().replace('proof="short"', 'proof="poly"'))

    @staticmethod
    def compacte(texte):
        return re.sub(r"\s+", " ", texte)

    def test_le_nom_dun_bloc_simplifie_prend_un_point_devant_son_titre(self):
        root = assemble("public", self.avec_bloc_simplifie)
        try:
            html = self.compacte(render(root, "slides.qmd", "revealjs"))
            self.assertIn('<strong>Théorème.</strong> '
                          '<span class="ocots-box-name">Somme simplifiée</span>', html)
            tex = render(root, "transparents-16x9.qmd", "latex")
            self.assertIn("\\begin{theorem*}{Somme simplifiée (cas particulier : Théorème~1.1.2)}",
                          tex)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_le_nom_dune_preuve_prend_un_point(self):
        root = Cours.root("public")
        for page, fmt in (("chap-un.qmd", "html"), ("slides.qmd", "revealjs")):
            self.assertIn("<summary>Démonstration.</summary>", render(root, page, fmt))
        for page in ("poly.qmd", "transparents-16x9.qmd"):
            self.assertIn("\\begin{proof}[Démonstration]", render(root, page, "latex"))

    def test_la_preuve_renvoyee_au_poly_suit_la_meme_regle(self):
        root = assemble("public", self.preuve_dans_le_poly)
        try:
            html = self.compacte(render(root, "slides.qmd", "revealjs"))
            self.assertIn('Démonstration. <a href="chap-un.html#thm:principal">'
                          'Voir le polycopié.</a>', html)
            tex = self.compacte(render(root, "transparents-16x9.qmd", "latex"))
            self.assertIn("Démonstration. Voir le polycopié.", tex)
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestMacros(unittest.TestCase):
    MACROS = "ocots-macros=../content/macros.tex"

    def test_avant_les_transparents(self):
        # régression : le bloc caché des macros, avant le premier titre, faisait un
        # transparent vide ; il va au début du corps de la page, hors des transparents
        root = Cours.root("public")
        (root / "includes.txt").unlink(missing_ok=True)
        html = render(root, "slides.qmd", "revealjs", self.MACROS)
        self.assertNotIn("ocots-macros", html)
        includes = (root / "includes.txt").read_text()
        self.assertIn('before-body\n<div class="ocots-macros" style="display:none">\\[', includes)
        self.assertIn("\\newcommand", includes)

    def test_en_tete_des_pages_du_site(self):
        html = render(Cours.root("public"), "chap-un.qmd", "html", self.MACROS)
        self.assertTrue(html.startswith('<div class="ocots-macros" style="display:none">'),
                        html[:200])


@unittest.skipUnless(shutil.which("node"), "node absent")
class TestMathJaxOfTheSlides(unittest.TestCase):
    # regression: the math plugin of reveal.js, written for MathJax 2, called MathJax.Hub,
    # which MathJax 3 does not have: "Cannot read properties of undefined (reading 'Config')"

    # What the page does, in its order: the header, MathJax 3 (a fake: it keeps the settings of
    # the page and calls startup.ready), then the calls of the plugin once MathJax is loaded.
    PAGE = """
const log = [];
globalThis.window = globalThis;
HEADER
const settings = globalThis.MathJax || {};
let typeset;
globalThis.MathJax = { ...settings, startup: { ...settings.startup,
  document: { inputJax: [], outputJax: {} },
  defaultReady() { log.push("ready"); this.promise = new Promise((r) => { typeset = r; }); } } };
(MathJax.startup.ready || MathJax.startup.defaultReady).call(MathJax.startup);
MathJax.Hub.Config({ tex2jax: {} });
MathJax.Hub.Queue(["Typeset", MathJax.Hub, {}]);
MathJax.Hub.Queue(() => log.push("layout"));
setTimeout(() => {
  log.push("typeset");
  typeset();
  setTimeout(() => console.log(log.join(" ")));
});
"""

    @staticmethod
    def includes(page, to, *meta):
        root = Cours.root("public")
        (root / "includes.txt").unlink(missing_ok=True)
        render(root, page, to, *meta)
        f = root / "includes.txt"
        return f.read_text() if f.exists() else ""

    def test_the_calls_of_the_plugin_are_answered(self):
        for meta in ((), (TestMacros.MACROS,)):  # with and without the shared macros
            with self.subTest(meta=meta):
                scripts = re.findall(r"^in-header\n<script>\n(.*?)</script>$",
                                     self.includes("slides.qmd", "revealjs", *meta),
                                     re.DOTALL | re.MULTILINE)
                r = subprocess.run(["node", "-"], text=True, capture_output=True, check=False,
                                   input=self.PAGE.replace("HEADER", "\n".join(scripts)))
                self.assertEqual(r.returncode, 0, r.stderr)
                # the slides are laid out again once the formulas are typeset, not before
                self.assertEqual(r.stdout.split(), ["ready", "typeset", "layout"])

    def test_the_pages_and_the_slides_say_where_a_formula_may_be_cut(self):
        for page, to in (("chap-un.qmd", "html"), ("slides.qmd", "revealjs")):
            self.assertIn("chooseBreaks", self.includes(page, to, TestMacros.MACROS), page)

    def test_not_in_the_pages_of_the_site(self):
        self.assertNotIn("MathJax.Hub", self.includes("chap-un.qmd", "html", TestMacros.MACROS))


class TestPageDesTransparents(unittest.TestCase):
    def test_hors_de_la_recherche(self):
        # régression : 9 des 23 entrées de l'index de recherche venaient des transparents
        front = (Cours.root("public") / "render/slides.qmd").read_text().split("---")[1]
        self.assertIn("\nsearch: false\n", front)


class TestVenue(unittest.TestCase):
    # venue : où le cours est donné, sur la page de titre du PDF et sur l'accueil du site

    @staticmethod
    def avec_venue(content):
        meta = content / "metadata.toml"
        meta.write_text('venue = "ENSEEIHT, Département Sciences du Numérique"\n' + meta.read_text())

    def test_le_pdf_et_le_site_la_portent(self):
        root = assemble("public", self.avec_venue)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertIn('venue: "ENSEEIHT, Département Sciences du Numérique"',
                      (root / "render/poly.qmd").read_text())
        self.assertIn("::: {.ocots-venue}\nENSEEIHT, Département Sciences du Numérique\n:::",
                      (root / "render/index.qmd").read_text())
        self.assertIn("\\department{$venue$}",
                      (Path(__file__).parents[2] / "tools/render/templates/poly.latex").read_text())

    def test_sans_venue(self):
        root = Cours.root("public")
        self.assertNotIn("venue", (root / "render/poly.qmd").read_text())
        self.assertNotIn("ocots-venue", (root / "render/index.qmd").read_text())


class TestLogosPageDeTitre(unittest.TestCase):
    # les logos des établissements de la page de titre des transparents HTML (issue #69) :
    # template/institutions.json est la source, l'assembleur copie les images et écrit le
    # partial Quarto de la page de titre
    PNG = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

    @staticmethod
    def avec_institutions(content, institution="n7,inp"):
        root = content.parent
        meta = content / "metadata.toml"
        meta.write_text(f'institution = "{institution}"\n' + meta.read_text())
        logos = root / "template/assets/logos"
        logos.mkdir(parents=True)
        (logos / "n7.png").write_bytes(TestLogosPageDeTitre.PNG)
        (logos / "inp.png").write_bytes(TestLogosPageDeTitre.PNG)
        (root / "template/institutions.json").write_text(json.dumps({
            "schema": 1,
            "institutions": {
                "n7": {"nom": "Toulouse INP — ENSEEIHT", "logo": "assets/logos/n7.png"},
                "inp": {"nom": "Toulouse INP", "logo": "assets/logos/inp.png"},
            },
        }))

    def test_le_partial_et_les_logos_copies(self):
        root = assemble("public", self.avec_institutions)
        try:
            partial = (root / "render/generated/title-slide.html").read_text()
            self.assertIn('<div class="ocots-title-logos">', partial)
            self.assertEqual(partial.count('class="ocots-title-logo"'), 2)
            self.assertIn('src="generated/logos/n7.png"', partial)
            self.assertLess(partial.index('n7.png'), partial.index('inp.png'))
            self.assertIn('alt="Toulouse INP — ENSEEIHT"', partial)
            self.assertTrue((root / "render/generated/logos/n7.png").is_file())
            self.assertTrue((root / "render/generated/logos/inp.png").is_file())
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_le_partial_est_declare_dans_la_page_des_transparents(self):
        root = assemble("public", self.avec_institutions)
        try:
            front = (root / "render/slides.qmd").read_text().split("---")[1]
            self.assertIn("template-partials", front)
            self.assertIn("generated/title-slide.html", front)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def refus(self, change) -> str:
        """L'erreur de l'assemblage refusé ; le cours d'essai est effacé ensuite."""
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertNotEqual(r.returncode, 0)
        return r.stderr

    def test_une_institution_inconnue_est_refusee(self):
        def inconnue(content):
            self.avec_institutions(content, "inconnue")
        self.assertIn("unknown institution", self.refus(inconnue))

    def test_un_logo_absent_est_refuse(self):
        def absent(content):
            self.avec_institutions(content)
            (content.parent / "template/assets/logos/n7.png").unlink()
        self.assertIn("no file template/assets/logos/n7.png", self.refus(absent))


class TestDeuxFormats(unittest.TestCase):
    # les transparents en PDF dans les deux formats, des mêmes sources (D7)
    def test_deux_documents(self):
        root = Cours.root("public")
        docs = {d["name"]: d for d in json.loads((assembly_dir(root) / "documents.json").read_text())
                if d["view"] == "slides"}
        self.assertEqual(sorted(docs), ["transparents-16x9", "transparents-4x3"])
        self.assertEqual(docs["transparents-16x9"]["files"], docs["transparents-4x3"]["files"])
        for name, ratio in (("transparents-16x9", "169"), ("transparents-4x3", "43")):
            front = (root / "render" / f"{name}.qmd").read_text().split("---")[1]
            self.assertIn(f"\naspectratio: {ratio}\n", front)

    def test_l_accueil_propose_les_deux(self):
        index = (Cours.root("public") / "render/index.qmd").read_text()
        self.assertIn("[Les transparents en PDF : [16:9](transparents-16x9.pdf) · "
                      "[4:3](transparents-4x3.pdf)]{.ocots-also}", index)


class TestSupplement(unittest.TestCase):
    """The supplement: a second PDF, that the course and it refer to in words."""

    @staticmethod
    def change(content):
        (content / "complements").mkdir()
        (content / "complements/outils.qmd").write_text(
            "# Des outils {#chap:outils}\n\nAvant le @thm:principal.\n\n## Un lemme {#sec:lemme}\n\n"
            "Une phrase.\n\n::: {#lem:outil}\nAlors $$x = 0. \\label{eq:outil}$$\n:::\n\n"
            "D'après le @lem:outil et @eq:outil.\n")
        p = content / "structure.toml"
        p.write_text(p.read_text() + '\n[[supplement]]\nid = "chap:outils"\n'
                     'file = "complements/outils.qmd"\nstatus = "published"\n')
        p = content / "metadata.toml"
        p.write_text('site = "https://exemple.org/cours/"\n' + p.read_text())
        for name in ("1-chap/chap.qmd", "td/td1.qmd", "1-chap/chap.slides.qmd"):
            p = content / name
            p.write_text(p.read_text() + "\n\nVoir le @lem:outil et @eq:outil.\n")

    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public", cls.change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)

    def read(self, name):
        return (self.root / "render" / name).read_text()

    def test_its_document(self):
        source = self.read("complements.qmd")
        for line in ('subtitle: "Compléments"', "supplement: true", "ocots-view: poly",
                     "{{< include ../content/complements/outils.qmd >}}"):
            self.assertIn(line, source)
        self.assertNotIn("chap.qmd", source)
        self.assertNotIn("outils.qmd", self.read("poly.qmd"))
        documents = json.loads((assembly_dir(self.root) / "documents.json").read_text())
        self.assertEqual([d["name"] for d in documents][:2], ["poly", "complements"])

    def test_the_site_leads_to_it(self):
        self.assertIn("[Transparents](slides.html){.btn .btn-outline-primary .ocots-button}\n"
                      "[Compléments](complements.pdf){.btn .btn-outline-primary .ocots-button}\n",
                      self.read("index.qmd"))
        self.assertIn('- href: complements.pdf\n            text: "Compléments (PDF)"',
                      self.read("_quarto-generated.yml"))
        self.assertFalse((self.root / "render/chap-outils.qmd").exists())
        self.assertNotIn("outils", self.read("index.qmd") + self.read("slides.qmd"))

    def test_without_a_supplement(self):
        root = Cours.root("public")
        self.assertNotIn("complements", (root / "render/index.qmd").read_text()
                         + (root / "render/_quarto-generated.yml").read_text())
        self.assertFalse((root / "render/complements.qmd").exists())

    def test_the_references_to_it(self):
        for page in ("chap-un.qmd", "td-1.qmd"):
            with self.subTest(page):
                html = " ".join(render(self.root, page, "html").split())
                self.assertRegex(html, r'<a href="complements.pdf#nameddest=lem:outil"[^>]*>'
                                       "Lemme A.1.1 des Compléments</a>")
                self.assertRegex(html, r'nameddest=eq:outil"[^>]*>\(A.1\) des Compléments</a>')
        self.assertNotIn("chap-outils", render(self.root, "chap-un.qmd", "html"))
        for source in ("poly.qmd", "td-1-enonce.qmd"):
            with self.subTest(source):
                self.assertIn("\\href{https://exemple.org/cours/complements.pdf\\#nameddest=lem:outil}"
                              "{Lemme A.1.1 des Compléments}",
                              " ".join(render(self.root, source, "latex").split()))

    def test_its_references(self):
        tex = " ".join(render(self.root, "complements.qmd", "latex").split())
        self.assertIn("\\href{https://exemple.org/cours/chap-un.html\\#thm:principal}"
                      "{Théorème 1.1.2 du poly}", tex)
        self.assertIn("\\hyperref[lem:outil]{Lemme~\\ref*{lem:outil}} et \\eqref{eq:outil}", tex)

    def test_its_bibliography_is_what_it_cites(self):
        self.assertNotIn("#refs", self.read("complements.qmd"))

        def cites(content):
            self.change(content)
            (content / "references.bib").write_text("".join(
                f"@book{{{k}, author = {{{k.title()}, Ann}}, title = {{Le {k}}}, year = {{1999}}}}\n"
                for k in ("alpha", "beta")))
            for name, key in (("1-chap/chap.qmd", "alpha"), ("complements/outils.qmd", "beta")):
                p = content / name
                p.write_text(p.read_text() + f"\n\nVoir [@{key}].\n")
        root = assemble("public", cites)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        tex = render(root, "complements.qmd", "latex")
        self.assertIn("\\citeproc{ref-beta}{2}", tex)  # the number of the course
        self.assertIn("\\bibitem[\\citeproctext]{ref-beta}", tex)
        self.assertNotIn("alpha", tex)
        self.assertIn("ref-alpha", render(root, "poly.qmd", "latex"))

    def test_the_template_prints_letters(self):
        tpl = Path(__file__).parents[2] / "tools/render/templates/poly.latex"

        def head(*meta):
            return subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", "latex", "-s",
                                   "--template", str(tpl), "-M", "title=T", *meta], input="x",
                                  capture_output=True, text=True, check=True).stdout
        self.assertIn("\\renewcommand{\\thechapter}{\\Alph{chapter}}", head("-M", "supplement=true"))
        self.assertNotIn("notations.tex", head("-M", "supplement=true"))
        self.assertIn("\\renewcommand{\\thesection}{\\Alph{section}}",
                      head("-M", "supplement=true", "-M", "sections-alone=true"))
        self.assertNotIn("\\Alph", head())
        self.assertIn("notations.tex", head())

    def test_the_search_leaves_it_out(self):
        found = json.dumps(search_index.entries(assembly_dir(self.root)))
        self.assertIn("thm:principal", found)
        self.assertNotIn("outil", found)

    def refused(self, name, text, message):
        def change(content):
            self.change(content)
            p = content / name
            p.write_text(p.read_text() + text)
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn(message, r.stderr)

    def test_what_belongs_to_the_course_only(self):
        self.refused("1-chap/chap.slides.qmd", '\n\n::: {include="lem:outil"}\n:::\n',
                     "lem:outil is in the supplement")
        self.refused("complements/outils.qmd", '\n\n::: {activity="x"}\nEssayer.\n:::\n',
                     "not in the supplement")


class TestAccueil(unittest.TestCase):
    # l'accueil : trois boutons, puis une carte par chapitre, TD et TP (revue de style, lot 3)
    @classmethod
    def setUpClass(cls):
        cls.index = (Cours.root("public") / "render/index.qmd").read_text()

    def test_les_boutons(self):
        self.assertIn("::: {.ocots-actions}\n"
                      "[Commencer le cours](chap-un.qmd){.btn .btn-primary .ocots-button}\n"
                      "[Polycopié](poly.pdf){.btn .btn-outline-primary .ocots-button}\n"
                      "[Transparents](slides.html){.btn .btn-outline-primary .ocots-button}\n"
                      ":::", self.index)

    def test_la_version_en_pastille(self):
        self.assertIn("::: {.ocots-status}\n[Version de développement]{.ocots-version} · ",
                      self.index)
        html = render(Cours.root("public"), "index.qmd", "html")
        self.assertIn('<span class="ocots-version">Version de développement</span>', html)

    def test_une_carte_par_chapitre_et_par_td(self):
        self.assertIn("[Chapitre 1]{.ocots-kicker}\\\n[Un chapitre](chap-un.qmd){.ocots-card-title}\n",
                      self.index)
        self.assertIn("[TD 1]{.ocots-kicker}", self.index)
        self.assertEqual(self.index.count(".ocots-card}"), 1)
        self.assertEqual(self.index.count(".ocots-card .ocots-card-practice}"), 1)

    def test_l_objectif_de_chaque_page_sur_sa_carte(self):
        # dans les mots de la page : son ouverture, ou les objectifs d'un TD (#149)
        self.assertIn("{.ocots-card-title}\n\n[Une phrase d'ouverture.]{.ocots-card-objective}\n",
                      self.index)
        html = render(Cours.root("public"), "index.qmd", "html").replace("\n", " ")
        self.assertRegex(html, r'class="ocots-card-objective">Manipuler la <a href="chap-un.html'
                               r'#def:objet"[^>]*>Définition 1.1.1</a>')

    def test_l_image_d_un_chapitre_est_sa_premiere_figure(self):
        self.assertIn('![](generated/essai.svg){.ocots-card-picture .nolightbox alt=""}\n', self.index)
        self.assertEqual(self.index.count(".ocots-card-picture"), 1)

    def with_figure_on_the_card(self, name, **files):
        """The course whose chapter declares fig:<name>, with these files in content/figures/."""
        def change(content):
            for suffix, text in files.items():
                (content / f"figures/{name}.{suffix}").write_text(text)
            p = content / "structure.toml"
            p.write_text(p.read_text().replace('id = "chap:un"\n',
                                               f'id = "chap:un"\npicture = "fig:{name}"\n'))
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return r, root

    def test_the_figure_that_a_chapter_declares(self):
        r, root = self.with_figure_on_the_card("carte", tex="\\begin{tikzpicture}\\end{tikzpicture}")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertNotIn("used by no figure", r.stderr + r.stdout)
        index = (root / "render/index.qmd").read_text()
        self.assertIn('![](generated/carte.svg){.ocots-card-picture .nolightbox alt=""}', index)
        self.assertNotIn("generated/essai.svg", index)
        self.assertNotIn("{ojs}", index)

    def test_an_animated_figure_on_a_card(self):
        r, root = self.with_figure_on_the_card(
            "carte", tex="\\begin{tikzpicture}\\end{tikzpicture}", ojs="carte = 1\n")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        index = (root / "render/index.qmd").read_text()
        # the still image and the cell together: the contract with design-tokens (ocots-site.scss)
        self.assertIn('::::: {.ocots-card-animation}\n![](generated/carte.svg){.ocots-card-picture '
                      '.nolightbox alt=""}\n\n```{ojs}\n//| echo: false\ncarte = 1\n```\n:::::\n', index)
        self.assertRegex(render(root, "index.qmd", "html"),
                         r'<div class="ocots-card-animation">\s*<p><img')

    def test_a_figure_without_a_drawing_is_refused(self):
        r, _ = self.with_figure_on_the_card("carte", ojs="carte = 1\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("[[section]] 1-chap/chap.qmd: picture = 'fig:carte': fig:carte: no file "
                      "content/figures/carte.tex", r.stderr + r.stdout)

    def test_the_cards_of_a_part_are_under_its_title(self):
        def change(content):
            (content / "avant.qmd").write_text("# Avant {#chap:avant}\n\nPour commencer.\n")
            (content / "partie.qmd").write_text("# Le fond {#part:une}\n\nCe qu'elle fait.\n")
            p = content / "structure.toml"
            p.write_text('[[section]]\nid = "chap:avant"\nfile = "avant.qmd"\n'
                         'status = "published"\n\n[[part]]\nid = "part:une"\nfile = "partie.qmd"\n'
                         'status = "published"\n\n'
                         + p.read_text().replace("[[section]]", "[[part.section]]"))
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        index = (root / "render/index.qmd").read_text()
        grids = index.split("::: {.grid .ocots-cards}\n")
        self.assertEqual(len(grids), 3)
        self.assertIn("[Avant](chap-avant.qmd)", grids[1])
        # the page of the part: its text, then the cards of its own chapters only
        page = (root / "render/part-une.qmd").read_text()
        text, cards = page.split("::: {.grid .ocots-cards}\n")
        self.assertIn("partie.qmd", text)
        self.assertEqual(cards.strip(), grids[2].strip())
        self.assertNotIn("Avant", page)
        self.assertIn("\n## [Partie I. Le fond](part-une.qmd) {.unnumbered .ocots-cards-part .mt-5}\n\n"
                      "Ce qu'elle fait.\n", grids[1])
        self.assertIn("[Un chapitre](chap-un.qmd)", grids[2])
        self.assertIn("[TD 1]{.ocots-kicker}", grids[2])
        self.assertRegex(render(root, "index.qmd", "html"), r'<h2[^>]*class="[^"]*ocots-cards-part')
        # the menu: in the group of the course, the chapter at the level of the part, which
        # holds its own
        self.assertIn('    contents:\n      - section: "Cours"\n        contents:\n'
                      '          - href: chap-avant.qmd\n            text: "1 Avant"\n'
                      '          - section: "I. Le fond"\n            href: part-une.qmd\n'
                      '            contents:\n'
                      '              - href: chap-un.qmd\n                text: "2 Un chapitre"\n',
                      (root / "render/_quarto-generated.yml").read_text())

    def with_picture(self, name, written=True):
        def change(content):
            if written:
                (content / name).write_text("<svg/>")
            p = content / "structure.toml"
            p.write_text(p.read_text().replace('id = "td:1"\n',
                                               f'id = "td:1"\npicture = "{name}"\n'))
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return r, root

    def test_the_picture_of_a_tutorial(self):
        r, root = self.with_picture("td.svg")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        index = (root / "render/index.qmd").read_text()
        self.assertIn(':::: {.g-col-12 .card .ocots-card .ocots-card-practice}\n'
                      '![](generated/card-td-1.svg){.ocots-card-picture .nolightbox alt=""}\n', index)
        self.assertEqual(index.count(".ocots-card-picture"), 2)  # and the one of the chapter
        self.assertEqual((root / "render/generated/card-td-1.svg").read_text(), "<svg/>")

    def test_a_picture_that_cannot_be_shown_is_refused(self):
        for name, written, message in (("none.svg", False, "no file content/none.svg"),
                                       ("td.tex", True, "a figure (fig:...) or an image is expected")):
            with self.subTest(name):
                r, _ = self.with_picture(name, written)
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"[[td]] td/td1.qmd: picture = '{name}': {message}",
                              r.stderr + r.stdout)

    def test_le_resume_et_l_illustration(self):
        self.assertNotIn("ocots-abstract", self.index)
        self.assertNotIn("ocots-illustration", self.index)

        def change(content):
            (content / "dessin.svg").write_text("<svg/>")
            meta = content / "metadata.toml"
            meta.write_text('illustration = "dessin.svg"\nabstract = "En bref."\n'
                            + meta.read_text())
        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        index = (root / "render/index.qmd").read_text()
        self.assertIn('![](generated/illustration.svg){.ocots-illustration .nolightbox alt=""}\n', index)
        # a decorative image: the empty text stays in the page, for a screen reader to skip it
        self.assertRegex(render(root, "index.qmd", "html"),
                         r'<img[^>]*src="generated/illustration.svg"[^>]*alt=""')
        self.assertIn("::: {.ocots-abstract}\nEn bref.\n:::\n", index)
        self.assertEqual((root / "render/generated/illustration.svg").read_text(), "<svg/>")

    def test_une_illustration_introuvable_est_refusee(self):
        def change(content):
            meta = content / "metadata.toml"
            meta.write_text('illustration = "absent.svg"\n' + meta.read_text())
        r, root = assemble_run("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no file content/absent.svg", r.stderr + r.stdout)

    def test_les_pdf_du_td_sur_sa_carte(self):
        # l'édition publique : l'énoncé seul, le corrigé est un brouillon
        self.assertIn("[[Énoncé (PDF)](td-1-enonce.pdf)]{.ocots-card-links}", self.index)
        self.assertNotIn("td-1-corrige.pdf", self.index)

    def test_l_edition_des_enseignants_a_le_corrige(self):
        index = (Cours.root("dev") / "render/index.qmd").read_text()
        self.assertIn("[[Énoncé (PDF)](td-1-enonce.pdf) · [Corrigé (PDF)](td-1-corrige.pdf)]"
                      "{.ocots-card-links}", index)

    def test_le_gabarit_prend_le_format(self):
        tpl = Path(__file__).parents[2] / "tools/render/templates/slides.latex"
        for meta, line in ((["-M", "aspectratio=169"], "\\documentclass[9pt,t,aspectratio=169]{beamer}"),
                           ([], "\\documentclass[9pt,t]{beamer}")):
            r = subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", "latex", "-s",
                                "--template", str(tpl), "-M", "title=T", *meta],
                               input="x", capture_output=True, text=True, check=True)
            self.assertIn(line, r.stdout)

    def test_la_version_sur_la_page_de_titre_du_poly(self):
        # \version de latex-template : sous la date, et non plus seule en haut de la
        # page ii (#42)
        tpl = Path(__file__).parents[2] / "tools/render/templates/poly.latex"
        r = subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", "latex", "-s",
                            "--template", str(tpl), "-M", "title=T", "-M", "year=2026-2027",
                            "-M", "work-status=VERSIONCHECK"],
                           input="x", capture_output=True, text=True, check=True)
        preamble, _, body = r.stdout.partition("\\begin{document}")
        self.assertIn("\\date{2026-2027}\n", preamble)
        self.assertIn("\\version{VERSIONCHECK}", preamble)
        self.assertNotIn("VERSIONCHECK", body)

    def test_la_table_des_matieres_du_poly_est_cliquable_en_entier(self):
        # #73 : tout le titre est un lien, et \dominitoc prépare les tables des chapitres
        tpl = Path(__file__).parents[2] / "tools/render/templates/poly.latex"
        r = subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", "latex", "-s",
                            "--template", str(tpl), "-M", "title=T"],
                           input="x", capture_output=True, text=True, check=True)
        preamble, _, body = r.stdout.partition("\\begin{document}")
        self.assertIn("\\hypersetup{linktoc=all}", preamble)
        self.assertLess(preamble.index("]{ocots}"), preamble.index("linktoc=all"))
        self.assertLess(body.index("\\dominitoc"), body.index("\\tableofcontents"))

    def test_le_gabarit_prepare_notations_et_index(self):
        # #74 : la page de notations est incluse avant le corps du livre ; makeindex est armé
        tpl = Path(__file__).parents[2] / "tools/render/templates/poly.latex"
        r = subprocess.run([*quarto.pandoc(), "-f", "markdown", "-t", "latex", "-s",
                            "--template", str(tpl), "-M", "title=T"],
                           input="x", capture_output=True, text=True, check=True)
        preamble, _, body = r.stdout.partition("\\begin{document}")
        self.assertIn("\\makeindex", preamble)
        inclusion = "\\InputIfFileExists{generated/notations.tex}{}{}"
        self.assertIn(inclusion, body)
        self.assertLess(body.index("\\tableofcontents"), body.index(inclusion))
        self.assertLess(body.index(inclusion), body.index("\\mainmatter"))


class TestGabaritsPdf(unittest.TestCase):
    def test_one_preamble_for_the_figures(self):
        # calc was loaded in the PDFs and not for the site: a figure could work in one only
        engine = Path(__file__).parents[2] / "tools"
        preamble = (engine / "render/templates/tikz-figures.tex").read_text()
        self.assertIn("\\usepackage{pgfplots}", preamble)
        self.assertRegex(preamble, r"\\usetikzlibrary\{[^}]*calc")
        for file in (*(engine / "render/templates").glob("*.latex"), engine / "tikz2svg.sh"):
            text = file.read_text()
            self.assertRegex(text, r"\\input\{[^}]*tikz-figures\.tex\}", file.name)
            self.assertNotIn("{pgfplots}", text, file.name)

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_a_macro_of_a_figure_ends_with_an_ordinary_semicolon(self):
        # in French, babel makes ; an active character: \\addplot did not find the end of its
        # expression in a macro written before the tikzpicture ("ill-formatted floating point
        # number"), and the figure worked on the site only
        engine = Path(__file__).parents[2] / "tools"
        figure = (r"\def\curve#1{\addplot[domain=0:1, samples=#1+1]{min(round(x*#1), #1 - 1)};}"
                  "\n\\begin{tikzpicture}\\begin{axis}\\curve{3}\\end{axis}\\end{tikzpicture}\n")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "figures").mkdir()
            (Path(d) / "figures/essai.tex").write_text(figure)
            (Path(d) / "t.tex").write_text(
                "\\documentclass{article}\n\\usepackage[french]{babel}\n\\input{"
                + str(engine / "render/templates/tikz-figures.tex")
                + "}\n\\begin{document}\n\\ocotsfigure{essai}\n\\end{document}\n")
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
                               cwd=d, capture_output=True, check=False)
            self.assertEqual(r.returncode, 0, r.stdout.decode("latin-1")[-1500:])

    def test_one_arrow_tip_for_the_site_and_the_pdfs(self):
        # the site had the default tip of TikZ: tikz2svg.sh does not load latex-template
        preamble = (Path(__file__).parents[2]
                    / "tools/render/templates/tikz-figures.tex").read_text()
        self.assertIn("\\tikzset{>={Latex[length=3mm,width=2mm]}}", preamble)

    def test_a_table_without_a_caption(self):
        # Pandoc writes \\def\\LTcaptype{none} before it: "LaTeX Error: No counter 'none' defined"
        for template in (Path(__file__).parents[2] / "tools/render/templates").glob("*.latex"):
            self.assertIn("\\newcounter{none}", template.read_text(), template.name)

    def test_the_date_is_the_year_of_the_course_or_nothing(self):
        # never the day of the compilation: \\date{} is what stops LaTeX from printing it
        for template in (Path(__file__).parents[2] / "tools/render/templates").glob("*.latex"):
            for meta, date in (["-M", "year=2026-2027"], "2026-2027"), ([], ""):
                tex = subprocess.run([*quarto.pandoc(), "-t", "latex", "--template", str(template),
                                      "-M", "title=T", *meta], input="", capture_output=True,
                                     text=True, check=True).stdout
                self.assertIn(f"\\date{{{date}}}\n", tex, template.name)

    def test_a_pdf_has_the_logos_of_the_metadata_or_none(self):
        for template in (Path(__file__).parents[2] / "tools/render/templates").glob("*.latex"):
            for meta, logos in (["-M", "institution=insa,inp"], "insa,inp"), ([], ""):
                tex = subprocess.run([*quarto.pandoc(), "-t", "latex", "--template", str(template),
                                      "-M", "title=T", *meta], input="", capture_output=True,
                                     text=True, check=True).stdout
                self.assertIn(f"institution={{{logos}}}", tex, template.name)

    def test_sections_without_chapters_are_numbered_alone(self):
        # division = "section": the book class would write 0.1 for the first section
        template = Path(__file__).parents[2] / "tools/render/templates/poly.latex"
        alone = "\\renewcommand{\\thesection}{\\arabic{section}}"
        # Quarto does not hand top-level-division to the template: a book has nothing there
        for division, meta in (("section", ["-M", "sections-alone=true"]), ("chapter", [])):
            tex = subprocess.run([*quarto.pandoc(), "-t", "latex", "--template", str(template),
                                  "-M", "title=T", *meta], input="", capture_output=True,
                                 text=True, check=True).stdout
            self.assertEqual(alone in tex, division == "section", division)
            # an equation has the number of its file, as the site: 2.1, not 1
            self.assertEqual("\\counterwithin{equation}{section}" in tex,
                             division == "section", division)
            # a book: its table of contents stops at the sections, not its bookmarks
            for line in ("\\setcounter{tocdepth}{1}", "\\hypersetup{bookmarksdepth=2}"):
                self.assertEqual(line in tex, division == "chapter", division)
        front = (Cours.root("public") / "render/poly.qmd").read_text().split("---")[1]
        self.assertIn("top-level-division: chapter", front)
        self.assertNotIn("sections-alone", front)

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_the_poly_records_the_page_in_the_pdf_file(self):
        # the block of the template, compiled in a small book with a front matter
        text = (Path(__file__).parents[2] / "tools/render/templates/poly.latex").read_text()
        block = re.search(r"\\makeatletter\n\\AddToHook\{begindocument\}.*?\\makeatother\n",
                          text, re.S)[0]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "b.tex").write_text(
                "\\documentclass[oneside]{book}\n" + block + "\\begin{document}\n\\frontmatter\n"
                "a\\clearpage b\\clearpage\n\\mainmatter\n\\def\\name{chap:un}\n"
                "\\chapter{Un}\\label{\\name}\n\\end{document}\n")
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "b.tex"], cwd=tmp,
                               capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stdout)
            aux = (Path(tmp) / "b.aux").read_text()
        self.assertIn("\\newlabel{chap:un}{{1}{1}", aux)
        self.assertIn("\\ocotspdfpage{chap:un}{3}", aux)

    def test_le_poly_cree_des_destinations_nommees(self):
        text = (Path(__file__).parents[2] / "tools/render/templates/poly.latex").read_text()
        option = "\\PassOptionsToPackage{destlabel}{hyperref}"
        self.assertIn(option, text)
        self.assertLess(text.index("\\documentclass"), text.index(option))
        self.assertLess(text.index(option), text.index("]{ocots}"))

    def test_les_preuves_sont_redefinies_sans_filet(self):
        root = Path(__file__).parents[2] / "tools/render/templates"
        style = (root / "proof-elements.tex").read_text()
        self.assertIn("\\ocotssetboxstyle{proof}", style)
        self.assertNotIn("borderline", style)
        for name in ("poly.latex", "td.latex", "slides.latex"):
            text = (root / name).read_text()
            self.assertIn("\\input{proof-elements.tex}", text, name)
            self.assertLess(text.index("]{ocots}"), text.index("\\input{proof-elements.tex}"), name)


class TestBeamer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tex = render(Cours.root("public"), "transparents-16x9.qmd", "latex")

    def test_la_structure(self):
        self.assertIn("\\slidechapter{1}{Un chapitre}\n\\slidetitlepage", self.tex)
        self.assertIn("\\begin{slide}{Une section du discours}{Le théorème principal tient}",
                      self.tex)
        self.assertIn("{Une invite\\hfill{\\normalsize\\emphB{Bonus}}}", self.tex)

    def test_a_figure_alone_on_its_slide_is_larger(self):
        # it had 0.4 of the height, whatever else was on the slide
        self.assertIn("\\ocotsslidefigure{0.6}{\\ocotsfigure{essai}}", self.tex)

        def change(content):
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text(slides.read_text().replace("### Un segment\n",
                                                         "### Un segment\n\nUn texte.\n"))

        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertIn("\\ocotsslidefigure{0.4}{", render(root, "transparents-16x9.qmd", "latex"))

    def test_the_height_that_an_inclusion_gives_to_a_figure(self):
        def change(content):
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text(slides.read_text().replace('include="fig:essai"',
                                                         'include="fig:essai" height="45%"'))

        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertIn("\\ocotsslidefigure{0.45}{", render(root, "transparents-16x9.qmd", "latex"))
        # the contract with design-tokens (quarto/ocots-slides.scss)
        sized = 'class="ocots-figure ocots-figure-sized" style="--figure-height: 45"'
        self.assertIn(sized, render(root, "slides.qmd", "revealjs").replace("\n", " "))
        # the page of the chapter does not change, nor a slide that asks for nothing
        self.assertNotIn("ocots-figure-sized", render(root, "chap-un.qmd", "html"))
        self.assertNotIn("ocots-figure-sized",
                         render(Cours.root("public"), "slides.qmd", "revealjs"))

    def test_the_height_of_an_interactive_figure_is_for_the_pdf(self):
        def change(content):
            avec_fabrication(content)
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text(slides.read_text().replace('include="fig:essai"',
                                                         'include="fig:essai" height="45%"'))

        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.assertIn("\\ocotsslidefigure{0.45}{", render(root, "transparents-16x9.qmd", "latex"))
        self.assertNotIn("ocots-figure-sized", render(root, "slides.qmd", "revealjs"))

    def with_table(self, table):
        """The PDF of the slides, with this table on a slide."""
        def change(content):
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text(slides.read_text().replace(
                "### Un segment\n", "### Un tableau\n\n" + table + "\n\n### Un segment\n"))

        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        # a whole document, as Quarto asks for: the table must not bring the template with it
        tex = render(root, "transparents-16x9.qmd", "latex", options=("--standalone",))
        self.assertEqual(tex.count("\\begin{document}"), 1)
        return tex[tex.index("\\begin{longtable}"):tex.index("\\end{longtable}")]

    def test_a_narrow_table_has_the_width_of_its_text(self):
        # a line of the source over 72 characters gave it the whole width
        dashes = "|:" + "-" * 40 + "|:" + "-" * 40 + "|\n"
        table = self.with_table("| nom | valeur |\n" + dashes + "| $u$ | le contrôle |")
        self.assertIn("\\begin{longtable}[]{@{}ll@{}}", table)
        self.assertIn("\\toprule", table)
        self.assertIn("\\midrule", table)

    def test_a_wide_table_still_folds_its_text(self):
        table = self.with_table(f"| a | b |\n|:--|:--|\n| {'mot ' * 12}| {'mot ' * 12}|")
        self.assertIn("\\linewidth", table)
        self.assertIn("\\toprule", table)

    def test_a_table_without_a_header_has_no_rule(self):
        table = self.with_table("|   |   |\n|:--|:--|\n| « un » | $u$ |")
        self.assertNotIn("rule", table)
        self.assertIn("\\(u\\) \\\\", table)

    def test_what_is_before_the_chapter_makes_no_slide(self):
        # a comment made an empty slide on the web, a block of LaTeX a white page in the PDF
        def change(content):
            slides = content / "1-chap/chap.slides.qmd"
            slides.write_text("<!-- A note. -->\n\n```{=latex}\n\\newcommand{\\setting}{1}\n```\n\n"
                              + slides.read_text())

        root = assemble("public", change)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        tex = render(root, "transparents-16x9.qmd", "latex")
        self.assertIn("\\newcommand{\\setting}{1}", tex)
        self.assertEqual(tex.count("\\begin{slide}"), self.tex.count("\\begin{slide}"))
        self.assertLess(tex.index("\\slidechapter"), tex.index("\\begin{slide}"))
        self.assertNotIn("A note.", render(root, "slides.qmd", "revealjs"))

    def test_the_spaces_of_a_slide(self):
        # an empty line between the title of a box and its text, and none between two paragraphs
        template = (Path(__file__).parents[2] / "tools/render/templates/slides.latex").read_text()
        self.assertIn("\\setlength{\\parskip}{0.4em}", template)
        self.assertIn("append style={top=0mm}", template)

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_a_computation_before_a_drawing_does_not_move_it(self):
        # regression: each end of line of the loop was a space, and the figure left the slide
        template = (Path(__file__).parents[2] / "tools/render/templates/slides.latex").read_text()
        command = re.search(r"\\usepackage\{varwidth\}.*?\\fi\}\n", template, re.DOTALL).group(0)
        draw = "\\begin{tikzpicture}\\draw (0,0) rectangle (4,2);\\end{tikzpicture}\n"
        # wider than the slide, then a width that the figure reads: neither changes
        wide = draw.replace("(4,2)", "(30,1)")
        relative = draw.replace("(4,2)", "(\\linewidth,1)")
        loop = "\\foreach \\i in {1,...,40} {\n  \\pgfmathsetmacro{\\x}{\\i}\n}\n"
        text = "".join(f"\\ocotsslidefigure{{0.4}}{{{f}}}\\typeout{{WIDTH \\the\\wd\\ocotsfigurebox}}\n"
                       for f in (draw, loop + draw, wide, relative))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "t.tex").write_text(
                "\\documentclass{article}\\usepackage{tikz}\n" + command
                + "\\begin{document}\n" + text + "\\end{document}\n")
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
                               cwd=tmp, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout[-1000:])
        plain, computed, wide, relative = (
            float(w) for w in re.findall(r"^WIDTH (.*)pt$", r.stdout, re.MULTILINE))
        self.assertEqual(computed, plain)
        height, line = 0.4 * 550, 345  # those of the class article, in points
        self.assertAlmostEqual(wide / height, 30, delta=0.5)
        self.assertAlmostEqual(relative / height, line / 28.45, delta=0.2)

    def test_a_defined_word_stands_out(self):
        self.assertIn("Un \\keyword{objet} est", self.tex)

    def test_l_index_n_est_pas_compose_dans_les_transparents(self):
        self.assertNotIn("\\index{Objet", self.tex)
        self.assertNotIn("\\printindex", self.tex)

    def test_les_numeros_du_poly(self):
        self.assertIn("\\setcounter{chapter}{1}\\setcounter{section}{1}"
                      "\\setcounter{theorem}{1}", self.tex)

    def test_les_pauses(self):
        self.assertRegex(self.tex, r"\\end\{proof\}\s*\\pause\s*\\begin\{proof\}\[Idée de la preuve\]")
        self.assertRegex(self.tex, r"\\pause\s*\\textbf\{Réponse :\} Une réponse\.")

    def test_l_idee_de_la_preuve_a_la_forme_d_une_preuve(self):
        self.assertIn("\\begin{proof}[Idée de la preuve]", self.tex)
        self.assertNotIn("\\textbf{Idée de la preuve.}", self.tex)

    def test_qedhere_quand_la_preuve_finit_par_du_texte(self):
        # régression (#77) : le symbole de fin de preuve passait seul sur sa ligne
        self.assertRegex(self.tex, r"valeur absolue\. \\qedhere\s*\\end\{proof\}")

    def test_pas_d_ancre_sous_le_titre(self):
        # régression (#77) : \phantomsection ouvrait une ligne vide sous le filet du titre
        self.assertNotIn("phantomsection", self.tex)
        self.assertRegex(self.tex, r"\{Le théorème principal tient\}\s*\\setcounter")

    def test_la_question_eclair_est_separee(self):
        # régression (#77) : « Question éclair » était collée à la ligne du dessus ; l'idée
        # de la preuve est un environnement proof, qui a ses propres espacements (#65)
        self.assertRegex(self.tex, r"\\addvspace\{\\medskipamount\}\s*\\textbf\{Question éclair")

    def test_les_renvois_en_toutes_lettres(self):
        self.assertIn("Vrai, par le Théorème 1.1.2.", self.tex)
        self.assertIn("(Exercice 1.1.1)", self.tex)


def avec_faux_sous_modules(root: Path, template: bool = True) -> None:
    """Le cours d'essai avec un site déclaré et de faux sous-modules : conventions/ et
    template/ sont des dépôts git locaux, tagués, pour que les versions soient lues dans
    les pointeurs (template=False : pas de sous-module template)."""
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

    def faux_module(name: str, tag: str):
        sub = root / name
        sub.mkdir(exist_ok=True)
        for cmd in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["tag", tag]):
            subprocess.run(["git", "-C", str(sub), *cmd], check=True, env=env,
                           capture_output=True)

    # la notice renvoie à la page du site : il faut un site (ou un dépôt) déclaré
    # (avant [[author]] : après, la clé serait celle de l'auteur)
    meta = root / "content/metadata.toml"
    meta.write_text(meta.read_text().replace(
        "[[author]]", 'site = "https://org.github.io/cours"\n\n[[author]]'))
    faux_module("conventions", "v2.9.0")
    (root / "conventions/comment-cest-fait.md").write_text("# x")
    if template:
        faux_module("template", "v1.21.1")
        carrier = root / "template/tex/carrier"
        carrier.mkdir(parents=True)
        (carrier / "ocots-carrier-book.sty").write_text("\\newcommand{\\notice}[1]{}\n")


def reassemble(root: Path) -> None:
    r = subprocess.run([sys.executable, str(ROOT / "tools/assembler/assemble.py"),
                        "--root", str(root), "--edition", "public"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)


class TestApropos(unittest.TestCase):
    # la page « Comment ce cours est fait » et la notice du poly (issue #68)
    @classmethod
    def setUpClass(cls):
        cls.root = assemble("public")
        avec_faux_sous_modules(cls.root)
        reassemble(cls.root)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_la_page_est_generee_avec_les_versions_lues_dans_les_pointeurs(self):
        page = (self.root / "render/apropos.qmd").read_text()
        self.assertIn("[v2.9.0](https://github.com/ocourses/conventions/tree/v2.9.0)", page)
        self.assertIn("[v1.21.1](https://github.com/ocots/latex-template/tree/v1.21.1)", page)
        self.assertIn("blob/v2.9.0/comment-cest-fait.md", page)

    def test_la_notice_du_poly_quand_le_template_la_connait(self):
        self.assertIn("notice:", (self.root / "render/poly.qmd").read_text())

    def test_la_page_au_menu_et_dans_le_projet(self):
        yml = (self.root / "render/_quarto-generated.yml").read_text()
        self.assertIn("    - apropos.qmd\n", yml)
        self.assertIn("href: apropos.qmd", yml)

    def test_sans_template_pas_de_notice(self):
        # un site déclaré mais pas de sous-module template : la notice n'est pas écrite
        # (le template épinglé doit connaître \\notice, sinon la compilation casserait)
        root = assemble("public")
        try:
            avec_faux_sous_modules(root, template=False)
            reassemble(root)
            self.assertNotIn("notice:", (root / "render/poly.qmd").read_text())
        finally:
            shutil.rmtree(root, ignore_errors=True)


LEAN_STATUS = {"toolchain": "leanprover/lean4:v4.35.0", "mathlib": "v4.35.0", "declarations": {
    "Essai.principal_abs": {"kind": "theorem", "module": "Essai.Abs", "axioms": ["propext"],
                            "file": "lean/Essai/Abs.lean", "first": 3, "last": 5,
                            "code": "theorem principal_abs : True := trivial"}}}


MODELS = """Une phrase avant l'exemple.

::: {#exa:modele of="thm:principal" lean="Essai.modele"}
### Un modèle
Le modèle, avec un [mot]{.idx entry="Mot"} de l'index et une note^[La note.].
:::

::: {#exa:contre of="thm:principal" drops="objet" place="collection"}
### Un contraire
Le contre-modèle.
:::

Une phrase avant l'exercice."""


class TestLean(unittest.TestCase):
    """Un énoncé relié à Lean : toujours visible sur le site, selon la vue dans le PDF."""

    @classmethod
    def setUpClass(cls):
        def change(content):
            chap = content / "1-chap/chap.qmd"
            text = chap.read_text()
            assert text.count("::: {#thm:principal}\n") == 1
            text = text.replace("::: {#thm:principal}\n",
                                '::: {#thm:principal lean="Essai.principal_abs"}\n')
            start = text.index("::: {#thm:principal")
            end = text.index("\n:::\n", start)
            chap.write_text(text[:end] + '\n\n:::: {variant="lean-note"}\nUne différence.\n::::'
                            + text[end:])
            status = content.parent / "out/internal/lean/status.json"
            status.parent.mkdir(parents=True)
            status.write_text(json.dumps(LEAN_STATUS))
            meta = content / "metadata.toml"
            meta.write_text('repository = "o/c"\n' + meta.read_text())
        cls.root = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)

    def poly(self, choice: str | None) -> str:
        """Le poly, avec `lean = choice` dans sa vue."""
        view = (ROOT / "tools/views/poly.toml").read_text()
        if choice:
            view = view.replace("[view]\n", f'[view]\nlean = "{choice}"\n')
        (self.root / "views").mkdir(exist_ok=True)
        (self.root / "views/poly.toml").write_text(view)
        subprocess.run([sys.executable, str(ROOT / "tools/assembler/assemble.py"), "--root",
                        str(self.root), "--edition", "public"], check=True, capture_output=True)
        return render(self.root, "poly.qmd", "latex", "top-level-division=chapter")

    def test_le_lien_lean_de_proposer_ou_signaler(self):
        page = render(self.root, "chap-un.qmd", "html")
        data = json.loads(TestProposerOuSignaler.DONNEES.search(page)[1])
        self.assertEqual(data["items"]["thm:principal"]["lean"],
                         ["https://github.com/o/c/blob/HEAD/lean/Essai/Abs.lean#L3-L5"])
        self.assertNotIn("page", data)  # sans `site`, le script prend l'adresse de la page

    def test_sans_choix_le_poly_ne_montre_rien(self):
        tex = self.poly(None)
        self.assertIn("{thm:principal}", tex)
        for absent in ("lean", "Lean", "Une différence", "\\appendix"):
            self.assertNotIn(absent, tex)

    def test_la_marque_seule_ne_renvoie_a_rien(self):
        tex = self.poly("mark")
        self.assertIn("\\ocotsleansign{}}{thm:principal}", tex)
        for absent in ("\\ocotsleanmark", "\\appendix", "Une différence"):
            self.assertNotIn(absent, tex)

    def test_l_annexe_est_un_chapitre_du_poly(self):
        tex = self.poly("appendix")
        self.assertIn("\\ocotsleanmark{lean:thm:principal}}{thm:principal}", tex)
        self.assertIn("\\appendix\n\n\\chapter{Formalisation en Lean}\\label{app:lean}", tex)
        text = " ".join(tex.split())
        self.assertIn("formalisés en Lean (v4.35.0) avec Mathlib (v4.35.0), dans le dossier "
                      "\\texttt{lean/Essai/} du dépôt", text)
        self.assertIn("marqués\\ocotsleanmark{app:lean} dans le texte", text)
        self.assertIn("\\texttt{propext}, \\texttt{Classical.choice}, \\texttt{Quot.sound}", text)
        self.assertIn("\\label{lean:thm:principal}\\quad \\texttt{principal\\_abs} "
                      "(\\texttt{Abs.lean}, l.~3--5).", text)
        self.assertIn("Une différence.", text)
        self.assertLess(tex.index("\\chapter{Formalisation"), tex.index("\\printindex"))

    def test_le_site_en_francais(self):
        page = " ".join(render(self.root, "chap-un.qmd", "html").split())
        self.assertIn('title="Formalisé en Lean, avec les différences données dans « Explorer »"',
                      page)
        self.assertIn("Ce qui change dans l’énoncé formel.", page.replace("'", "’"))
        self.assertIn("<code>lean/Essai/Abs.lean</code>, lignes 3 à 5", page)
        self.assertIn("aucun <code>sorry</code>, aucun axiome autre que <code>propext</code>", page)

    def test_les_transparents_en_pdf_n_ont_pas_de_marque(self):
        tex = render(self.root, "transparents-16x9.qmd", "latex")
        self.assertIn("{thm:principal}", tex)
        self.assertNotIn("ocotslean", tex)


class TestExplorer(unittest.TestCase):
    """Le bloc « Explorer » : la preuve, les modèles et les contre-modèles d'un énoncé."""

    @classmethod
    def setUpClass(cls):
        def change(content):
            chap = content / "1-chap/chap.qmd"
            text = chap.read_text()
            for old, new in (
                    ("::: {#thm:principal}", '::: {#thm:principal lean="Essai.principal_abs"}'),
                    ("Pour tout objet $x$, ", 'Pour tout [objet]{.hyp name="objet"} $x$, '),
                    ("Une phrase avant l'exercice.", MODELS)):
                assert text.count(old) == 1, old
                text = text.replace(old, new)
            chap.write_text(text)
            status = content.parent / "out/internal/lean/status.json"
            status.parent.mkdir(parents=True)
            parts = {"statement": "theorem principal_abs : True", "proof": " := trivial"}
            status.write_text(json.dumps(LEAN_STATUS | {"declarations": {
                name: LEAN_STATUS["declarations"]["Essai.principal_abs"] | parts
                for name in ("Essai.principal_abs", "Essai.modele")}}))
        cls.root = assemble("public", change)
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.page = render(cls.root, "chap-un.qmd", "html")
        start = cls.page.index('<details class="ocots-fold ocots-explorer"')
        cls.items = re.split(r'(?=<div (?:id="[^"]*" )?class="ocots-explorer-item")',
                             cls.page[start:cls.page.index("</details>", start)])[1:]

    def test_les_entrees_dans_l_ordre(self):
        got = [re.search(r'data-item="([^"]*)"', x).group(1) for x in self.items]
        self.assertEqual(got, ["thm:principal", "proof:thm:principal", "proof:thm:principal",
                               "exa:modele", "exa:contre"])
        menus = [re.search(r'data-menu="([^"]*)"', x) for x in self.items]
        self.assertEqual([m and m.group(1) for m in menus],
                         [None, "Courte", "Complète", "Un modèle", "sans « objet »"])

    def test_l_enonce_et_la_preuve_en_lean_separement(self):
        code = [re.sub(r"<[^>]+>", "", "".join(re.findall(r"<pre.*?</pre>", x, re.DOTALL)))
                for x in self.items]
        self.assertEqual(code[0].strip(), "theorem principal_abs : True")
        self.assertEqual(code[1], "")  # la preuve courte n'a pas de Lean
        self.assertEqual(code[2].strip(), ":= trivial")
        self.assertEqual(code[3].strip(), "theorem principal_abs : True := trivial")

    def test_la_preuve_est_aussi_sous_l_enonce_repliee_dans_sa_premiere_version(self):
        block = self.page.index('<details class="ocots-fold ocots-explorer"')
        place = self.page[self.page.index('<div class="ocots-with-explorer">'):block]
        self.assertIn('<details class="ocots-fold ocots-proof"><summary>Démonstration', place)
        self.assertIn("Par définition de la valeur absolue.", place)
        self.assertNotIn("panel-tabset", place)
        self.assertEqual(self.page.count("<summary>Démonstration"), 1)
        self.assertIn("Par définition de la valeur absolue.", self.items[1])

    def test_une_preuve_absente_du_site_laisse_le_bloc_sous_l_enonce(self):
        path = assembly_dir(self.root) / "view-site.json"
        saved = path.read_text()
        self.addCleanup(path.write_text, saved)
        view = json.loads(saved)
        view["decisions"]["proof:thm:principal"]["omit"] = True
        path.write_text(json.dumps(view))
        page = render(self.root, "chap-un.qmd", "html")
        self.assertNotIn("<summary>Démonstration", page)
        self.assertRegex(page, r'<div class="ocots-with-explorer">\s*<div>\s*'
                               r'<details class="ocots-fold ocots-explorer"')

    def test_la_collection_est_seulement_dans_le_bloc_avec_son_ancre(self):
        self.assertEqual(self.page.count("Le contre-modèle."), 1)
        self.assertIn('id="exa:contre"', self.items[4])
        self.assertIn("Contre-modèle, sans « objet ». Un contraire", " ".join(self.items[4].split()))

    def test_l_exemple_du_texte_est_aux_deux_endroits_avec_une_seule_ancre(self):
        self.assertEqual(self.page.count("Le modèle, "), 2)
        self.assertEqual(self.page.count('id="exa:modele"'), 1)
        self.assertNotIn('id="exa:modele"', "".join(self.items))
        self.assertIn('href="#exa:modele"', self.items[3])  # son numéro y renvoie

    def test_aucune_ancre_en_double(self):
        ids = re.findall(r'\sid="([^"]+)"', self.page)
        self.assertEqual(sorted(ids), sorted(set(ids)))

    def test_les_badges_ouvrent_le_bloc_de_l_enonce(self):
        badges = re.findall(r'<a class="ocots-lean-badge"[^>]*href="([^"]*)" '
                            r'data-explorer-item="([^"]*)"', self.page)
        self.assertEqual(badges, [("#explorer-thm-principal", "thm:principal"),
                                  ("#explorer-thm-principal", "exa:modele")])

    def test_le_poly_a_la_preuve_et_l_exemple_mais_pas_la_collection(self):
        tex = render(self.root, "poly.qmd", "latex", "top-level-division=chapter")
        self.assertIn("\\begin{proof}", tex)
        self.assertEqual(tex.count("Le modèle, "), 1)
        for absent in ("Le contre-modèle.", "Explorer", "Lean"):
            self.assertNotIn(absent, tex)

    def test_qedhere_at_the_end_of_an_example(self):
        # regression: the square of an example stood alone on the line below its text
        tex = render(self.root, "poly.qmd", "latex", "top-level-division=chapter")
        self.assertRegex(tex, r"La\s+note\.\}\. \\qedhere\s*\\end\{example\}")

    def test_la_recherche_a_une_entree_par_modele(self):
        # sans les entrées de l'index, dont l'adresse peut être celle d'un exemple
        got = {e["href"]: e["section"] for e in search_index.entries(assembly_dir(self.root))
               if "exa:" in e["href"] and not e["objectID"].startswith(search_index.INDEX_PREFIX)}
        self.assertEqual(got, {
            "chap-un.html#exa:modele": "Exemple 1.1.1 — Un modèle",
            "chap-un.html#exa:contre":
                "Contre-modèle, sans « objet » (Théorème 1.1.2) — Un contraire"})

    def test_un_enonce_sans_lean_ni_modele_garde_sa_preuve_repliee(self):
        root = assemble("public")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        page = render(root, "chap-un.qmd", "html")
        self.assertNotIn("ocots-explorer", page)
        self.assertIn("<summary>Démonstration", page)


if __name__ == "__main__":
    unittest.main()
