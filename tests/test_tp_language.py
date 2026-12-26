"""Tests du choix du langage d'un TP, mémorisé d'un TP à l'autre (#47) : le script du site
(render/assets/tp-language.html), lancé par node sur un faux document, et la liste des pages
des langages que le filtre écrit dans les pages. Sans node, le test du script est ignoré.
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_filtre import assemble, render  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/render/assets/tp-language.html"

DRIVER = r"""
const vm = require("vm");
const code = process.argv[1];
const scenario = JSON.parse(process.argv[2]);
function link(href, classes, lang) {
  const attrs = { href };
  if (lang) attrs["data-proglang"] = lang;
  return {
    classes, attrs,
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    setAttribute: (k, v) => { attrs[k] = v; },
    matches: (s) => s === "a.ocots-proglang" && classes.includes("ocots-proglang"),
    closest(s) { return this.matches(s) ? this : null; },
  };
}
const links = scenario.links.map((l) => link(l.href, l.classes || [], l.lang));
const listeners = {};
const doc = {
  getElementById: (id) => (id === "ocots-tp-pages" && scenario.pages
    ? { textContent: JSON.stringify(scenario.pages) } : null),
  querySelectorAll: (s) => (s === "a[href]" ? links : []),
  addEventListener: (type, fn) => { listeners[type] = fn; },
};
const store = Object.assign({}, scenario.store);
const storage = {
  getItem: (k) => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = v; },
};
if (scenario.broken) { storage.getItem = () => { throw new Error("blocked"); }; }
const sandbox = { URL };
vm.runInNewContext(code, sandbox);
const api = sandbox.ocotsTpLanguage;
api.remember(doc, storage);
if (scenario.click !== undefined) listeners.click({ target: links[scenario.click] });
api.rewrite(doc, storage, { href: scenario.page || "http://site/index.html", origin: "http://site", pathname: new URL(scenario.page || "http://site/index.html").pathname });
console.log(JSON.stringify({ hrefs: links.map((l) => l.attrs.href), store }));
"""


def run(scenario: dict) -> dict:
    code = re.search(r"<script>(.*)</script>", SCRIPT.read_text(), re.S).group(1)
    out = subprocess.run(["node", "-e", DRIVER, code, json.dumps(scenario)],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


PAGES = {"tp-1-julia.html": {"julia": "tp-1-julia.html", "python": "tp-1-python.html"},
         "tp-2-julia.html": {"julia": "tp-2-julia.html"}}


@unittest.skipUnless(shutil.which("node"), "node absent")
class TestScript(unittest.TestCase):
    def test_sans_choix_les_liens_ne_changent_pas(self):
        out = run({"pages": PAGES, "links": [{"href": "tp-1-julia.html"}]})
        self.assertEqual(out["hrefs"], ["tp-1-julia.html"])

    def test_le_choix_memorise_reecrit_les_liens_du_menu_et_des_cartes(self):
        out = run({"pages": PAGES, "store": {"ocots-tp-language": "python"},
                   "links": [{"href": "tp-1-julia.html"}, {"href": "./tp-1-julia.html#sec:x"},
                             {"href": "chap-suites.html"}, {"href": "https://exemple.org/a"}]})
        self.assertEqual(out["hrefs"], ["/tp-1-python.html", "/tp-1-python.html#sec:x",
                                        "chap-suites.html", "https://exemple.org/a"])

    def test_les_liens_absolus_de_quarto(self):
        out = run({"pages": PAGES, "store": {"ocots-tp-language": "python"},
                   "links": [{"href": "http://site/tp-1-julia.html"},
                             {"href": "http://autre.org/tp-1-julia.html"}]})
        self.assertEqual(out["hrefs"], ["/tp-1-python.html", "http://autre.org/tp-1-julia.html"])

    def test_une_traduction_a_son_propre_dossier(self):
        out = run({"pages": PAGES, "store": {"ocots-tp-language": "python"},
                   "page": "http://site/en/index.html",
                   "links": [{"href": "tp-1-julia.html"}, {"href": "../tp-1-julia.html"}]})
        self.assertEqual(out["hrefs"], ["/en/tp-1-python.html", "../tp-1-julia.html"])

    def test_un_tp_sans_ce_langage_reste_dans_le_langage_par_defaut(self):
        out = run({"pages": PAGES, "store": {"ocots-tp-language": "python"},
                   "links": [{"href": "tp-2-julia.html"}]})
        self.assertEqual(out["hrefs"], ["tp-2-julia.html"])

    def test_le_selecteur_n_est_pas_reecrit(self):
        out = run({"pages": PAGES, "store": {"ocots-tp-language": "python"},
                   "links": [{"href": "tp-1-julia.html", "classes": ["ocots-proglang"],
                              "lang": "julia"}]})
        self.assertEqual(out["hrefs"], ["tp-1-julia.html"])

    def test_un_clic_sur_le_selecteur_memorise_le_langage(self):
        out = run({"pages": PAGES, "click": 0,
                   "links": [{"href": "tp-1-python.html", "classes": ["ocots-proglang"],
                              "lang": "python"}]})
        self.assertEqual(out["store"], {"ocots-tp-language": "python"})

    def test_une_page_sans_tp_ne_fait_rien(self):
        out = run({"store": {"ocots-tp-language": "python"},
                   "links": [{"href": "tp-1-julia.html"}]})
        self.assertEqual(out["hrefs"], ["tp-1-julia.html"])

    def test_un_stockage_bloque_ne_casse_rien(self):
        out = run({"pages": PAGES, "broken": True, "links": [{"href": "tp-1-julia.html"}]})
        self.assertEqual(out["hrefs"], ["tp-1-julia.html"])


def avec_tp_en_deux_langages(content: Path) -> None:
    folder = content / "tp/tp1"
    folder.mkdir(parents=True)
    (folder / "tp1.qmd").write_text(
        "# Un TP {#tp:1}\n\nUn énoncé.\n\n::: {.code}\n```{julia}\nx = 1\n```\n"
        "```{python}\nx = 1\n```\n:::\n")
    p = content / "structure.toml"
    p.write_text(p.read_text() + '\n[[tp]]\nid = "tp:1"\nfile = "tp/tp1/tp1.qmd"\n'
                 'status = "published"\nprogramming-languages = ["julia", "python"]\n')


class TestPagesDesLangages(unittest.TestCase):
    def pages(self, html: str):
        m = re.search(r'<script type="application/json" id="ocots-tp-pages">(.*?)</script>',
                      html, re.S)
        return json.loads(m.group(1)) if m else None

    def test_la_liste_des_pages_est_dans_les_pages_du_site(self):
        root = assemble("public", avec_tp_en_deux_langages)
        try:
            html = render(root, "chap-un.qmd", "html")
        finally:
            shutil.rmtree(root, ignore_errors=True)
        self.assertEqual(self.pages(html), {
            "tp-1-julia.html": {"julia": "tp-1-julia.html", "python": "tp-1-python.html"}})

    def test_un_tp_en_un_seul_langage_n_a_rien_a_dire(self):
        html = render(assemble("public"), "chap-un.qmd", "html")
        self.assertIsNone(self.pages(html))


def with_an_exercise(content: Path) -> None:
    """The practical work in two languages, with an exercise, a question and a reference."""
    avec_tp_en_deux_langages(content)
    f = content / "tp/tp1/tp1.qmd"
    f.write_text(f.read_text() + """
::: {#exo:essai}
Un exercice.

1. Première question.

   :::: answer
   Réponse à la première question.
   ::::

2. Seconde question.
:::

On revient sur l'@exo:essai.
""")


class TestTheSamePageInEachLanguage(unittest.TestCase):
    """The page of the second language is the page of a practical work as the first is."""

    @classmethod
    def setUpClass(cls):
        root = assemble("dev", with_an_exercise)
        try:
            cls.pages = {x: render(root, f"tp-1-{x}.qmd", "html") for x in ("julia", "python")}
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_the_answer_is_after_its_question(self):
        for language, html in self.pages.items():
            with self.subTest(language=language):
                self.assertLess(html.index("Première question"),
                                html.index("Réponse à la première question"))
                self.assertLess(html.index("Réponse à la première question"),
                                html.index("Seconde question"))

    def test_a_reference_to_the_page_stays_on_the_page(self):
        for language, html in self.pages.items():
            with self.subTest(language=language):
                self.assertIn('href="#exo:essai"', html)
                self.assertNotIn('.html#exo:essai"', html)


if __name__ == "__main__":
    unittest.main()
