"""Tests de tools/build.py : les sites et leurs dossiers, les langues, le serveur de
./build serve (port de repli, rechargement), l'arrêt des serveurs (./build stop), la
vérification des notebooks, et la ligne de commande.

Les serveurs écoutent sur 127.0.0.1 ; les fichiers de ./build serve sont écrits dans un
dossier temporaire.
"""

import contextlib
import io
import json
import os
import pty
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import tomllib
import unittest
import urllib.request
from unittest import mock
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import environments  # noqa: E402
import host  # noqa: E402
import lean_library  # noqa: E402
import server  # noqa: E402
import search_index  # noqa: E402
from assembler.lang import words  # noqa: E402  (chemin posé par search_index)

ROOT = Path(__file__).resolve().parents[2]


class TestPartWarnings(unittest.TestCase):
    """What latex-template writes in the log when the text of a part is longer than its page."""

    def warnings(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "poly.log"
            log.write_text(text)
            return build.part_warnings(log)

    def test_a_long_part_once(self):
        line = "Package ocots Warning: Le texte de la partie II depasse sa page on input line 9.\n"
        self.assertEqual(self.warnings(line + "other\n" + line),
                         ["the text of part II is longer than its page: make it shorter"])

    def test_nothing_to_say(self):
        self.assertEqual(self.warnings("Package ocots Warning: autre chose.\n"), [])
        self.assertEqual(build.part_warnings(Path("absent.log")), [])


class TestNeededFiles(unittest.TestCase):
    # regression: without macros.tex, the PDF stopped in LaTeX, on packages to install
    def test_a_missing_file_is_named(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(host, "ROOT", Path(tmp)):
            (Path(tmp) / "content").mkdir()
            for name in build.NEEDED:
                with self.assertRaisesRegex(host.BuildError, f"{name} is missing"):
                    build.check_needed()
                (Path(tmp) / name).write_text("")
            build.check_needed()


class TestEntreesDUnePage(unittest.TestCase):
    # le rendu d'une page est refait quand son texte change : l'include d'un TP multilangage
    # est le document dérivé du langage (render/proglang/), pas un fichier de content/ (#47)
    def entrees(self, include: str, text: str = "") -> list[Path]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "render").mkdir()
            (root / "render/page.qmd").write_text("{{< include %s >}}\n" % include + text)
            (root / "assembly").mkdir()
            with (mock.patch.object(host, "ROOT", root),
                  mock.patch.object(host, "RENDER", root / "render"),
                  mock.patch.object(build, "GLOBAL_INPUTS", [])):
                return [p.relative_to(root) for p in
                        build.page_inputs("page.qmd", {}, root / "assembly")]

    def test_un_fichier_de_content(self):
        self.assertIn(Path("content/tp/tp1/tp1.qmd"), self.entrees("../content/tp/tp1/tp1.qmd"))

    def test_le_document_derive_d_un_langage(self):
        self.assertIn(Path("render/proglang/tp-1-python.qmd"),
                      self.entrees("proglang/tp-1-python.qmd"))

    def test_the_images_of_the_home_page(self):
        # the same name for another drawing: the page is rendered again, which copies it
        self.assertIn(Path("render/generated/card-td-1.svg"), self.entrees(
            "x.qmd", '![](generated/card-td-1.svg){.ocots-card-picture alt=""}\n'))


class TestEnvironnementPython(unittest.TestCase):
    # l'environnement virtuel d'un TP en Python (#123) : clé, création, réutilisation, entretien
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.folder = self.root / "content" / "tp"
        self.folder.mkdir(parents=True)
        self.store = self.root / "store"
        patches = [mock.patch.object(host, "ROOT", self.root),
                   mock.patch.object(environments, "PYTHON_STORE", self.store)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def requirements(self, text: str) -> None:
        (self.folder / "requirements.txt").write_text(text)

    def test_la_cle_depend_des_requirements_et_de_python(self):
        a = environments.python_env_key(["numpy"], "3.12.1")
        self.assertEqual(a, environments.python_env_key(["numpy"], "3.12.1"))
        self.assertNotEqual(a, environments.python_env_key(["numpy", "scipy"], "3.12.1"))
        self.assertNotEqual(a, environments.python_env_key(["numpy"], "3.13.0"))

    def test_commentaires_et_lignes_vides_ne_changent_pas_la_cle(self):
        self.requirements("numpy\n")
        a = environments.python_requirements(self.folder)
        self.requirements("# les calculs\n\nnumpy  # tableaux\n")
        self.assertEqual(a, environments.python_requirements(self.folder))
        self.requirements("numpy\nscipy\n")
        self.assertNotEqual(a, environments.python_requirements(self.folder))

    def test_sans_requirements_l_environnement_a_jupyter(self):
        self.assertEqual(environments.python_requirements(self.folder), [])

    def fausse_installation(self, calls: list):
        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[:2] == ["uv", "venv"] or cmd[1:3] == ["-m", "venv"]:
                (Path(cmd[-1]) / "bin").mkdir(parents=True)
        return mock.patch.object(host, "run", run)

    def test_cree_puis_reutilise_sans_reinstaller(self):
        self.requirements("numpy\n")
        for tool in (True, False):
            with self.subTest(uv=tool):
                shutil_which = mock.patch.object(shutil, "which",
                                                 lambda n: "/x/uv" if tool else None)
                calls: list = []
                with shutil_which, self.fausse_installation(calls):
                    first = environments.python_env(self.folder)
                    n = len(calls)
                    self.assertEqual(n, 2)
                    install = " ".join(calls[1])
                    for word in ("jupyter", "ipykernel", "requirements.txt"):
                        self.assertIn(word, install)
                    self.assertEqual(environments.python_env(self.folder), first)
                    self.assertEqual(len(calls), n)  # reused: nothing installed again
                self.assertTrue(first.startswith(str(self.store)))
                shutil_rm = shutil.rmtree
                shutil_rm(self.store)

    def test_une_installation_interrompue_est_refaite(self):
        calls: list = []
        key = environments.python_env_key([], environments.python_version(sys.executable))
        (self.store / key / "bin").mkdir(parents=True)  # no .ready
        with self.fausse_installation(calls):
            environments.python_env(self.folder)
        self.assertEqual(len(calls), 2)

    def test_un_requirements_invalide_donne_une_erreur_claire(self):
        self.requirements("ce-paquet-n-existe-pas==0\n")

        def run(cmd, **kw):
            if "install" in cmd:
                raise host.BuildError("failed: " + " ".join(cmd))
            (Path(cmd[-1]) / "bin").mkdir(parents=True)
        with mock.patch.object(host, "run", run):
            with self.assertRaises(host.BuildError) as e:
                environments.python_env(self.folder)
        self.assertIn("requirements.txt", str(e.exception))
        self.assertEqual(list(self.store.iterdir()), [])  # nothing half-made is kept

    def test_la_page_d_un_tp_retrouve_son_document(self):
        # régression : la page tp-1-python.qmd et le document tp-1-python-notebook
        docs = [{"name": "poly"},
                {"name": "tp-1-julia-notebook", "notebook": "tp-1-julia", "proglang": "julia"},
                {"name": "tp-1-python-notebook", "notebook": "tp-1-python", "proglang": "python"}]
        self.assertEqual(environments.page_doc("tp-1-python.qmd", docs)["proglang"], "python")
        self.assertIsNone(environments.page_doc("index.qmd", docs))

    def test_prune_liste_et_supprime_les_environnements_inutilises(self):
        old, new = self.store / "old", self.store / "new"
        for d in (old, new):
            d.mkdir(parents=True)
            (d / ".used").touch()
        os.utime(old / ".used", (1, 1))
        with mock.patch.object(lean_library, "LEAN_STORE", self.root / "nolean"):
            build.prune(60, dry_run=True)
            self.assertTrue(old.exists())
            build.prune(60)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())


class TestMetadonnees(unittest.TestCase):
    def test_l_auteur_n_est_pas_le_proprietaire_du_depot(self):
        # régression (#70) : le nom technique du compte GitHub affiché comme auteur
        meta = tomllib.loads((ROOT / "content/metadata.toml").read_text())
        owner = meta["repository"].split("/")[0]
        for author in meta["author"]:
            self.assertNotEqual(author["name"], owner)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestSite(unittest.TestCase):
    def test_le_site_public(self):
        site = build.Site(False)
        self.assertEqual((site.name, site.edition, site.folder), ("site", "public", "_site"))
        self.assertEqual(site.profile, "generated")
        self.assertEqual(site.home, host.RENDER / "_site")

    def test_la_relecture_d_une_traduction(self):
        site = build.Site(True, "en")
        self.assertEqual((site.name, site.edition, site.folder), ("review-en", "dev", "_review-en"))
        self.assertEqual(site.profile, "generated,review")
        # rendue à part, vue dans en/ de la relecture de la langue du cours
        self.assertEqual(site.output, host.RENDER / "_review-en")
        self.assertEqual(site.home, host.RENDER / "_review/en")
        self.assertEqual(site.state, host.OUT / "internal/cache/review/en.json")


class TestCheminsDeSortie(unittest.TestCase):
    def test_chaque_langue_a_son_dossier(self):
        self.assertEqual(host.out_dir(None), host.OUT / "fr")
        self.assertEqual(host.out_dir("en"), host.OUT / "en")

    def test_les_artefacts_sont_regroupes_par_nature(self):
        self.assertEqual(host.pdf_dir(None), host.OUT / "fr/pdf")
        self.assertEqual(host.tp_dir("en"), host.OUT / "en/tp")

    def test_l_assemblage_est_par_edition_et_langue(self):
        self.assertEqual(host.assembly_dir("public", None),
                         host.OUT / "internal/assembly/public/fr")
        self.assertEqual(host.assembly_dir("dev", "en"),
                         host.OUT / "internal/assembly/dev/en")


class TestLangues(unittest.TestCase):
    def test_la_langue_du_cours_en_dernier(self):
        original, translations = host.course_languages()
        self.assertEqual(host.build_languages(), [*translations, None])
        self.assertEqual(host.build_languages(original), [None])

    def test_une_langue_inconnue(self):
        with self.assertRaises(host.BuildError):
            host.build_languages("xx")


class TestActivitesParLangue(unittest.TestCase):
    ATELIER = {"activities": [{"name": "atelier"}]}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.folder = self.home / "activites"

    def place(self, numbering, language, *files):
        """The files left, each with its text: at the start, its own name."""
        self.folder.mkdir(exist_ok=True)
        for name in files:
            (self.folder / name).write_text(name)
        with mock.patch.object(host, "course_languages", return_value=("fr", ["en", "es"])):
            build.place_activities(self.home, numbering, language)
        return {p.name: p.read_text() for p in self.folder.glob("*")}

    def test_seules_restent_les_pages_montrees_dans_la_langue(self):
        self.assertEqual(
            self.place(self.ATELIER, "en", "jeu.html", "jeu.en.html", "atelier.html", "outils.js"),
            {"atelier.html": "atelier.html", "outils.js": "outils.js"})

    def test_la_page_traduite_prend_la_place_de_l_originale(self):
        self.assertEqual(
            self.place(self.ATELIER, "en", "atelier.html", "atelier.en.html", "atelier.es.html"),
            {"atelier.html": "atelier.en.html"})

    def test_le_site_du_cours_garde_ses_pages_sans_les_traductions(self):
        self.assertEqual(
            self.place(self.ATELIER, None, "atelier.html", "atelier.en.html", "essai.html"),
            {"atelier.html": "atelier.html", "essai.html": "essai.html"})

    def test_une_traduction_sans_activite(self):
        self.place({}, "en", "atelier.html")
        self.assertFalse(self.folder.exists())
        build.place_activities(self.home, {}, "en")  # a course without activities
        build.place_activities(self.home, {}, None)


class TestServeur(unittest.TestCase):
    def test_le_port_suivant_quand_il_est_pris(self):
        port = free_port()
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", port))
            busy.listen()
            httpd, got = server.Server.bind(server.http.server.SimpleHTTPRequestHandler, port)
            httpd.server_close()
        self.assertNotEqual(got, port)
        self.assertGreater(got, port)

    def test_tous_les_ports_pris(self):
        port = free_port()
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", port))
            busy.listen()
            with self.assertRaises(host.BuildError):
                server.Server.bind(server.http.server.SimpleHTTPRequestHandler, port, tries=1)

    def test_les_pages_se_rechargent(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "index.html").write_text("<html><body>page</body></html>")
            running = server.Server(Path(tmp), free_port())
            running.start()
            try:
                base = f"http://127.0.0.1:{running.port}"
                html = urllib.request.urlopen(f"{base}/").read().decode()
                self.assertIn("/__build/version", html)  # le script de rechargement
                self.assertTrue(html.endswith("</script></body></html>"))
                running.version = 3
                self.assertEqual(urllib.request.urlopen(f"{base}/__build/version").read(), b"3")
            finally:
                running.httpd.shutdown()
                running.httpd.server_close()


class TestServeRebuilds(unittest.TestCase):
    """The loop of ./build serve. Quarto is replaced by a function that counts the builds, the
    clock by one that stops the server (Ctrl-C) after a few looks at the files."""

    def builds(self, during_first_build) -> list[str]:
        """What the source said at each build."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "content").mkdir()
            source = root / "content/chapter.qmd"
            source.write_text("before")
            built = []
            looks = []

            def build_sites(review, language=None):
                built.append(source.read_text())
                if len(built) == 1:
                    during_first_build(source)

            def sleep(seconds):
                looks.append(seconds)
                if len(looks) > 6:
                    raise KeyboardInterrupt

            with (mock.patch.object(host, "ROOT", root),
                  mock.patch.object(server, "WATCHED", ["content"]),
                  mock.patch.object(server, "SERVERS", root / "serve"),
                  mock.patch.object(build.Site, "home", root / "site"),
                  mock.patch.object(build, "build_sites", build_sites),
                  mock.patch.object(server.time, "sleep", sleep),
                  contextlib.redirect_stdout(io.StringIO())):
                build.serve(review=True, port=free_port(), open_browser=False)
            return built

    def test_a_file_saved_during_the_first_build_is_built(self):
        def save(source: Path) -> None:
            source.write_text("after")
            os.utime(source, (0, 0))  # another date, whatever the precision of the file system

        self.assertEqual(self.builds(save), ["before", "after"])

    def test_without_a_change_there_is_one_build(self):
        self.assertEqual(self.builds(lambda source: None), ["before"])


class TestStop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = server.SERVERS
        server.SERVERS = Path(self.tmp.name) / "serve"
        server.SERVERS.mkdir()

    def tearDown(self):
        server.SERVERS = self.saved
        self.tmp.cleanup()

    def test_arrete_un_serveur_et_libere_son_port(self):
        # un processus dont la ligne de commande dit « serve », comme ./build serve
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "serve"])
        try:
            (server.SERVERS / "site.json").write_text(json.dumps({"pid": proc.pid, "port": 8123}))
            self.assertEqual(set(server.running_servers()), {"site"})
            self.assertEqual(server.stop(), [8123])
            self.assertIsNotNone(proc.wait(timeout=5))
            self.assertFalse((server.SERVERS / "site.json").exists())
        finally:
            proc.kill()

    def test_oublie_un_serveur_disparu(self):
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        (server.SERVERS / "review.json").write_text(json.dumps({"pid": proc.pid, "port": 8124}))
        self.assertEqual(server.running_servers(), {})
        self.assertFalse((server.SERVERS / "review.json").exists())
        self.assertEqual(server.stop(), [])


class TestNotebook(unittest.TestCase):
    def notebook(self, text: str) -> Path:
        path = Path(self.tmp.name) / "tp.ipynb"
        path.write_text(json.dumps({"cells": [
            {"cell_type": "markdown", "source": [text]},
            {"cell_type": "code", "source": ["\\abs(x)"]},  # du code : pas vérifié
        ]}))
        return path

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_les_macros_developpees(self):
        build.check_notebook_math(self.notebook("$\\left\\lvert x\\right\\rvert$ et $\\mathbb{R}$"))

    def test_une_macro_restee(self):
        with self.assertRaises(host.BuildError) as e:
            build.check_notebook_math(self.notebook("$\\abs{x}$ dans $\\R$, $\\Rightarrow$"))
        self.assertIn("(\\R, \\abs)", str(e.exception))


class TestRechercheEnonces(unittest.TestCase):
    """Une entrée de search.json par énoncé numéroté, trouvée par numéro ou par nom."""

    def assembly(self, root: Path) -> Path:
        assembly = root / "assembly"
        assembly.mkdir()
        (assembly / "numbering.json").write_text(json.dumps({
            "entries": {
                "thm:principal": {"label": "thm:principal", "kind": "theorem",
                                  "name": "Théorème", "number": "1.3.2",
                                  "counter": "theorem", "value": 2,
                                  "page": "chap-un.html", "file": "chap.qmd"},
                "exo:premier": {"label": "exo:premier", "kind": "exercise",
                                "name": "Exercice", "number": "1.4.1",
                                "counter": "exercise", "value": 1,
                                "page": "chap-un.html", "file": "chap.qmd"},
                "fig:essai": {"label": "fig:essai", "kind": "figure", "name": "Figure",
                              "number": "1.1", "counter": "figure", "value": 1,
                              "page": "chap-un.html", "file": "chap.qmd"},
            },
            "bricks": {
                "thm:principal": {"kind": "theorem", "variants": ["full"],
                                  "page": "chap-un.html", "title": "Limite monotone"},
                "proof:thm:principal": {"kind": "proof", "variants": ["full"],
                                        "target": "thm:principal", "page": "chap-un.html"},
                "exo:premier": {"kind": "exercise", "variants": ["full"],
                                "page": "chap-un.html", "title": ""},
                "fig:essai": {"kind": "figure", "variants": ["full"],
                              "page": "chap-un.html", "title": ""},
            },
            "files": [{"file": "chap.qmd", "page": "chap-un.html", "title": "Un chapitre"}],
            "lang": words("fr"),
        }, ensure_ascii=False))
        return assembly

    def test_les_entrees_menent_aux_enonces_numerotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            entries = search_index.entries(self.assembly(Path(tmp)))
        self.assertEqual([e["objectID"] for e in entries],
                         ["ocots-statement:thm:principal", "ocots-statement:exo:premier"])
        thm = entries[0]
        self.assertEqual(thm["href"], "chap-un.html#thm:principal")
        self.assertEqual(thm["title"], "Un chapitre")
        self.assertEqual(thm["section"], "Théorème 1.3.2 — Limite monotone")
        self.assertEqual(thm["text"],
                         "<span hidden>théorème de limite monotone</span>Limite monotone")
        self.assertNotIn("théorème du", thm["text"])
        self.assertNotIn("théorème des", thm["text"])
        exo = entries[1]
        self.assertEqual(exo["section"], "Exercice 1.4.1")
        self.assertEqual(exo["href"], "chap-un.html#exo:premier")

    def test_la_mise_a_jour_remplace_seulement_les_entrees_du_cours(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "site"
            output.mkdir()
            (output / "search.json").write_text(json.dumps([
                {"objectID": "chap-un.html", "href": "chap-un.html", "title": "Un chapitre",
                 "section": "", "text": "Texte de la page"},
                {"objectID": "ocots-statement:thm:ancien", "href": "chap-un.html#thm:ancien",
                 "title": "Un chapitre", "section": "Ancien", "text": "ancien"},
            ], ensure_ascii=False))
            count = search_index.update(output, self.assembly(root))
            docs = json.loads((output / "search.json").read_text())
        self.assertEqual(count, 2)
        self.assertEqual([d["objectID"] for d in docs],
                         ["chap-un.html", "ocots-statement:thm:principal",
                          "ocots-statement:exo:premier"])

    def test_la_mise_a_jour_cree_l_index_si_quarto_ne_l_a_pas_encore_fait(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "site"
            output.mkdir()
            count = search_index.update(output, self.assembly(root))
            docs = json.loads((output / "search.json").read_text())
        self.assertEqual(count, 2)
        self.assertEqual(len(docs), 2)


    def test_un_index_invalide_est_refuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "site"
            output.mkdir()
            (output / "search.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "not a list"):
                search_index.update(output, self.assembly(root))

    def avec_index(self, root: Path, index: list[dict]) -> Path:
        """L'assemblage, avec un TD, un TP en deux langages et des marques d'index."""
        assembly = self.assembly(root)
        path = assembly / "numbering.json"
        numbering = json.loads(path.read_text())
        numbering["index"] = [{"definition": False, "words": [], **m} for m in index]
        for label, name in (("chap:un", "Chapitre"), ("td:1", "TD"), ("tp:1", "TP")):
            numbering["entries"][label] = {"name": name, "number": "1", "page": ""}
        numbering["files"] = [
            {"file": "chap.qmd", "page": "chap-un.html", "title": "Un chapitre",
             "label": "chap:un", "kind": "section"},
            {"file": "td.qmd", "page": "td-1.html", "title": "Un TD", "label": "td:1", "kind": "td"},
            {"file": "tp.qmd", "page": "tp-1-julia.html", "title": "Un TP", "label": "tp:1",
             "kind": "tp", "programming-pages": {"julia": "tp-1-julia.html",
                                                 "python": "tp-1-python.html"}}]
        numbering["lang"]["alternates"] = [{"name": "English"}]
        path.write_text(json.dumps(numbering))
        return assembly

    def test_les_renvois_de_l_index(self):
        index = [{"entry": "Suite bornée", "href": "chap-un.html#idx-1", "place": "Proposition 1.1.3",
                  "definition": True, "words": ["borne <sup>", "Suite bornee"]},
                 {"entry": "Suite bornée", "href": "chap-un.html#idx-2", "place": "Section 1.2"}]
        with tempfile.TemporaryDirectory() as tmp:
            entries = search_index.entries(self.avec_index(Path(tmp), index))[2:]
        self.assertEqual([(e["section"], e["href"], e["rank"]) for e in entries],
                         [("Suite bornée — Proposition 1.1.3", "chap-un.html#idx-1", 0),
                          ("Suite bornée — Section 1.2", "chap-un.html#idx-2", 1)])
        self.assertEqual(entries[0]["text"],
                         "<span hidden>borne &lt;sup&gt;, Suite bornee</span>Suite bornée")

    def test_un_enonce_qui_porte_deja_le_nom_de_la_notion_n_est_pas_repete(self):
        index = [{"entry": "Limite monotone", "href": "chap-un.html#idx-1", "definition": True,
                  "place": "Théorème 1.3.2", "words": ["Weierstrass"]}]
        with tempfile.TemporaryDirectory() as tmp:
            entries = search_index.entries(self.avec_index(Path(tmp), index))
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["rank"], 0)
        self.assertEqual(entries[0]["href"], "chap-un.html#thm:principal")
        self.assertIn("Weierstrass", entries[0]["text"])

    def test_chaque_page_dit_son_support(self):
        pages = ("chap-un", "td-1", "tp-1-julia", "tp-1-python", "journal")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assembly = self.avec_index(root, [])
            (root / "search.json").write_text(json.dumps(
                [{"href": f"{p}.html", "title": p,
                  "text": "\\[ \\newcommand{\\R}{\\mathbb{R}} \\]\nEnglish\nLe texte \\[x\\]"}
                 for p in pages]))
            search_index.update(root, assembly)
            first = (root / "search.json").read_text()
            search_index.update(root, assembly)  # un second build ne change rien
            self.assertEqual((root / "search.json").read_text(), first)
        docs = json.loads(first)[:5]
        self.assertEqual([d["title"] for d in docs],
                         ["Chapitre 1 — Un chapitre", "TD 1 — Un TD", "TP 1 — Un TP (Julia)",
                          "TP 1 — Un TP (Python)", "journal"])
        self.assertEqual([d.get("support", {}).get("label") for d in docs],
                         ["Cours", "TD", "TP", "TP", None])
        self.assertEqual({d["text"] for d in docs}, {"Le texte \\[x\\]"})

    def test_la_paraphrase_suit_la_langue(self):
        self.assertEqual(search_index.alias("Theorem", "Monotone limit",
                                            words("en")["strings"]["search-alias"]),
                         "theorem monotone limit")
        self.assertEqual(search_index.alias("Exercice", "", "{name} de {title}"), "")


class TestModele(unittest.TestCase):
    """Le modèle du site choisi par l'auteur (metadata.toml : model), passé à ocots-style."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.multiple(build, STYLE_TOKENS=Path(self.tmp.name) / "style.toml",
                                         STYLE_MODEL=Path(self.tmp.name) / "_build/model.toml")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_sans_modele(self):
        self.assertEqual(build.style_tokens({}), [])

    def test_le_modele_de_l_auteur(self):
        args = build.style_tokens({"model": "docs"})
        self.assertEqual(args, ["--tokens", str(build.STYLE_MODEL)])
        self.assertIn('model = "docs"', build.STYLE_MODEL.read_text())

    def test_apres_les_tokens_du_cours(self):
        build.STYLE_TOKENS.write_text("[sizes]\n")
        self.assertEqual(build.style_tokens({"model": "sobre"}),
                         ["--tokens", str(build.STYLE_TOKENS), "--tokens", str(build.STYLE_MODEL)])

    def test_un_nom_qui_n_en_est_pas_un(self):
        for model in ("Docs", 'poly"\nbox-form = "plain', 3):
            with self.subTest(model=model), self.assertRaises(host.BuildError):
                build.style_tokens({"model": model})

    @unittest.skipUnless((build.STYLE / "tests/test_models.py").exists(),
                         "ocots-style sans modèles (avant le lot 4)")
    def test_ocots_style_refuse_un_modele_inconnu(self):
        args = build.style_tokens({"model": "inconnu"})
        r = subprocess.run([sys.executable, str(build.STYLE / "bin/ocots-style"), "lint", *args,
                            "--root", self.tmp.name], capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("model = 'inconnu' is not one of [models]", r.stderr)


class TestFeuillesLocales(unittest.TestCase):
    """The style sheets of the repository (render/*.scss), after the shared style, and the
    scripts of the engine (render/assets/*.html)."""

    def test_the_example_has_none(self):
        # its styles are all in design-tokens (ocourses/demo-course.dev#187)
        self.assertEqual(host.LOCAL_STYLES, [])

    def test_a_sheet_is_an_input_of_the_build_the_server_and_the_linter(self):
        # in a repository with a sheet of its own: the engine finds its host from its place
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shutil.copytree(ROOT / "tools", root / "tools",
                            ignore=shutil.ignore_patterns("__pycache__", "tests"))
            (root / "render").mkdir()
            (root / "render/own.scss").write_text("")
            code = ("import json, build, host, server; print(json.dumps([host.LOCAL_STYLES, "
                    "build.GLOBAL_INPUTS, server.WATCHED, build.input_kind('render/own.scss', '')]))")
            r = subprocess.run([sys.executable, "-c", code], cwd=root / "tools",
                               capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stderr)
            sheets, inputs, watched, kind = json.loads(r.stdout)
        self.assertEqual(sheets, ["render/own.scss"])
        self.assertIn("render/own.scss", inputs)
        self.assertIn("render/own.scss", watched)
        self.assertEqual(kind, "style")
        self.assertIn("render/*.scss", build.STYLE_LINT)

    def test_chaque_script_local_est_inclus(self):
        formats = "\n".join((ROOT / "render" / f).read_text()
                            for f in ("_quarto.yml", "_slides.yml"))
        scripts = sorted((ROOT / "tools/render/assets").glob("*.html"))
        self.assertTrue(scripts)
        for script in scripts:
            self.assertIn(f"engine/assets/{script.name}", formats, script.name)


class TestBarre(unittest.TestCase):
    """La barre du haut se retire quand on descend pour lire et revient quand on remonte
    (#59, qui revient sur le défaut 8 de la revue de style) : c'est le comportement de
    Quarto quand la barre n'est pas épinglée (Headroom.js)."""

    def test_la_barre_n_est_pas_epinglee(self):
        lines = [l.split("#")[0].strip()
                 for l in (ROOT / "render/_quarto.yml").read_text().splitlines()]
        self.assertIn("navbar:", lines)
        self.assertNotIn("pinned: true", lines)


class TestFigures(unittest.TestCase):
    def largeur(self, sizes: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            tokens = Path(tmp) / "tokens.toml"
            tokens.write_text(f"[sizes]\n{sizes}\n")
            return build.figure_width(tokens)

    def test_la_colonne_du_texte(self):
        # régression : les figures étaient compilées pour 12,6 cm, la largeur de l'article
        # modèle ; 760 px de colonne, agrandis de 1,25 : 16,09 cm
        self.assertEqual(self.largeur('content-width = "760px"'), "16.09cm")

    def test_une_largeur_hors_px(self):
        with self.assertRaises(ValueError):
            self.largeur('content-width = "48rem"')

    def test_les_tokens_du_depot(self):
        self.assertRegex(build.figure_width(build.TOKENS), r"^\d+\.\d\dcm$")

    def test_le_script_sans_ses_arguments(self):
        r = subprocess.run([str(ROOT / "tools/tikz2svg.sh"), "a.tex", "a.svg"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage:", r.stderr)


class TestTogether(unittest.TestCase):
    """host.run_together: the figures, compiled side by side."""

    def test_the_results_come_in_order(self):
        done = []
        # the first one is the slowest
        host.run_together([[sys.executable, "-c", f"import time; time.sleep({t})"]
                           for t in (0.3, 0, 0)], done.append)
        self.assertEqual(done, [0, 1, 2])

    def test_only_the_first_failure_is_shown(self):
        done, err = [], io.StringIO()
        cmds = [[sys.executable, "-c", code] for code in
                ("", "print('first'); raise SystemExit(1)", "print('second'); raise SystemExit(1)")]
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(err), \
                tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(host, "FAILURE_LOG", Path(tmp) / "failed.log"), \
                self.assertRaisesRegex(host.BuildError, "first"):
            host.run_together(cmds, done.append)
        self.assertEqual(done, [0])
        self.assertIn("first", err.getvalue())
        self.assertNotIn("second", err.getvalue())


class TestMessages(unittest.TestCase):
    def test_information_a_un_prefixe_standard(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            host.say("message")
        self.assertEqual(out.getvalue(), "INFO: message\n")


class TestEchecs(unittest.TestCase):
    def test_le_journal_d_un_echec_est_encadre(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(host.BuildError):
                host.run([sys.executable, "-c", "print('sortie'); raise SystemExit(1)"])
        self.assertEqual(err.getvalue().splitlines(), ["---", "sortie", "---"])

    def test_ctrl_c_says_so_without_a_traceback(self):
        out = io.StringIO()
        with mock.patch.object(build, "build_pdf", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stdout(out):
            self.assertEqual(build.main(["pdf"]), 130)
        self.assertEqual(out.getvalue(), "\nInterrompu\n")

    def test_a_crash_of_quarto_does_not_stop_the_build(self):
        # regression: Deno died at its start (139) and ./build pdf stopped
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "quarto"
            fake.write_text(f'#!/bin/sh\n[ -e "{tmp}/seen" ] && exit 0\ntouch "{tmp}/seen"\nexit 139\n')
            fake.chmod(0o755)
            err = io.StringIO()
            with (mock.patch.dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}"),
                  mock.patch.dict(host.ENV, PATH=f"{tmp}:{os.environ['PATH']}"),
                  contextlib.redirect_stderr(err), contextlib.redirect_stdout(err)):
                host.run(["quarto", "render", "page.qmd"], cwd=Path(tmp))
            self.assertIn("run again (2 of 3)", err.getvalue())

    def test_une_sous_commande_silencieuse_ne_produit_qu_une_erreur(self):
        def fails(*args, **kwargs):
            host.run([sys.executable, "-c", "raise SystemExit(1)"], quiet=False)

        err = io.StringIO()
        with mock.patch.object(build, "build_pdf", side_effect=fails):
            with contextlib.redirect_stderr(err):
                status = build.main(["pdf"])
        self.assertEqual(status, 1)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, err.getvalue())
        self.assertIn("ERROR: failed:", lines[0])

    def test_l_assembleur_relaye_garde_ses_couleurs_sur_un_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            tools = ROOT / "tools"
            fake = tmp / "fake-python"
            fake.write_text(f"#!{sys.executable}\n"
                            "import sys\n"
                            f"sys.path.insert(0, {str(tools)!r})\n"
                            "import console\n"
                            "console.error('relais de test')\n")
            fake.chmod(0o755)
            missing_lean = tmp / "pas-de-lean"
            runner = (
                "import sys\n"
                "from pathlib import Path\n"
                f"sys.path.insert(0, {str(tools)!r})\n"
                "import build, lean_library\n"
                "build._themed = True\n"
                f"lean_library.LEAN = Path({str(missing_lean)!r})\n"
                f"sys.executable = {str(fake)!r}\n"
                "build.assemble('dev')\n"
            )
            env = dict(os.environ)
            env.pop("NO_COLOR", None)
            env.pop("CLICOLOR_FORCE", None)
            env["TERM"] = "xterm"
            master, slave = pty.openpty()
            try:
                proc = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.DEVNULL,
                                        stdout=slave, stderr=slave, env=env, close_fds=True)
            finally:
                os.close(slave)
            chunks = []
            while True:
                ready, _, _ = select.select([master], [], [], 5)
                if not ready:
                    break
                try:
                    data = os.read(master, 4096)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
                if proc.poll() is not None:
                    continue
            os.close(master)
            status = proc.wait(timeout=5)
            output = b"".join(chunks).decode(errors="replace")
        self.assertEqual(status, 0, output)
        self.assertIn("\x1b[1m\x1b[31mERROR: relais de test\x1b[0m", output)


class TestSettings(unittest.TestCase):
    """What build.toml turns on or off (settings.py reads it; tests/test_settings.py)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ran = []
        for module, name, value in (
                (host, "ROOT", self.root),
                (host, "INTERNAL", self.root / "out/internal"),
                (lean_library, "LEAN", self.root / "lean"),
                (host, "run", lambda cmd, **kw: self.ran.append(" ".join(cmd))),
                (build, "assemble", lambda *a, **kw: None),
                (build, "check_quarto", lambda: None),
                (host, "build_languages", lambda: [None])):
            p = mock.patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)

    def write(self, lean="false", julia="false", personal="true"):
        for folder in ("lean", "code"):
            (self.root / folder).mkdir(exist_ok=True)
        (self.root / "build.toml").write_text(
            f"schema = 1\n[steps]\nlean = {lean}\njulia = {julia}\n"
            f"[checks]\npersonal-data = {personal}\n")

    def test_no_build_toml(self):
        with self.assertRaisesRegex(host.BuildError, "no file build.toml"):
            build.test()

    def test_the_checks_of_the_test_command(self):
        def commands(**on):
            self.write(**on)
            self.ran.clear()
            build.test()
            return "\n".join(self.ran)
        self.assertIn("donnees_personnelles.py", commands())
        self.assertNotIn("Pkg.test", commands())
        self.assertNotIn("donnees_personnelles.py", commands(personal="false"))
        self.assertNotIn("Pkg.test", commands(julia="true"))  # code/ is not a package
        (self.root / "code/Project.toml").write_text("")
        self.assertIn("Pkg.test", commands(julia="true"))

    def test_a_crash_leaves_no_check_of_the_text_as_done(self):
        # the first language is read, the engine crashes in the second one
        self.write()
        def assemble(edition, language=None):
            if language is None:
                raise RuntimeError("crash")
            build.RESULTS.add(language, {"index": {"status": "ran", "findings": [], "ignored": []}})
        with mock.patch.object(build, "assemble", assemble), \
                mock.patch.object(host, "build_languages", lambda: ["en", None]), \
                self.assertRaisesRegex(RuntimeError, "crash"):
            build.test()
        written = json.loads((self.root / "out/internal/checks.json").read_text())
        status = {c["name"]: c["status"] for c in written["checks"]}
        self.assertEqual((status["personal-data"], status["index"]), ("ran", "skipped"))

    def test_serve_forgets_the_results_of_the_build_before(self):
        def serve(which, home, rebuild, port, open_browser):
            rebuild()
            rebuild()
        def build_sites(review, language):
            build.RESULTS.ran("index", ["a warning"])
        with mock.patch.object(build.server, "serve", serve), \
                mock.patch.object(build, "build_sites", build_sites):
            build.serve(True, 8000, False)
        self.assertEqual(len(build.RESULTS.checks["index"]["findings"]), 1)

    def test_lean_is_off_even_with_its_folder(self):
        self.write()
        with mock.patch.object(lean_library, "share_lean_packages") as share:
            lean_library.lean_status(force=True)
            share.assert_not_called()

    def test_lean_is_on(self):
        self.write(lean="true")
        with mock.patch.object(lean_library, "share_lean_packages",
                               side_effect=RuntimeError("reached")):
            with self.assertRaisesRegex(RuntimeError, "reached"):
                lean_library.lean_status()

    def test_the_experiments_need_julia(self):
        (self.root / "code/experiments").mkdir(parents=True)
        (self.root / "code/experiments/a.jl").write_text("")
        self.write()
        build.data()
        self.assertEqual(self.ran, [])
        self.write(julia="true")
        build.data()
        self.assertEqual(self.ran, ["julia a.jl"])  # no package to install
        self.ran.clear()
        (self.root / "code/experiments/Project.toml").write_text("")
        build.data()
        self.assertIn("Pkg.instantiate()", self.ran[0])
        self.assertEqual(self.ran[1], "julia --project=. a.jl")


class TestChosenPdfs(unittest.TestCase):
    PDFS = [{"name": n} for n in ("poly", "complements", "td-1-enonce", "transparents-16x9",
                                  "transparents-4x3")]

    def names(self, *asked):
        return [d["name"] for d in build.chosen_pdfs(list(asked), self.PDFS)]

    def test_without_a_name_every_pdf(self):
        self.assertEqual(self.names(), [d["name"] for d in self.PDFS])

    def test_the_documents_asked_for(self):
        self.assertEqual(self.names("poly"), ["poly"])
        self.assertEqual(self.names("td-1-enonce", "poly"), ["poly", "td-1-enonce"])
        self.assertEqual(self.names("transparents-4x3"), ["transparents-4x3"])

    def test_the_slides_in_both_formats(self):
        self.assertEqual(self.names("transparents"), ["transparents-16x9", "transparents-4x3"])

    def test_an_unknown_document(self):
        with self.assertRaisesRegex(host.BuildError, "no PDF 'td-2'; there are: poly, compl"):
            self.names("poly", "td-2")

    def test_only_the_document_asked_for_is_rendered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            ran = []

            def run(cmd, **_):
                ran.append(cmd[2])
                name = cmd[2].removesuffix(".qmd")
                (root / "render" / build.SCRATCH).mkdir(parents=True, exist_ok=True)
                (root / "render" / build.SCRATCH / f"{name}.pdf").write_text("new")
                (root / "render" / f"{name}.aux").write_text("")
            (root / "assembly").mkdir()
            (root / "pdf").mkdir()
            (root / "pdf/complements.pdf").write_text("old")
            docs = [d | {"files": []} for d in self.PDFS]
            with (mock.patch.object(host, "RENDER", root / "render"),
                  mock.patch.object(host, "pdf_dir", lambda _: root / "pdf"),
                  mock.patch.object(host, "documents", lambda *_: docs),
                  mock.patch.object(host, "build_languages", lambda *_: [None]),
                  mock.patch.object(host, "run", run),
                  mock.patch.object(host, "run_detail", lambda *_: None),
                  mock.patch.object(build, "assemble", lambda *_: root / "assembly"),
                  contextlib.redirect_stdout(io.StringIO())):
                self.assertEqual(build.build_pdf(names=["poly"]), root / "pdf/poly.pdf")
            self.assertEqual(ran, ["poly.qmd"])
            self.assertEqual((root / "pdf/complements.pdf").read_text(), "old")


class TestClean(unittest.TestCase):
    def test_the_generated_files_only(self):
        """A style sheet of the repository may bear the name of a generated document."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "render").mkdir()
            styles = ["transparents.scss", "poly.scss"]
            generated = ["transparents-16x9.tex", "poly.aux", "chap-one.qmd"]
            for name in styles + generated:
                (root / "render" / name).write_text("x")
            with (mock.patch.object(host, "ROOT", root),
                  mock.patch.object(host, "RENDER", root / "render"),
                  mock.patch.object(host, "OUT", root / "out"),
                  mock.patch.object(server, "stop", lambda: None),
                  contextlib.redirect_stdout(io.StringIO())):
                build.clean()
            self.assertEqual(sorted(p.name for p in (root / "render").iterdir()), sorted(styles))


class TestSourceOf(unittest.TestCase):
    LINES = ["/-- Un énoncé. -/", "theorem a (n : Nat) :", "    n = n := by", "  rfl", ""]

    def test_a_theorem_is_cut(self):
        d = lean_library.source_of(self.LINES, 1, 4, [3, 10])
        self.assertEqual(d["statement"], "/-- Un énoncé. -/\ntheorem a (n : Nat) :\n    n = n")
        self.assertEqual(d["proof"], " := by\n  rfl")
        self.assertEqual(d["statement"] + d["proof"], d["code"])

    def test_without_a_place_only_the_code(self):
        self.assertEqual(lean_library.source_of(self.LINES, 2, 4, None),
                         {"code": "theorem a (n : Nat) :\n    n = n := by\n  rfl"})


class TestCheckQuarto(unittest.TestCase):
    """What render/_quarto.yml of a repository must load."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.render = Path(tmp.name)
        for name in ("_quarto.yml", "_slides.yml"):
            shutil.copy(ROOT / "render" / name, self.render / name)
        p = mock.patch.object(host, "RENDER", self.render)
        p.start()
        self.addCleanup(p.stop)

    def test_the_example(self):
        build.check_quarto()

    def test_what_is_missing(self):
        yml = self.render / "_quarto.yml"
        text = yml.read_text()
        for name in ("engine/filters/ocots.lua", "engine/assets/search-groups.html"):
            yml.write_text(text.replace(name, "x"))
            with self.assertRaisesRegex(host.BuildError, name):
                build.check_quarto()
        yml.write_text(text)
        style = self.render / "ocots-style/assets"
        style.mkdir(parents=True)
        (style / "new.html").write_text("")
        with mock.patch.object(build, "STYLE", style.parent), \
                self.assertRaisesRegex(host.BuildError, "ocots-style/assets/new.html"):
            build.check_quarto()
        (self.render / "forgotten.scss").write_text("")
        with self.assertRaisesRegex(host.BuildError, "forgotten.scss"):
            build.check_quarto()


class TestCommande(unittest.TestCase):
    def run_build(self, *args):
        return subprocess.run([str(ROOT / "build"), *args], capture_output=True, text=True,
                              cwd=ROOT, check=False)

    def test_l_aide(self):
        r = self.run_build("--help")
        self.assertEqual(r.returncode, 0)
        for group in ("See", "Build", "Check", "Maintain"):
            self.assertIn(group, r.stdout)
        self.assertIn("--no-color anywhere", r.stdout)
        self.assertIn("transparents", self.run_build("help", "open").stdout)

    def test_une_commande_inconnue(self):
        r = self.run_build("nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown command 'nope'", r.stderr)

    def test_une_langue_inconnue(self):
        r = self.run_build("open", "--lang", "xx")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--lang xx: not a language", r.stderr)
        self.assertIn("ERROR:", r.stderr)

    def test_no_color_desactive_la_couleur_forcee(self):
        env = dict(os.environ, TERM="xterm", CLICOLOR_FORCE="1")
        env.pop("NO_COLOR", None)
        for argv in (["open", "--lang", "xx", "--no-color"],
                     ["--no-color", "open", "--lang", "xx"]):
            with self.subTest(argv=argv):
                r = subprocess.run([str(ROOT / "build"), *argv],
                                   capture_output=True, text=True, cwd=ROOT, env=env, check=False)
                self.assertEqual(r.returncode, 1)
                self.assertIn("ERROR:", r.stderr)
                self.assertNotIn("\x1b[", r.stderr)

    def test_no_color_vaut_aussi_pour_une_commande_inconnue(self):
        env = dict(os.environ, TERM="xterm", CLICOLOR_FORCE="1")
        env.pop("NO_COLOR", None)
        r = subprocess.run([str(ROOT / "build"), "--no-color", "nope"],
                           capture_output=True, text=True, cwd=ROOT, env=env, check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("ERROR:", r.stderr)
        self.assertNotIn("\x1b[", r.stderr)

    def test_la_couleur_forcee_colore_les_erreurs(self):
        env = dict(os.environ, TERM="xterm", CLICOLOR_FORCE="1")
        env.pop("NO_COLOR", None)
        r = subprocess.run([str(ROOT / "build"), "open", "--lang", "xx"],
                           capture_output=True, text=True, cwd=ROOT, env=env, check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR:", r.stderr)
        self.assertIn("\x1b[", r.stderr)



if __name__ == "__main__":
    unittest.main()
