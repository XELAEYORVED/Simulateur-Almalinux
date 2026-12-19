"""Moteur de la roadmap : leçon → démo → exercices guidés → exercice libre → quiz → validation."""
import random
import re

from . import ui
from .contenu import ETAPES, CUSTOM
from .exam import ExamSession, make_shell, show_errors, show_progress
from .machine import Machine
from .missions import MISSIONS, generate_params
from .oral import match_groups, normalize
from .terminal import Console, pause, ask, StopConsole

SEUIL = 80


class AbortStep(Exception):
    """L'élève a tapé « menu » : on abandonne l'étape en cours."""


class Ex(object):
    """Ce que l'élève a fait pendant un exercice (pour les vérifications)."""

    def __init__(self, sh, p=None):
        self.sh = sh
        self.cmds = []
        self.outbuf = []
        self.p = p or {}

    @property
    def out(self):
        return "".join(self.outbuf)


def run_cmds(sh, cmds):
    """Exécute silencieusement des commandes de préparation (str, (str, [saisies]) ou fonction(m))."""
    saved = sh.write
    saved_assist = sh.assist
    sh.write = lambda s: None
    sh.assist = False
    try:
        for c in cmds or []:
            if callable(c):
                c = c(sh.m)
            if isinstance(c, (tuple, list)):
                sh.feed(list(c[1]))
                sh.run_line(c[0], record=False)
            else:
                sh.run_line(c, record=False)
    finally:
        sh.write = saved
        sh.assist = saved_assist
        sh.queue = []


def fmt_solution(sol, m):
    res = []
    for c in sol:
        if callable(c):
            c = c(m)
        if isinstance(c, (tuple, list)):
            res.append("%s   ⟶ dans l'éditeur/fdisk : %s" % (c[0], " | ".join(x if x else "(Entrée)" for x in c[1])))
        else:
            res.append(c)
    return res


