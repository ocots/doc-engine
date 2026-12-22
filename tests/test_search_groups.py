"""Tests du classement et du filtre des résultats de la recherche (#81) : le script du site
(render/assets/search-groups.html), lancé par node avec un faux moteur Fuse et un faux document.
Sans node, ils sont ignorés.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/render/assets/search-groups.html"

DRIVER = r"""
const vm = require("vm");
const [code, input] = [process.argv[1], JSON.parse(process.argv[2])];
class El {
  constructor() { this.children = []; this.attrs = {}; this.on = {}; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(k, f) { this.on[k] = f; }
  replaceChildren(...c) { this.children = c; }
  get firstChild() { return this.children[0]; }
  insertBefore(c) { this.children.unshift(c); }
  dispatchEvent() { this.fired = (this.fired || 0) + 1; }
}
const panel = new El(), field = new El();
class Fuse {
  constructor(docs) { this.docs = docs; }
  add(doc) { this.docs.push(doc); }
  search(query, options) {
    // « x » trouve tout ; sinon, le texte exact
    const found = this.docs.filter((d) => query === "x" || d.text.includes(query))
      .map((item) => ({ item }));
    return options.limit > 0 ? found.slice(0, options.limit) : found;
  }
}
const window = { Fuse };
vm.runInNewContext(code, {
  window, setTimeout: (f) => f(), clearTimeout() {}, Event: class {},
  MutationObserver: class { observe() {} },
  document: { documentElement: { lang: "fr" }, body: {}, createElement: () => new El(),
              querySelector: (s) => (s === ".aa-Panel" ? panel : field) },
});
const engine = new Fuse([]);
input.docs.forEach((d) => engine.add(d));
if (input.query) {
  console.log(JSON.stringify(engine.search(input.query, { limit: 50 })
    .map((r) => [r.item.id, r.item.text])));
  process.exit();
}
if (input.words) {
  const box = { window: {} };
  vm.runInNewContext(code, box);
  console.log(JSON.stringify(input.words.map((ws) => ws.map(box.ocotsSearch.root))));
  process.exit();
}
const search = (e) => e.search("x", { limit: input.limit || 50 }).map((r) => r.item.id);
const out = { first: search(engine) };
const bar = panel.firstChild;
const labels = () => bar.children.map((b) => b.textContent + (b.attrs["aria-pressed"] === "true" ? "*" : ""));
Object.assign(out, { labels: labels(), hidden: bar.hidden });
if (input.click !== undefined) {
  const none = { preventDefault() {}, stopPropagation() {} };
  bar.children[input.click].on.click(none);
  // Quarto cherche parfois dans les seuls résultats précédents : un autre moteur
  Object.assign(out, { fired: field.fired, second: search(new Fuse([])), after: labels() });
}
console.log(JSON.stringify(out));
"""


def doc(ident: str, support: str = "", rank=None) -> dict:
    out = {"id": ident}
    if support:
        out["support"] = {"label": support, "order": ["Cours", "TD", "TP"].index(support)}
    if rank is not None:
        out["rank"] = rank
    return out


DOCS = [doc("journal"), doc("tp", "TP"), doc("texte", "Cours"), doc("enonce", "Cours", 2),
        doc("td", "TD"), doc("usage", "Cours", 1), doc("definition", "Cours", 0),
        doc("texte2", "Cours")]


@unittest.skipUnless(shutil.which("node"), "node absent")
class TestRecherche(unittest.TestCase):
    def run_script(self, **scenario) -> dict:
        code = re.search(r"<script>(.*)</script>", SCRIPT.read_text(), re.S).group(1)
        return json.loads(subprocess.run(
            ["node", "-e", DRIVER, code, json.dumps({"docs": DOCS, **scenario})],
            check=True, capture_output=True, text=True).stdout)

    def test_par_support_puis_les_definitions_d_abord(self):
        self.assertEqual(self.run_script()["first"],
                         ["definition", "usage", "enonce", "texte", "texte2", "td", "tp", "journal"])

    def test_la_limite_s_applique_apres_le_classement(self):
        self.assertEqual(self.run_script(limit=2)["first"], ["definition", "usage"])

    def test_les_boutons_et_leurs_nombres(self):
        out = self.run_script()
        self.assertEqual(out["labels"], ["Tout (8)*", "Cours (5)", "TD (1)", "TP (1)"])
        self.assertFalse(out["hidden"])

    def test_le_filtre_relance_la_recherche_sur_tout_l_index(self):
        out = self.run_script(click=2)
        self.assertEqual(out["fired"], 1)
        self.assertEqual(out["second"], ["td"])
        self.assertEqual(out["after"], ["Tout (8)", "Cours (5)", "TD (1)*", "TP (1)"])

    def test_un_seul_support_pas_de_filtre(self):
        self.assertTrue(self.run_script(docs=[doc("a", "Cours"), doc("b")])["hidden"])

    def query(self, query: str, *texts: str) -> list:
        docs = [{**doc(str(i), "Cours"), "section": "", "text": t} for i, t in enumerate(texts)]
        return self.run_script(docs=docs, query=query)

    def test_les_formes_d_un_meme_mot(self):
        families = [
            ["converge", "convergente", "convergence", "Convergentes", "converger", "converging"],
            ["croissante", "croissance", "croissant"], ["majorée", "majorant", "majorer"],
            ["borne", "bornée", "bornés"], ["continue", "continuité", "continuous", "continuity"],
            ["dérivée", "dérivable", "derivee", "derivative"], ["unique", "unicité"],
            ["limite", "limites", "limit"], ["suite", "suites"], ["monotone", "monotonie"],
            ["orthogonal", "orthogonaux"], ["bounded", "bound", "boundedness"],
            ["increasing", "increase", "increases"], ["définie", "définition", "defined"]]
        for words, roots in zip(families, self.run_script(words=families), strict=True):
            self.assertEqual(len(set(roots)), 1, f"{words} -> {roots}")

    def test_des_mots_differents_restent_differents(self):
        pairs = [["norme", "normal"], ["croissante", "décroissante"], ["suite", "suivant"],
                 ["converge", "converse"], ["variable", "variété"], ["limite", "linéaire"],
                 ["minorée", "majorée"], ["point", "pointillé"]]
        for words, (a, b) in zip(pairs, self.run_script(words=pairs), strict=True):
            self.assertNotEqual(a, b, words)

    def test_une_autre_forme_est_trouvee_et_marquee_apres_le_mot_exact(self):
        self.assertEqual(self.query("convergente", "La suite converge.", "Une suite convergente."),
                         [["1", "Une suite convergente."],
                          ["0", "La suite <mark class='search-match'>converge</mark>."]])

    def test_tous_les_mots_sont_demandes_sauf_les_petits(self):
        texts = ("La suite converge.", "Une série converge.")
        self.assertEqual([i for i, _ in self.query("convergence de la suite", *texts)], ["0"])
        self.assertEqual(self.query("de la", "Rien ici."), [])

    def test_l_extrait_d_un_long_texte_est_court(self):
        text = "avant " * 100 + "elle converge " + "après " * 100
        [[_, shown]] = self.query("convergence", text)
        self.assertIn("<mark class='search-match'>converge</mark>", shown)
        self.assertLess(len(shown), 330)
        self.assertTrue(shown.endswith("…"))


if __name__ == "__main__":
    unittest.main()
