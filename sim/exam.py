"""Sessions d'examen (avec / sans assistance), entraînement par mission, oral simulé."""
import datetime
import random
import re
import time

from . import ui, progress as P
from .grader import grade, report
from .machine import Machine
from .missions import MISSIONS, generate_params, classify, ensure_users
from .oral import match_groups
from .shell import Shell
from .terminal import Console, login_banner, fmt_duration, ask, pause

DUREE = 2 * 3600

AIDE_ASSIST = """Commandes spéciales du simulateur :
  enonce            réaffiche l'énoncé            temps         temps écoulé / restant
  indice <n>        indice progressif (3 niveaux, pénalité légère)
  verifier <n>      corrige la question n et dit ce qui manque
  pourquoi <n>      à quoi sert la question dans la vraie vie
  erreurs           ton carnet d'erreurs          progression   tableau de bord
  corriger          rendre la copie (note /20)    quitter       sauvegarder et revenir au menu
Toutes les autres commandes sont envoyées au faux Linux (Tab = complétion, flèches = historique)."""

AIDE_SANS = """Examen SANS assistance : seules restent  enonce, temps, corriger, quitter."""


class ExamSession(object):
    """mode : 'assist', 'sans', 'mission' (entraînement libre), 'revision' (étape 13)."""

    def __init__(self, progress, variant="GR1", mode="assist", nums=None, rng=None, inputs=None, write=print,
                 state=None, today=None):
        self.progress = progress
        self.mode = mode
        self.assist = mode in ("assist", "mission")
        self.inputs = inputs
        self.write = write
        self.rng = rng or random.Random()
        if state:
            self._restore(state)
        else:
            self.m = Machine()
            if today:
                self.m.fixed_today = today
            self.p = generate_params(variant, self.rng, self.m.today())
            self.nums = nums or self.p["missions"]
            self.variant = variant
            self.hints = {}
            self.solutions = {}
            self.fails = {}
            self.times = {}
            self.elapsed_before = 0.0
            self.sh = self._make_shell()
            self.sh.reset_sessions(quiet=True)
            self._prepare()
        self.start = time.time()
        self.last_cmd = time.time()
        self.sh.listeners.append(self._after_cmd)

    # ------------------------------------------------------------ préparation
    def _make_shell(self):
        return make_shell(self.m, self.write, self.inputs, self.assist)

    def _prepare(self):
        """Prérequis (utilisateurs) quand la mission 1 ne fait pas partie de la série."""
        if 1 not in self.nums:
            for n in self.nums:
                MISSIONS[n].setup(self.sh, self.p)
            self.sh.history = []

    def state(self):
        root = self.sh.sessions[0] if self.sh.sessions else None
        return {"kind": "exam", "mode": self.mode, "variant": self.variant, "machine": self.m.to_dict(), "params": self.p,
                "nums": self.nums, "hints": self.hints, "solutions": self.solutions, "fails": self.fails,
                "times": self.times, "elapsed": self.elapsed(), "history": self.sh.history[-300:],
                "aliases": root.aliases if root else {}, "cwd": root.cwd if root else "/root"}

    def _restore(self, st):
        self.m = Machine(st["machine"])
        self.p = st["params"]
        self.nums = st["nums"]
        self.variant = st["variant"]
        self.hints = st["hints"]
        self.solutions = st["solutions"]
        self.fails = st["fails"]
        self.times = st["times"]
        self.elapsed_before = st["elapsed"]
        self.sh = self._make_shell()
        self.sh.reset_sessions(quiet=True)
        self.sh.history = st.get("history", [])
        self.sh.sessions[0].aliases = st.get("aliases", {})
        self.sh.sessions[0].cwd = st.get("cwd", "/root")

    def save(self):
        if self.progress.persist and self.mode != "revision":
            P.save_session(self.state())

    # ------------------------------------------------------------ temps
    def elapsed(self):
        return self.elapsed_before + (time.time() - self.start)

    def remaining(self):
        return DUREE - self.elapsed()

    def title(self):
        label = {"assist": "Examen %s avec assistance" % self.variant, "sans": "Examen %s SANS assistance" % self.variant,
                 "mission": "Entraînement", "revision": "Révision mélangée"}[self.mode]
        if self.mode in ("assist", "sans"):
            return "⏱ %s restant — %s" % (fmt_duration(self.remaining()), label)
        return "⏱ %s — %s" % (fmt_duration(self.elapsed()), label)

    def status(self):
        return "── " + self.title() + " ── (enonce, temps%s)" % (", indice n, verifier n" if self.assist else "")

    def _after_cmd(self, line, status):
        now = time.time()
        n = classify(line, self.p, self.nums)
        if n:
            self.times[str(n)] = self.times.get(str(n), 0) + min(now - self.last_cmd, 900)
        self.last_cmd = now
        if self.assist and self.mode != "revision":
            for k in self.nums:
                for msg in MISSIONS[k].trap(self.sh, self.p, line):
                    self.sh.help_msg(msg)
        self.save()

    # ------------------------------------------------------------ énoncé
    def enonce_text(self):
        head = {"assist": "EXAMEN DE LABORATOIRE LINUX — %s (avec assistance)" % self.variant,
                "sans": "EXAMEN DE LABORATOIRE LINUX — %s (conditions réelles, 2 h)" % self.variant,
                "mission": "ENTRAÎNEMENT", "revision": "RÉVISION MÉLANGÉE (étape 13)"}[self.mode]
        lines = [ui.titre(head)]
        if self.mode in ("assist", "sans"):
            lines.append(ui.dim("Machine : AlmaLinux 10, hôte alma, interface %s. Vous êtes root. Durée : 2 heures.\n"
                                "Ne redémarrez pas la machine sauf nécessité. Correction orale à la fin." % "ens160"))
        for q, n in enumerate(self.nums, 1):
            lines.append("\n" + ui.bold(ui.cyan("Question %d" % q)) + " — " + MISSIONS[n].enonce(self.p))
        return "\n".join(lines)

    # ------------------------------------------------------------ commandes spéciales
    def _q(self, args):
        if not args or not args[0].isdigit() or not 1 <= int(args[0]) <= len(self.nums):
            self.write(ui.yellow("Indique le numéro de la question (1 à %d), ex. : indice 3" % len(self.nums)))
            return None
        return self.nums[int(args[0]) - 1]

    def sp_enonce(self, args):
        self.write(self.enonce_text())

    def sp_temps(self, args):
        if self.mode in ("assist", "sans"):
            self.write("⏱  Temps écoulé : %s   —   temps restant : %s%s" % (
                fmt_duration(self.elapsed()), fmt_duration(self.remaining()),
                "" if self.mode == "sans" or self.remaining() > 0 else "  (dépassé, chrono non bloquant)"))
        else:
            self.write("⏱  Temps écoulé : %s" % fmt_duration(self.elapsed()))

    def _disabled(self, args):
        self.write(ui.red("Commande désactivée en examen sans assistance."))

    def sp_indice(self, args):
        n = self._q(args)
        if n is None:
            return
        lvl = self.hints.get(str(n), 0)
        if lvl >= 3:
            self.write(ui.yellow("Tu as déjà les 3 indices de cette question."))
            lvl = 2
        else:
            self.hints[str(n)] = lvl + 1
        h = MISSIONS[n].hints(self.p)
        for i in range(lvl + 1):
            self.write(ui.yellow("💡 Indice %d/3 : %s" % (i + 1, h[i])))
        self.save()

    def sp_verifier(self, args):
        n = self._q(args)
        if n is None:
            return
        r = MISSIONS[n].check(self.m, self.p, self.sh)
        icon = {"ok": ui.OK, "partiel": ui.PARTIEL, "ko": ui.KO}[r.status]
        self.write("%s Question %s — %s : %d %%" % (icon, args[0], MISSIONS[n].titre, round(r.score * 100)))
        for msg in r.reussis():
            self.write(ui.green("   ✓ " + msg))
        for msg in r.manquants():
            self.write(ui.red("   ✗ " + msg))
        for msg in r.notes:
            self.write(ui.yellow("   ! " + msg))
        if r.status != "ok":
            k = str(n)
            self.fails[k] = self.fails.get(k, 0) + 1
            if self.fails[k] >= 3 and not self.solutions.get(k):
                rep = ask(ui.yellow("3 vérifications ratées. Afficher la solution commentée ? (pénalité : 50 % max) (o/n) "), self.inputs)
                if rep.strip().lower().startswith("o"):
                    self.show_solution(n)
            if self.mode == "mission":
                self.progress.add_error("entraînement M%d" % n, MISSIONS[n].enonce(self.p), "; ".join(r.manquants()),
                                        "; ".join(c for c, i, x in MISSIONS[n].solution(self.m, self.p)), "", MISSIONS[n].etape)
        self.save()

    def show_solution(self, n):
        self.solutions[str(n)] = True
        self.write(ui.cyan("Solution commentée :"))
        for cmd, inputs, comment in MISSIONS[n].solution(self.m, self.p):
            extra = ("   ⟶ saisies : %s" % " | ".join(x if x else "(Entrée)" for x in inputs)) if inputs else ""
            self.write("   " + ui.bold(cmd) + ui.dim(extra))
            if comment:
                self.write(ui.dim("     # " + comment))

    def sp_pourquoi(self, args):
        n = self._q(args)
        if n is not None:
            self.write(ui.cyan("🤔 Pourquoi ? ") + MISSIONS[n].pourquoi(self.p))

    def sp_aide(self, args):
        self.write(AIDE_ASSIST if self.assist else AIDE_SANS)

    def sp_erreurs(self, args):
        show_errors(self.progress, self.write)

    def sp_corriger(self, args):
        rep = ask("Rendre ta copie maintenant ? (o/n) ", self.inputs)
        if rep.strip().lower().startswith(("o", "y")):
            return "stop:corriger"

    def sp_quitter(self, args):
        if self.mode == "revision":
            rep = ask("Abandonner la révision ? (o/n) ", self.inputs)
        else:
            rep = ask("Quitter ? La session est sauvegardée (menu → Reprendre). (o/n) ", self.inputs)
        if rep.strip().lower().startswith(("o", "y")):
            return "stop:quitter"

    def sp_solution(self, args):
        n = self._q(args) if args else (self.nums[0] if len(self.nums) == 1 else self._q(args))
        if n is not None:
            self.show_solution(n)

    def specials(self):
        sp = {"enonce": self.sp_enonce, "temps": self.sp_temps, "corriger": self.sp_corriger, "quitter": self.sp_quitter,
              "menu": self.sp_quitter}
        if self.assist:
            sp.update({"indice": self.sp_indice, "verifier": self.sp_verifier, "pourquoi": self.sp_pourquoi,
                       "aide": self.sp_aide, "erreurs": self.sp_erreurs,
                       "progression": lambda a: show_progress(self.progress, self.write)})
            if self.mode == "mission":
                sp["solution"] = self.sp_solution
        else:
            for k in ("indice", "verifier", "pourquoi", "aide", "erreurs", "progression", "solution", "lecon"):
                sp[k] = self._disabled
        return sp

    # ------------------------------------------------------------ déroulement
    def run(self, resumed=False):
        if not resumed:
            self.write(self.enonce_text())
            if self.mode in ("assist", "sans"):
                self.write(ui.dim("\n" + (AIDE_ASSIST if self.assist else AIDE_SANS)))
                pause(self.sh, inputs=self.inputs)
                login_banner(self.sh)
        else:
            self.write(ui.green("Session reprise. Tape « enonce » pour revoir l'énoncé."))
        deadline = None
        if self.mode == "sans":
            deadline = time.time() + self.remaining()
        con = Console(self.sh, self.specials(), title=self.title, deadline=deadline, status=self.status,
                      status_every=8 if self.mode in ("assist", "sans") else 0, inputs=self.inputs)
        reason = con.run()
        if reason == "quitter":
            self.save()
            return None
        if reason == "timeout":
            self.write(ui.red("\n⏰ TEMPS ÉCOULÉ ! La session est fermée, passage à la correction."))
        return self.finish()

    def finish(self):
        P.clear_session() if self.progress.persist and self.mode != "revision" else None
        oral = None
        if self.mode == "sans":
            oral = self.oral_simulation()
        note, lignes = grade(self.m, self.p, self.nums, self.sh, self.hints, self.solutions)
        report(self.m, self.p, lignes, note, self.times, write=self.write)
        if oral:
            self.write(ui.bold("\nOral : %d / %d preuves correctes." % oral))
        self.write(ui.dim("Temps total : %s" % fmt_duration(self.elapsed())))
        if self.progress.persist and self.mode in ("assist", "sans", "mission"):
            self.write(ui.dim("💾 Note enregistrée dans ta progression (menu 6)."))
        for l in lignes:
            self.progress.record_mission(l["num"], l["score"])
            if l["status"] != "ok":
                self.progress.add_error("%s Q%d" % (self.mode, l["q"]), MISSIONS[l["num"]].enonce(self.p),
                                        "; ".join(l["result"].manquants()),
                                        " ; ".join(c for c, i, x in MISSIONS[l["num"]].solution(self.m, self.p)),
                                        MISSIONS[l["num"]].pourquoi(self.p), l["etape"])
        if self.mode in ("assist", "sans"):
            self.progress.record_exam({"date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "mode": self.mode,
                                       "variant": self.variant, "note": note, "duree": int(self.elapsed()),
                                       "oral": list(oral) if oral else None,
                                       "questions": {str(l["num"]): round(l["score"], 2) for l in lignes}})
        return note, lignes

    def oral_simulation(self):
        """Le prof demande de prouver 4-5 réponses : on exécute la commande tapée et on la juge."""
        self.write(ui.titre("ORAL — le professeur vérifie tes réponses", ui.magenta))
        pool = []
        for q, n in enumerate(self.nums, 1):
            r = MISSIONS[n].check(self.m, self.p, self.sh)
            if r.score > 0:
                for pr in MISSIONS[n].preuves(self.p):
                    pool.append((q, n, pr))
        if not pool:
            self.write(ui.dim("Rien à prouver : aucune question n'a été traitée."))
            return (0, 0)
        picks = self.rng.sample(pool, min(5, len(pool)))
        good = 0
        for q, n, (question, accepted, example) in picks:
            self.write(ui.magenta("\n🎓 Prof (question %d) : " % q) + ui.bold(question))
            cmd = ask(self.sh.prompt(), self.inputs)
            ok = any(re.search(a, cmd) for a in accepted)
            if cmd.strip():
                saved = self.sh.assist
                self.sh.assist = False
                try:
                    self.sh.run_line(cmd, record=False)
                except Exception:
                    pass
                self.sh.assist = saved
            if ok:
                good += 1
                self.write(ui.green("   ✅ Le prof hoche la tête : c'est la bonne preuve."))
            else:
                self.write(ui.red("   ❌ Ce n'est pas ce que le prof attendait. Preuve attendue : ") + ui.bold(example))
        return (good, len(picks))


