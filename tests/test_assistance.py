"""indice / verifier / pourquoi doivent être refusés en examen sans assistance."""
import random
import unittest

from helpers import Collect
from sim.exam import ExamSession
from sim.missions import MISSIONS
from sim.progress import Progress


class TestAssistance(unittest.TestCase):
    def session(self, mode, inputs):
        out = Collect()
        ses = ExamSession(Progress(persist=False), "GR1", mode=mode, rng=random.Random(1), inputs=inputs, write=out)
        return ses, out

    def test_refus_sans_assistance(self):
        inputs = ["", "indice 1", "verifier 1", "pourquoi 1", "aide", "useradd toto", "quitter", "o"]
        ses, out = self.session("sans", inputs)
        res = ses.run()
        self.assertIsNone(res)
        self.assertEqual(out.text.count("Commande désactivée en examen sans assistance."), 4)
        self.assertNotIn("Indice 1/3", out.text)
        self.assertFalse(ses.sh.assist)
        self.assertTrue(ses.m.user("toto"))

    def test_pas_d_aide_automatique_sans_assistance(self):
        inputs = ["", "lss", "chage -M 1 lastuser", "quitter", "o"]
        ses, out = self.session("sans", inputs)
        ses.run()
        self.assertNotIn("vouliez-vous dire", out.text)
        self.assertNotIn("💡", out.text)

    def test_disponibles_avec_assistance(self):
        inputs = ["", "indice 1", "indice 1", "verifier 1", "pourquoi 1", "quitter", "o"]
        ses, out = self.session("assist", inputs)
        ses.run()
        self.assertIn("Indice 2/3", out.text)
        self.assertIn("Question 1", out.text)
        self.assertIn("Pourquoi", out.text)
        self.assertEqual(ses.hints.get("1"), 2)

    def test_solution_apres_3_echecs(self):
        inputs = ["", "verifier 2", "verifier 2", "verifier 2", "o", "quitter", "o"]
        ses, out = self.session("assist", inputs)
        ses.run()
        self.assertTrue(ses.solutions.get("2"))
        self.assertIn("Solution commentée", out.text)

    def test_correction_et_oral_sans_assistance(self):
        ses, out = self.session("sans", [])
        from sim.missions import run_solution
        for n in ses.nums:
            run_solution(ses.sh, MISSIONS[n], ses.p)
        ses.inputs.extend(["", "corriger", "o"] + ["chage -l lastuser"] * 5)
        note, lignes = ses.run()
        self.assertEqual(note, 20.0)
        self.assertIn("ORAL", out.text)
        self.assertIn("20.00 / 20", out.text)

    def test_temps_ecoule(self):
        ses, out = self.session("sans", ["", "corriger", "o"] + [""] * 5)
        ses.elapsed_before = 2 * 3600 + 5
        ses.run()
        self.assertIn("TEMPS ÉCOULÉ", out.text)


if __name__ == "__main__":
    unittest.main()
