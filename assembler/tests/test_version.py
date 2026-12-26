"""Tests de la version d'un cours (assembler/version.py)."""

import unittest

from assembler.version import compute

META = {"language": "fr", "year": "2026-2027"}
JOURNAL = "# Journal\n\n## À venir\n\n- rien\n\n## 0.1.0\n\n- première version\n"


class TestVersion(unittest.TestCase):
    def test_build_de_version(self):
        status, errors, warnings = compute(META, "0.1.0", "v0.1.0", JOURNAL)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(status.markdown(""), "**Version 0.1.0** · année 2026-2027")

    def test_build_de_developpement(self):
        status, errors, _ = compute(META, None, "v0.1.0", JOURNAL)
        self.assertEqual(errors, [])
        self.assertIn("**Version de développement** (après 0.1.0)", status.markdown())
        status, _, _ = compute(META, None, None, JOURNAL)
        self.assertIn("aucune version publiée", status.markdown())

    def test_l_annee_manque_a_un_cours_pas_a_un_document(self):
        for kind, warned in (("course", 1), ("document", 0)):
            _, _, warnings = compute({"language": "fr", "kind": kind}, "0.1.0", "v0.1.0", JOURNAL)
            self.assertEqual(len(warnings), warned)

    def test_sans_l_annee(self):
        # la page de titre du poly porte déjà l'année, comme date (#42)
        status, _, _ = compute(META, "0.1.0", "v0.1.0", JOURNAL)
        self.assertEqual(status.markdown("j.html", year=False),
                         "**Version 0.1.0** · [journal des versions](j.html)")

    def test_le_journal_seul(self):
        # le pied de la première page d'un TD (#127)
        status, _, _ = compute(META, "0.1.0", "v0.1.0", JOURNAL)
        self.assertEqual(status.journal("j.html"), "[journal des versions](j.html)")
        status, _, _ = compute(META | {"language": "en"}, "0.1.0", "v0.1.0", JOURNAL)
        self.assertEqual(status.journal("j.html"), "[changelog](j.html)")

    def test_la_version_en_pastille(self):
        # l'accueil du site : la version dans une pastille, la suite après (revue de style)
        status, _, _ = compute(META, "0.1.0", "v0.1.0", JOURNAL)
        self.assertEqual(status.markdown(badge=True),
                         "[Version 0.1.0]{.ocots-version} · année 2026-2027 · "
                         "[journal des versions](journal.html)")
        status, _, _ = compute(META, None, "v0.1.0", JOURNAL)
        self.assertTrue(status.markdown(badge=True).startswith(
            "[Version de développement]{.ocots-version} · après 0.1.0 · année"))
        status, _, _ = compute(META, None, None, JOURNAL)
        self.assertTrue(status.markdown(badge=True).startswith(
            "[Version de développement]{.ocots-version} · aucune version publiée · année"))

    def test_une_version_sans_entree_au_journal(self):
        _, errors, _ = compute(META, "0.2.0", "v0.2.0", JOURNAL)
        self.assertEqual(len(errors), 1)

    def test_pas_de_journal(self):
        self.assertEqual(len(compute(META, "0.1.0", None, None)[1]), 1)  # erreur
        self.assertEqual(len(compute(META, None, None, None)[2]), 1)     # avertissement

    def test_developpement_sans_entree_a_venir(self):
        _, _, warnings = compute(META, None, None, "# Journal\n\n## 0.1.0\n")
        self.assertEqual(len(warnings), 1)
        self.assertIn("'## À venir'", warnings[0])
        _, _, warnings = compute(META | {"language": "en"}, None, None, "# J\n\n## 0.1.0\n")
        self.assertIn("'## Unreleased'", warnings[0])


if __name__ == "__main__":
    unittest.main()