def make_shell(m, write=print, inputs=None, assist=True):
    """Shell relié à l'affichage (write accepte end=) et, en test, à une liste de saisies."""
    import sys

    def w(s):
        write(s, end="")
        if write is print:
            sys.stdout.flush()
    ask_fn = (lambda pr="": ask(pr, inputs)) if inputs is not None else None
    return Shell(m, write=w, ask=ask_fn, ask_secret=ask_fn, assist=assist)


# ====================================================================== affichages
def show_errors(progress, write=print, limit=15):
    errs = progress.data["erreurs"][-limit:]
    write(ui.titre("CARNET D'ERREURS (%d au total, les %d dernières)" % (len(progress.data["erreurs"]), len(errs)), ui.yellow))
    if not errs:
        write(ui.green("Aucune erreur enregistrée pour l'instant."))
        return
    for e in reversed(errs):
        write(ui.dim("[%s] %s%s" % (e["date"], e["contexte"], (" — étape %s" % e["etape"]) if e.get("etape") is not None else "")))
        write("  " + ui.bold(e["question"][:200]))
        if e.get("ta_reponse"):
            write(ui.red("  ✗ toi : " + str(e["ta_reponse"])[:200]))
        write(ui.green("  ✓ attendu : " + str(e["bonne_reponse"])[:300]))
        if e.get("explication"):
            write(ui.dim("    " + e["explication"][:300]))


