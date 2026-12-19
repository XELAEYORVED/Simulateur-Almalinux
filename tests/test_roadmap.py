"""Chaque exercice de la roadmap doit être réussissable avec sa solution ; quiz et oral cohérents."""
import random
import unittest

from helpers import new_shell, Collect
from sim.contenu import ETAPES, CUSTOM
from sim.contenu.oral import QUESTIONS
from sim.oral import match_groups
from sim.progress import Progress
from sim.roadmap import Ex, run_cmds, Roadmap


class TestExercices(unittest.TestCase):
    def test_exercices_guides_reussissables(self):
        for e in ETAPES:
            for i, x in enumerate(e["exercices"], 1):
                sh = new_shell()
                run_cmds(sh, x.get("setup"))
                ex = Ex(sh)
                sh.write = lambda s, ex=ex: ex.outbuf.append(s)
                for c in x["solution"]:
                    if callable(c):
                        c = c(sh.m)
                    if isinstance(c, (tuple, list)):
                        sh.feed(list(c[1]))
                        c = c[0]
                    ex.cmds.append(c)
                    sh.run_line(c)
                r = x["check"](sh.m, ex)
                self.assertIs(r, True, "étape %d exercice %d : %s" % (e["num"], i, r))

    def test_exercices_non_reussis_au_depart(self):
        """Sur une machine vierge, un exercice ne doit pas être déjà réussi."""
        for e in ETAPES:
            for i, x in enumerate(e["exercices"], 1):
                sh = new_shell()
                run_cmds(sh, x.get("setup"))
                r = x["check"](sh.m, Ex(sh))
                self.assertIsNot(r, True, "étape %d exercice %d réussi sans rien faire" % (e["num"], i))

    def test_libres_custom(self):
        for name, c in CUSTOM.items():
            for seed in range(4):
                p = c["gen"](random.Random(seed))
                sh = new_shell()
                if c["setup"]:
                    c["setup"](sh, p)
                for cmd, inputs, comment in c["solution"](sh.m, p):
                    sh.feed(list(inputs))
                    sh.run_line(cmd)
                r = c["check"](sh.m, p, sh)
                self.assertEqual(r.status, "ok", (name, seed, r.manquants()))

    def test_quiz_coherents(self):
        for e in ETAPES:
            if e["num"] < 13:
                self.assertEqual(len(e["quiz"]), 5, e["titre"])
                self.assertGreaterEqual(len(e["exercices"]), 3, e["titre"])
                self.assertLessEqual(len(e["lecon"]), 3, e["titre"])
            for q in e["quiz"]:
                self.assertTrue(match_groups(q["reponse"], q["ok"]), q["q"])
                self.assertFalse(match_groups("je ne sais pas", q["ok"]), q["q"])

    def test_oral_coherent(self):
        for q in QUESTIONS:
            self.assertTrue(match_groups(q["reponse"], q["ok"]), q["q"])
            self.assertFalse(match_groups("aucune idee", q["ok"]), q["q"])


class TestMoteur(unittest.TestCase):
    def test_etape_0_de_bout_en_bout(self):
        """Joue l'étape 0 entière au clavier simulé : elle doit être validée."""
        e = ETAPES[0]
        inputs = []
        inputs += [""] * len(e["lecon"])                       # pages de leçon
        inputs += [d["cmd"] for d in e["demo"]]                 # démo recopiée
        for x in e["exercices"]:                                # exercices guidés
            for c in x["solution"]:
                if isinstance(c, tuple):
                    inputs.append(c[0])
                    inputs += c[1]
                else:
                    inputs.append(c)
        rng = random.Random(4)
        p = CUSTOM["survie"]["gen"](random.Random(4))
        rng2 = random.Random(4)
        prog = Progress(persist=False)
        out = Collect()
        rm = Roadmap(prog, inputs=inputs, write=out, rng=rng2)
        # exercice libre : on rejoue la solution générée avec le même tirage
        p = CUSTOM["survie"]["gen"](random.Random(4))
        rm.rng = random.Random(4)
        sol = CUSTOM["survie"]["solution"](None, p)
        inputs += [c for c, i, x in sol] + ["corriger"]
        qs = list(e["quiz"])
        random.Random(0).shuffle(qs)
        rm_quiz_rng = random.Random(0)

        # le quiz est mélangé avec rm.rng : on répond via les bonnes réponses dans l'ordre mélangé
        class R(random.Random):
            pass
        orig_quiz = rm.quiz

        def quiz(e2):
            rm.rng = random.Random(0)
            order = list(e2["quiz"])
            random.Random(0).shuffle(order)
            inputs.extend(q["reponse"] for q in order)
            inputs.append("")  # pause finale
            return orig_quiz(e2)
        rm.quiz = quiz
        score = rm.run_step(0, parts=("lecon", "demo", "exercices", "libre", "quiz"))
        self.assertEqual(score, 100, out.text[-3000:])
        self.assertTrue(prog.validated(0))
        self.assertTrue(prog.unlocked(1))
        self.assertFalse(prog.unlocked(2))


if __name__ == "__main__":
    unittest.main()
