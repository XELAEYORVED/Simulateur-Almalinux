"""La solution complète de GR1, GR2 et d'un examen aléatoire doit donner 20/20."""
import random
import unittest

from helpers import new_shell
from sim.grader import grade
from sim.missions import MISSIONS, generate_params, run_solution


class TestSolutionsCompletes(unittest.TestCase):
    def play(self, variant, seed=1):
        sh = new_shell()
        p = generate_params(variant, random.Random(seed), sh.m.today())
        for n in p["missions"]:
            run_solution(sh, MISSIONS[n], p)
        note, lignes = grade(sh.m, p, p["missions"], sh)
        details = [(l["num"], l["result"].manquants()) for l in lignes if l["status"] != "ok"]
        return note, details, p

    def test_gr1_20_sur_20(self):
        note, details, p = self.play("GR1")
        self.assertEqual(p["missions"], list(range(1, 12)))
        self.assertEqual(note, 20.0, details)

    def test_gr2_20_sur_20(self):
        note, details, p = self.play("GR2")
        self.assertEqual(p["missions"], list(range(1, 14)))
        self.assertEqual(note, 20.0, details)

    def test_aleatoire_20_sur_20(self):
        for seed in range(6):
            note, details, p = self.play("ALEA", seed)
            self.assertEqual(note, 20.0, (seed, details))

    def test_machine_vierge_0(self):
        sh = new_shell()
        p = generate_params("GR2", random.Random(0), sh.m.today())
        note, lignes = grade(sh.m, p, p["missions"], sh)
        self.assertLess(note, 2.0)

    def test_chaque_mission_isolee(self):
        """Entraînement par mission : prérequis + solution = 100 %."""
        for n in range(1, 14):
            for variant in ("GR1", "GR2"):
                sh = new_shell()
                p = generate_params(variant, random.Random(n), sh.m.today())
                if n != 1:
                    MISSIONS[n].setup(sh, p)
                run_solution(sh, MISSIONS[n], p)
                r = MISSIONS[n].check(sh.m, p, sh)
                self.assertEqual(r.status, "ok", (n, variant, r.manquants()))

    def test_penalite_indices(self):
        sh = new_shell()
        p = generate_params("GR1", random.Random(0), sh.m.today())
        for n in p["missions"]:
            run_solution(sh, MISSIONS[n], p)
        note, _ = grade(sh.m, p, p["missions"], sh, hints={"1": 2}, solutions={"2": True})
        self.assertLess(note, 20.0)
        self.assertGreater(note, 18.0)


if __name__ == "__main__":
    unittest.main()
