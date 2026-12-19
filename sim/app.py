"""Menu principal du simulateur."""
import random
import sys

from . import ui, progress as P
from .contenu import ETAPES
from .exam import ExamSession, show_errors, show_progress
from .missions import MISSIONS
from .oral import run_oral
from .roadmap import Roadmap
from .terminal import ask, pause

LOGO = r"""
     _    _                 _     _                   ____  _                 _       _
    / \  | |_ __ ___   __ _| |   (_)_ __  _   ___  __/ ___|(_)_ __ ___  _   _| | __ _| |_ ___ _   _ _ __
   / _ \ | | '_ ` _ \ / _` | |   | | '_ \| | | \ \/ /\___ \| | '_ ` _ \| | | | |/ _` | __/ _ \ | | | '__|
  / ___ \| | | | | | | (_| | |___| | | | | |_| |>  <  ___) | | | | | | | |_| | | (_| | ||  __/ |_| | |
 /_/   \_\_|_| |_| |_|\__,_|_____|_|_| |_|\__,_/_/\_\|____/|_|_| |_| |_|\__,_|_|\__,_|\__\___|\__,_|_|
"""


class App(object):
    def __init__(self, inputs=None, write=print, persist=True):
        self.inputs = inputs
        self.write = write
        self.progress = P.Progress(persist=persist)

    def ask(self, prompt):
        return ask(prompt, self.inputs)

    def header(self):
        self.write(ui.cyan(LOGO))
        d = self.progress.data
        nval = sum(1 for e in ETAPES if self.progress.validated(e["num"]))
        last = d["examens"][-1]["note"] if d["examens"] else None
        self.write(ui.dim("   Simulateur d'examen de labo Linux — AlmaLinux 10 — rien n'est modifié sur ta vraie machine"))
        self.write("   Roadmap : %s %d/14 étapes   │   Dernière note : %s   │   Erreurs notées : %d" % (
            ui.green("█" * nval) + ui.dim("░" * (14 - nval)), nval, ("%.2f/20" % last) if last is not None else "—",
            len(d["erreurs"])))
        if self.progress.persist:
            self.write(ui.dim("   💾 Sauvegarde automatique : %s" % P.BASE) + "\n")

    def choose_variant(self):
        self.write("   1) GR1     2) GR2     3) Aléatoire (valeurs et variantes mélangées)")
        c = self.ask(ui.green("   Variante > ")).strip()
        return {"1": "GR1", "2": "GR2", "3": "ALEA"}.get(c)

    def run(self):
        sess = P.load_session() if self.progress.persist else None
        while True:
            self.header()
            items = [("1", "Roadmap d'apprentissage", "les notions une par une, de zéro"),
                     ("2", "Examen AVEC assistance", "indices, vérification, chrono non bloquant"),
                     ("3", "Examen SANS assistance", "conditions réelles : 2 h strict, oral, note /20"),
                     ("4", "Entraînement libre par mission", "une mission précise, valeurs aléatoires"),
                     ("5", "Mode oral", "les questions du prof"),
                     ("6", "Progression", "tableau de bord, notes, notions faibles"),
                     ("7", "Reprendre la session sauvegardée" if sess else "Reprendre (aucune session)", ""),
                     ("8", "Carnet d'erreurs", ""),
                     ("9", "Réinitialiser", "effacer la progression"),
                     ("0", "Quitter", "")]
            box = []
            for k, a, b in items:
                box.append("  %s  %-36s %s" % (ui.bold(ui.yellow(k)), a, ui.dim(b)))
            self.write(ui.cyan("┌─ MENU PRINCIPAL " + "─" * 62))
            self.write("\n".join(box))
            self.write(ui.cyan("└" + "─" * 79))
            c = self.ask(ui.green("menu> ")).strip()
            try:
                if c == "1":
                    Roadmap(self.progress, self.inputs, self.write).menu()
                elif c in ("2", "3"):
                    if c == "3" and not self.progress.data["roadmap_ok"] and not self.progress.data["debloque"]:
                        self.write(ui.yellow("🔒 L'examen sans assistance se débloque en validant l'étape 13 de la roadmap.\n"
                                             "   (tape « debloquer » pour forcer l'accès, sinon Entrée)"))
                        if self.ask("   > ").strip() != "debloquer":
                            continue
                    v = self.choose_variant()
                    if not v:
                        continue
                    ses = ExamSession(self.progress, v, mode="assist" if c == "2" else "sans", inputs=self.inputs, write=self.write)
                    ses.run()
                    sess = P.load_session() if self.progress.persist else None
                    pause(None, inputs=self.inputs)
                elif c == "4":
                    self.training()
                    sess = P.load_session() if self.progress.persist else None
                elif c == "5":
                    run_oral(self.progress, inputs=self.inputs, write=self.write)
                    pause(None, inputs=self.inputs)
                elif c == "6":
                    show_progress(self.progress, self.write)
                    pause(None, inputs=self.inputs)
                elif c == "7":
                    if not sess:
                        self.write(ui.yellow("Aucune session sauvegardée."))
                        continue
                    ses = ExamSession(self.progress, state=sess, mode=sess["mode"], inputs=self.inputs, write=self.write)
                    ses.run(resumed=True)
                    sess = P.load_session() if self.progress.persist else None
                    pause(None, inputs=self.inputs)
                elif c == "8":
                    show_errors(self.progress, self.write, limit=30)
                    pause(None, inputs=self.inputs)
                elif c == "9":
                    if self.ask(ui.red("Effacer TOUTE la progression et la session ? (oui/non) ")).strip() == "oui":
                        self.progress.data = {}
                        self.progress.__init__(data={}, persist=self.progress.persist)
                        self.progress.save()
                        P.clear_session() if self.progress.persist else None
                        sess = None
                        self.write(ui.green("Progression réinitialisée."))
                elif c in ("0", "q", "quitter", "exit"):
                    self.write(ui.dim("À bientôt ! Ta progression est sauvegardée."))
                    return
            except KeyboardInterrupt:
                self.write("\n" + ui.yellow("(interrompu — retour au menu)"))
            except EOFError:
                return

    def training(self):
        self.write(ui.titre("ENTRAÎNEMENT LIBRE PAR MISSION"))
        for n, mi in sorted(MISSIONS.items()):
            hist = self.progress.data["missions"].get(str(n), [])
            best = ("  meilleur : %d %%" % (max(hist) * 100)) if hist else ""
            self.write("  %2d. %-46s %s" % (n, mi.titre, ui.dim("(étape %d)%s" % (mi.etape, best))))
        c = self.ask(ui.green("Mission > ")).strip()
        if not c.isdigit() or int(c) not in MISSIONS:
            return
        ses = ExamSession(self.progress, "ALEA", mode="mission", nums=[int(c)], inputs=self.inputs, write=self.write)
        self.write(ui.dim("Indices : « indice 1 » ; vérifier : « verifier 1 » ; solution : « solution » ; « corriger » pour finir."))
        ses.run()
        pause(None, inputs=self.inputs)


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if "--no-color" in argv:
        ui.set_color(False)
    try:
        App().run()
    except KeyboardInterrupt:
        print("\nAu revoir.")
