"""Tests du contrôle des données personnelles : des données synthétiques, écrites ici."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from donnees_personnelles import faults_of  # noqa: E402

CONFIG = {"domaines": ["example.org"], "autorises": ["data/exemple.csv"]}


def check(path, text=""):
    return faults_of(path, text.encode(), CONFIG)


class TestChemins(unittest.TestCase):
    def test_dossiers_de_l_annee(self):
        for path in ["prive/a.md", "exams/2026/notes/s1.txt", "td/Emargement/x.pdf",
                     "rendus/tp1/Nom_tp1.jl"]:
            self.assertTrue(check(path), path)

    def test_tableurs(self):
        for path in ["exams/2026-2027/session1/notes.csv", "x.xlsx", "x.ods", "x.tsv"]:
            self.assertTrue(check(path), path)

    def test_liste_blanche(self):
        self.assertEqual(check("data/exemple.csv", "nom,prenom,note\n"), [])

    def test_contenu_ordinaire(self):
        self.assertEqual(check("content/1-suites/suites.qmd",
                               "La note de bas de page cite le nom d'un théorème."), [])


class TestContenus(unittest.TestCase):
    def test_en_tete_nominatif(self):
        self.assertTrue(check("a.md", "| Nom | Prénom | Groupe |\n|---|---|---|\n"))
        self.assertTrue(check("a.txt", "NOM;PRENOM;NOTE\n"))
        self.assertTrue(check("a.txt", "nom,note_examen,groupe\n"))
        self.assertTrue(check("a.csv.txt", "numero_etudiant,nom,prenom,email,note_td\n"))

    def test_une_phrase_qui_decrit_la_regle(self):
        self.assertEqual(check("a.md", "- en-tête nom/prénom ou nom/note, adresse, numéro\n"), [])

    def test_adresses(self):
        self.assertTrue(check("a.md", "Écrire à jean.dupont@etu.univ.fr"))
        self.assertEqual(check("a.md", "Écrire à enseignant@example.org"), [])
        self.assertEqual(check("a.yml", "uses: ocourses/agents/x.yml@v0.6.0"), [])

    def test_adresse_absente_du_message(self):
        faults = check("a.md", "jean.dupont@etu.univ.fr")
        self.assertNotIn("jean.dupont", " ".join(faults))

    def test_numero_etudiant_dans_un_tableau(self):
        self.assertTrue(check("a.txt", "21000001;X;Y\n"))
        self.assertEqual(check("a.md", "En 21000001 cas sur cent."), [])


if __name__ == "__main__":
    unittest.main()