class Roadmap(object):
    def __init__(self, progress, inputs=None, write=print, rng=None):
        self.progress = progress
        self.inputs = inputs
        self.write = write
        self.rng = rng or random.Random()

    # ------------------------------------------------------------ outils
    def new_shell(self, assist=True):
        m = Machine()
        sh = make_shell(m, self.write, self.inputs, assist)
        sh.reset_sessions(quiet=True)
        return sh

    def ask(self, prompt):
        v = ask(prompt, self.inputs)
        if v.strip() in ("menu", "quitter"):
            raise AbortStep()
        return v

    def pause(self):
        v = pause(None, inputs=self.inputs)
        if v and v.strip() in ("menu", "quitter"):
            raise AbortStep()

    # ------------------------------------------------------------ menu
    def menu(self):
        while True:
            self.write(ui.titre("ROADMAP D'APPRENTISSAGE", ui.green))
            for e in ETAPES:
                n = e["num"]
                st = self.progress.step(n)
                if st.get("valide"):
                    mark = ui.green("✅")
                elif self.progress.unlocked(n):
                    mark = ui.yellow("▶ ")
                else:
                    mark = ui.dim("🔒")
                miss = (" → missions " + ", ".join("M%d" % x for x in e["missions"])) if e["missions"] and n < 13 else \
                    (" → toutes les missions" if n == 13 else "")
                self.write("  %s %2d. %-34s %s" % (mark, n, e["titre"], ui.dim(miss)))
            self.write(ui.dim("\nNuméro de l'étape, « erreurs », « progression » ou « menu » pour revenir. "
                              "Pendant une étape, « menu » l'interrompt."))
            try:
                c = ask(ui.green("roadmap> "), self.inputs).strip()
            except EOFError:
                return
            if c in ("menu", "q", "quitter", ""):
                return
            if c == "debloquer":
                self.progress.data["debloque"] = True
                self.progress.save()
                self.write(ui.yellow("🔓 Toutes les étapes sont débloquées."))
                continue
            if c == "erreurs":
                show_errors(self.progress, self.write)
                continue
            if c == "progression":
                show_progress(self.progress, self.write)
                continue
            if c.isdigit() and int(c) < len(ETAPES):
                n = int(c)
                if not self.progress.unlocked(n):
                    self.write(ui.red("🔒 Étape verrouillée : valide d'abord l'étape %d." % (n - 1)))
                    continue
                try:
                    self.run_step(n)
                except AbortStep:
                    self.write(ui.yellow("Étape interrompue (non validée)."))

    # ------------------------------------------------------------ étape
    def run_step(self, n, parts=("revision", "lecon", "demo", "exercices", "libre", "quiz")):
        e = ETAPES[n]
        self.write(ui.titre("ÉTAPE %d — %s" % (n, e["titre"]), ui.green))
        if n == 13:
            self.show_lesson(e)
            ok, score, missing = self.revision(10)
            self.conclude(n, e, score, missing)
            return score
        if "revision" in parts:
            self.spaced_review(n)
        if "lecon" in parts:
            self.show_lesson(e)
        if "demo" in parts and e["demo"]:
            self.demo(e)
        if "exercices" in parts and e["exercices"]:
            self.guided(e)
        missing = []
        libre_ok = False
        if "libre" in parts:
            libre_ok, miss = self.free_exercise(e)
            missing += miss
        q_ok = 0
        if "quiz" in parts:
            q_ok, miss = self.quiz(e)
            missing += miss
        score = 50 * (1 if libre_ok else 0) + 10 * q_ok
        self.conclude(n, e, score, missing)
        return score

    def conclude(self, n, e, score, missing):
        ok = score >= SEUIL
        self.progress.record_step(n, score, ok)
        self.write(ui.titre("RÉSULTAT DE L'ÉTAPE %d : %d %%" % (n, score), ui.green if ok else ui.red))
        if self.progress.persist:
            self.write(ui.dim("💾 Résultat enregistré dans ta progression."))
        if ok:
            self.write(ui.green("✅ Étape validée !") + (" L'étape %d est débloquée." % (n + 1) if n < 13 else
                                                        " 🎉 Roadmap terminée : l'examen SANS assistance est débloqué."))
        else:
            self.write(ui.red("Étape non validée (il faut %d %% : exercice libre réussi + au moins 3/5 au quiz)." % SEUIL))
            self.write(ui.bold("À revoir précisément :"))
            for msm in missing:
                self.write(ui.yellow("  • " + msm))
            self.write(ui.yellow("  • Notion : " + e["revoir"]))
            self.write(ui.dim("Recommence l'étape : les valeurs de l'exercice libre et l'ordre du quiz changeront."))
        self.pause()

    # ------------------------------------------------------------ leçon
    def show_lesson(self, e):
        for i, screen in enumerate(e["lecon"], 1):
            self.write(ui.sous_titre("Leçon — écran %d/%d" % (i, len(e["lecon"]))))
            self.write(screen)
            self.pause()

    # ------------------------------------------------------------ démo
    def demo(self, e):
        self.write(ui.sous_titre("Démo guidée : recopie chaque commande"))
        sh = self.new_shell()
        for d in e["demo"]:
            run_cmds(sh, d.get("setup"))
            self.write(ui.cyan("▶ ") + d["avant"])
            self.write(ui.dim("  Tape : ") + ui.bold(d["cmd"]) + ui.dim("   (ou « passer »)"))
            while True:
                line = self.ask(sh.prompt())
                if line.strip() == "passer":
                    break
                if line.strip() == "lecon":
                    self.show_lesson(e)
                    continue
                if " ".join(line.split()) == " ".join(d["cmd"].split()):
                    sh.run_line(line)
                    break
                self.write(ui.yellow("  Ce n'est pas exactement la commande. Recopie : ") + ui.bold(d["cmd"]))
            if d.get("apres"):
                self.write(ui.magenta("  💬 " + d["apres"]))

    # ------------------------------------------------------------ exercices guidés
    def guided(self, e, exercises=None, label="Exercices guidés"):
        exs = exercises if exercises is not None else e["exercices"]
        self.write(ui.sous_titre("%s (%d)" % (label, len(exs))))
        sh = self.new_shell()
        results = []
        for i, x in enumerate(exs, 1):
            results.append(self.one_exercise(sh, e, x, i, len(exs)))
        return results

    def one_exercise(self, sh, e, x, i, total):
        run_cmds(sh, x.get("setup"))
        ex = Ex(sh)
        state = {"done": False, "fail": False, "hint": 0}
        real_write = sh.write

        def w(s):
            ex.outbuf.append(s)
            real_write(s)
        sh.write = w
        self.write("\n" + ui.bold(ui.cyan("Exercice %d/%d : " % (i, total))) + x["consigne"])
        self.write(ui.dim("   (indice, verifier, solution, passer, lecon, erreurs)"))

        def check():
            try:
                r = x["check"](sh.m, ex)
            except Exception as err:
                r = "vérification impossible (%s)" % err
            return r

        def after(line):
            ex.cmds.append(line)
            if check() is True:
                state["done"] = True
        def sp_indice(a):
            h = x.get("indices", [])
            if state["hint"] < len(h):
                state["hint"] += 1
            for k in range(state["hint"]):
                self.write(ui.yellow("💡 %s" % h[k]))

        def sp_verifier(a):
            r = check()
            if r is True:
                state["done"] = True
                return "stop:ok"
            self.write(ui.red("❌ Pas encore : ") + r)
            state["fail"] = True
            self.progress.add_error("étape %d ex.%d" % (e["num"], i), x["consigne"], " ; ".join(ex.cmds[-3:]),
                                    " ; ".join(fmt_solution(x["solution"], sh.m)), x.get("explication", "") + " " + r, e["num"])

        def sp_solution(a):
            self.write(ui.cyan("Solution :"))
            for s in fmt_solution(x["solution"], sh.m):
                self.write("   " + ui.bold(s))
            if not state["fail"]:
                self.progress.add_error("étape %d ex.%d" % (e["num"], i), x["consigne"], "(solution demandée)",
                                        " ; ".join(fmt_solution(x["solution"], sh.m)), x.get("explication", ""), e["num"])
            state["fail"] = True

        def sp_passer(a):
            return "stop:passer"

        specials = {"indice": sp_indice, "verifier": sp_verifier, "solution": sp_solution, "passer": sp_passer,
                    "lecon": lambda a: self.show_lesson(e), "erreurs": lambda a: show_errors(self.progress, self.write),
                    "enonce": lambda a: self.write(ui.bold(x["consigne"])), "quitter": sp_passer, "menu": sp_passer}

        con = Console(sh, specials, inputs=self.inputs)

        def runner():
            sh.listeners.append(lambda line, st: after(line))
            try:
                return _run_until(con, state)
            finally:
                sh.listeners.pop(0) if False else sh.listeners.remove(sh.listeners[-1])
        res = runner()
        sh.write = real_write
        if state["done"]:
            self.write(ui.green("✅ Réussi !") + (" " + ui.dim(x.get("explication", "")) if x.get("explication") else ""))
            return not state["fail"]
        self.write(ui.yellow("⏭  Exercice passé.") + ui.dim(" Solution : " + " ; ".join(fmt_solution(x["solution"], sh.m))))
        if not state["fail"]:
            self.progress.add_error("étape %d ex.%d" % (e["num"], i), x["consigne"], "(passé)",
                                    " ; ".join(fmt_solution(x["solution"], sh.m)), x.get("explication", ""), e["num"])
        run_cmds(sh, x["solution"])
        return False

    # ------------------------------------------------------------ révision espacée
    def spaced_review(self, n):
        done = [k for k in range(n) if self.progress.validated(k) and ETAPES[k]["exercices"]]
        if not done:
            return
        errs = self.progress.data["erreurs_par_etape"]
        done.sort(key=lambda k: (-errs.get(str(k), 0), self.rng.random()))
        picks = []
        for k in done[:2] if len(done) >= 2 else done * 2:
            picks.append((k, self.rng.choice(ETAPES[k]["exercices"])))
        self.write(ui.sous_titre("Révision espacée : 2 mini-exercices des étapes précédentes"))
        sh = self.new_shell()
        for i, (k, x) in enumerate(picks[:2], 1):
            self.write(ui.dim("(rappel de l'étape %d — %s)" % (k, ETAPES[k]["titre"])))
            self.one_exercise(sh, ETAPES[k], x, i, 2)

    # ------------------------------------------------------------ exercice libre
    def free_exercise(self, e):
        lib = e["libre"]
        self.write(ui.sous_titre("Exercice libre — formulé comme à l'examen, sans indice"))
        if "missions" in lib:
            num = self.rng.choice(lib["missions"])
            ses = ExamSession(self.progress, "ALEA", mode="revision", nums=[num], rng=self.rng, inputs=self.inputs, write=self.write)
            ses.sh.assist = False
            note, lignes = self._run_session(ses)
            if lignes is None:
                return False, ["exercice libre abandonné (mission %d)" % num]
            l = lignes[0]
            ok = l["status"] == "ok"
            return ok, ([] if ok else ["exercice libre (mission %d) : %s" % (num, "; ".join(l["result"].manquants()))])
        if "custom" in lib:
            c = CUSTOM[lib["custom"]]
            p = c["gen"](self.rng)
            sh = self.new_shell(assist=False)
            if c["setup"]:
                saved = sh.write
                sh.write = lambda s: None
                c["setup"](sh, p)
                sh.write = saved
            self.write(ui.bold(ui.cyan("Consigne : ")) + c["consigne"](p))
            self.write(ui.dim("   Tape « corriger » quand tu as fini (ou « enonce », « passer »)."))
            specials = {"corriger": lambda a: "stop:corriger", "passer": lambda a: "stop:passer",
                        "quitter": lambda a: "stop:passer", "enonce": lambda a: self.write(c["consigne"](p))}
            res = Console(sh, specials, inputs=self.inputs).run()
            r = c["check"](sh.m, p, sh)
            self.show_result(r, c["solution"](sh.m, p))
            ok = r.status == "ok" and res == "corriger"
            if not ok:
                self.progress.add_error("étape %d libre" % e["num"], c["consigne"](p), "; ".join(r.manquants()),
                                        " ; ".join(x[0] for x in c["solution"](sh.m, p)), "", e["num"])
            return ok, ([] if ok else ["exercice libre : " + "; ".join(r.manquants() or ["abandonné"])])
        return True, []

    def _run_session(self, ses):
        ses.write(ses.enonce_text())
        self.write(ui.dim("   Tape « corriger » quand tu as fini, « enonce » pour relire, « quitter » pour abandonner."))
        con = Console(ses.sh, ses.specials(), inputs=self.inputs, title=ses.title)
        reason = con.run()
        if reason == "quitter":
            return None, None
        from .grader import grade, report
        note, lignes = grade(ses.m, ses.p, ses.nums, ses.sh)
        report(ses.m, ses.p, lignes, note, write=self.write)
        for l in lignes:
            if l["status"] != "ok":
                self.progress.add_error("roadmap libre M%d" % l["num"], MISSIONS[l["num"]].enonce(ses.p), "; ".join(l["result"].manquants()),
                                        " ; ".join(c for c, i, x in MISSIONS[l["num"]].solution(ses.m, ses.p)), "", l["etape"])
        return note, lignes

    def show_result(self, r, solution):
        icon = {"ok": ui.OK, "partiel": ui.PARTIEL, "ko": ui.KO}[r.status]
        self.write("%s Résultat : %d %%" % (icon, round(r.score * 100)))
        for msg in r.reussis():
            self.write(ui.green("   ✓ " + msg))
        for msg in r.manquants():
            self.write(ui.red("   ✗ " + msg))
        if r.status != "ok":
            self.write(ui.cyan("   Solution :"))
            for cmd, inputs, comment in solution:
                self.write("     " + ui.bold(cmd) + (ui.dim("  ⟶ " + " | ".join(inputs)) if inputs else "") + (ui.dim("   # " + comment) if comment else ""))

    # ------------------------------------------------------------ quiz
    def quiz(self, e):
        qs = list(e["quiz"])
        self.rng.shuffle(qs)
        self.write(ui.sous_titre("Quiz (%d questions, comme à l'oral)" % len(qs)))
        good = 0
        missing = []
        for i, q in enumerate(qs, 1):
            self.write(ui.magenta("❓ %d/%d " % (i, len(qs))) + ui.bold(q["q"]))
            rep = self.ask(ui.green("   réponse> "))
            if rep.strip() and match_groups(rep, q["ok"]):
                good += 1
                self.write(ui.green("   ✅ Correct.") + ui.dim(" (" + q["reponse"] + ")"))
            else:
                self.write(ui.red("   ❌ Réponse attendue : ") + q["reponse"])
                if q.get("explication"):
                    self.write(ui.dim("      " + q["explication"]))
                missing.append("quiz : " + q["q"] + " → " + q["reponse"])
                self.progress.add_error("quiz étape %d" % e["num"], q["q"], rep, q["reponse"], q.get("explication", ""), e["num"])
        self.write(ui.bold("Quiz : %d / %d" % (good, len(qs))))
        return good, missing

    # ------------------------------------------------------------ étape 13
    def revision(self, count):
        nums = self.rng.sample(range(1, 14), count)
        ses = ExamSession(self.progress, "ALEA", mode="revision", nums=nums, rng=self.rng, inputs=self.inputs, write=self.write)
        ses.sh.assist = False
        note, lignes = self._run_session(ses)
        if lignes is None:
            return False, 0, ["révision abandonnée"]
        score = int(round(note * 5))
        missing = ["mission %d (%s) → étape %d" % (l["num"], l["titre"], l["etape"]) for l in lignes if l["status"] != "ok"]
        return score >= SEUIL, score, missing


class _Done(StopConsole):
    pass


def _run_until(con, state):
    """Lance la console et l'arrête dès que l'exercice est réussi."""
    sh = con.sh

    def stop_listener(line, st):
        if state["done"]:
            raise _Done()
    sh.listeners.append(stop_listener)
    try:
        return con.run()
    except _Done:
        return "ok"
    finally:
        sh.listeners.remove(stop_listener)