def show_progress(progress, write=print):
    from .contenu import ETAPES
    d = progress.data
    write(ui.titre("PROGRESSION", ui.green))
    write(ui.bold("Roadmap :"))
    for e in ETAPES:
        n = e["num"]
        st = progress.step(n)
        if st.get("valide"):
            mark = ui.green("✅ validée ")
        elif progress.unlocked(n):
            mark = ui.yellow("▶ ouverte  ")
        else:
            mark = ui.dim("🔒 verrouillée")
        bar = "█" * int(st.get("score", 0) / 10) + "·" * (10 - int(st.get("score", 0) / 10))
        write("  %2d. %-32s %s %s %3d %%  (%d essai(s))" % (n, e["titre"], mark, bar, st.get("score", 0), st.get("tentatives", 0)))
    ex = d["examens"]
    write(ui.bold("\nExamens (%d) :" % len(ex)))
    if not ex:
        write(ui.dim("  aucun examen passé"))
    for e in ex[-10:]:
        bar = "▇" * int(round(e["note"]))
        col = ui.green if e["note"] >= 10 else ui.red
        write("  %s  %-6s %-4s %s %s" % (e["date"], e["mode"], e["variant"], col("%5.2f/20" % e["note"]), col(bar)))
    if len(ex) >= 2:
        diff = ex[-1]["note"] - ex[-2]["note"]
        write(("  Tendance : " + (ui.green("+%.2f ↑" % diff) if diff >= 0 else ui.red("%.2f ↓" % diff))))
    pe = d["erreurs_par_etape"]
    if pe:
        write(ui.bold("\nNotions faibles (erreurs par étape) :"))
        for k, v in sorted(pe.items(), key=lambda x: -x[1])[:6]:
            write("  étape %2s %-32s %s %d" % (k, ETAPES[int(k)]["titre"], ui.red("■" * min(v, 20)), v))
    if d["oral"]:
        tot = sum(o["score"] for o in d["oral"])
        n = sum(o["total"] for o in d["oral"])
        write(ui.bold("\nOral : ") + "%d / %d bonnes réponses au total" % (tot, n))
