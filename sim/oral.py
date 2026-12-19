"""Mode oral : questions du prof, correction par mots-clés."""
import random
import re
import unicodedata

from . import ui
from .contenu.oral import QUESTIONS
from .terminal import ask


def normalize(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def strip_accents_rx(rx):
    return normalize(rx).replace("\\b", "\\b")


def match_groups(answer, groups):
    a = normalize(answer)
    for group in groups:
        if not any(re.search(normalize(alt), a) for alt in group):
            return False
    return True


def run_oral(progress, n=8, inputs=None, write=print, rng=None):
    rng = rng or random.Random()
    qs = rng.sample(QUESTIONS, min(n, len(QUESTIONS)))
    write(ui.titre("MODE ORAL — le prof te pose %d questions" % len(qs), ui.magenta))
    write(ui.dim("Réponds par une commande ou quelques mots-clés. « passer » pour passer, « quitter » pour arrêter.\n"))
    good = 0
    done = 0
    for i, q in enumerate(qs, 1):
        write(ui.magenta("🎓 Prof (%d/%d) : " % (i, len(qs))) + ui.bold(q["q"]))
        rep = ask(ui.green("   Toi > "), inputs)
        if rep.strip() == "quitter":
            break
        done += 1
        if rep.strip() and rep.strip() != "passer" and match_groups(rep, q["ok"]):
            good += 1
            write(ui.green("   ✅ Exact.") + ui.dim(" Réponse type : " + q["reponse"]))
        else:
            write(ui.red("   ❌ Attendu : ") + q["reponse"])
            if q.get("explication"):
                write(ui.dim("      " + q["explication"]))
            progress.add_error("oral", q["q"], rep, q["reponse"], q.get("explication", ""), q.get("etape"))
        write("")
    if done:
        write(ui.bold("Résultat de l'oral : %d / %d" % (good, done)))
        progress.data["oral"].append({"score": good, "total": done})
        progress.save()
    return good, done
