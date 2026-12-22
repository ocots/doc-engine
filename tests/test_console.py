"""Tests de tools/console.py : activation des couleurs, variables d'environnement,
redirections et séparation stdout/stderr."""

import contextlib
import io
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import console  # noqa: E402


class Tty(io.StringIO):
    def isatty(self):
        return True


class TestActivation(unittest.TestCase):
    def environ(self, **values):
        return mock.patch.dict(os.environ, values, clear=True)

    def test_pas_d_ansi_hors_terminal(self):
        with self.environ():
            self.assertFalse(console.enabled(io.StringIO()))
            self.assertEqual(console.paint("texte", "red", stream=io.StringIO()), "texte")

    def test_de_l_ansi_sur_un_terminal(self):
        with self.environ(TERM="xterm"):
            stream = Tty()
            self.assertTrue(console.enabled(stream))
            self.assertEqual(console.paint("texte", "red", stream=stream),
                             "\x1b[31mtexte\x1b[0m")

    def test_no_color_l_emporte_sur_clicolor_force(self):
        with self.environ(NO_COLOR="1", CLICOLOR_FORCE="1", TERM="xterm"):
            self.assertFalse(console.enabled(Tty()))

    def test_clicolor_force_zero_desactive_la_couleur(self):
        with self.environ(CLICOLOR_FORCE="0", TERM="xterm"):
            self.assertFalse(console.enabled(io.StringIO()))
            self.assertFalse(console.enabled(Tty()))
        with self.environ(CLICOLOR_FORCE="1", TERM="xterm"):
            self.assertTrue(console.enabled(io.StringIO()))

    def test_term_dumb_desactive_la_couleur(self):
        with self.environ(TERM="dumb", CLICOLOR_FORCE="1"):
            self.assertFalse(console.enabled(Tty()))

    def test_disable_pose_no_color_pour_les_processus_enfants(self):
        with self.environ(TERM="xterm", CLICOLOR_FORCE="1"):
            stream = Tty()
            self.assertTrue(console.enabled(stream))
            console.disable()
            self.assertFalse(console.enabled(stream))
            self.assertEqual(os.environ["NO_COLOR"], "1")


class TestNiveaux(unittest.TestCase):
    def test_une_ligne_de_suite_sans_prefixe(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            console.error("  détail", prefix=False)
        self.assertEqual(err.getvalue(), "  détail\n")


class TestFlux(unittest.TestCase):
    def test_redirect_stdout_et_stderr_sont_respectes(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True):
            with contextlib.redirect_stdout(out):
                console.info("info")
                console.ok("ok")
            with contextlib.redirect_stderr(err):
                console.warning("warning")
                console.error("error")
        self.assertEqual(out.getvalue(), "INFO: info\nok\n")
        self.assertEqual(err.getvalue(), "WARNING: warning\nERROR: error\n")

    def test_info_et_ok_sur_stdout_warning_et_error_sur_stderr(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True):
            console.info("info", stream=out)
            console.ok("ok", stream=out)
            console.warning("warning", stream=err)
            console.error("error", stream=err)
        self.assertEqual(out.getvalue(), "INFO: info\nok\n")
        self.assertEqual(err.getvalue(), "WARNING: warning\nERROR: error\n")


if __name__ == "__main__":
    unittest.main()
