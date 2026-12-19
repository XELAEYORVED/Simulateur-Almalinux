"""Calcul de la note /20 et rapport de correction."""
from . import ui
from .missions import MISSIONS

PENALITE_INDICE = 0.10      # 10 % des points de la question par niveau d'indice
PLAFOND_SOLUTION = 0.50     # solution affichée : au maximum 50 % des points
PERDUES_URGENCE = (6, 9, 10, 11, 13)


def grade(m, p, nums, sh=None, hints=None, solutions=None):
    """Retourne (note, lignes) ; lignes = liste de dict par question."""
    hints = hints or {}
    solutions = solutions or {}
    pts = 20.0 / len(nums) if nums else 0
    total = 0.0
    lignes = []
    urgence = bool(m.boot.get("emergency"))
    for q, n in enumerate(nums, 1):
        mission = MISSIONS[n]
        r = mission.check(m, p, sh)
        score = r.score
        remarque = []
        if urgence and n in PERDUES_URGENCE:
            score = 0.0
            remarque.append("machine en mode urgence (fstab cassé) : question perdue")
        h = hints.get(str(n), 0)
        pen = min(score, PENALITE_INDICE * h)
        s = score - pen
        if solutions.get(str(n)):
            s = min(s, PLAFOND_SOLUTION)
            remarque.append("solution affichée : 50 % max")
        if h:
            remarque.append("%d indice(s) utilisé(s) : -%d %%" % (h, int(PENALITE_INDICE * h * 100)))
        gained = s * pts
        total += gained
        lignes.append({"q": q, "num": n, "titre": mission.titre, "score": score, "points": gained, "max": pts,
                       "status": r.status if not (urgence and n in PERDUES_URGENCE) else "ko", "result": r,
                       "remarques": remarque, "etape": mission.etape})
    return round(total + 1e-9, 2), lignes


def icon(status):
    return {"ok": ui.OK, "partiel": ui.PARTIEL, "ko": ui.KO}[status]


def report(m, p, lignes, note, times=None, show_solutions=True, write=print):
    write(ui.titre("CORRECTION — note : %.2f / 20" % note, ui.green if note >= 10 else ui.red))
    times = times or {}
    for l in lignes:
        r = l["result"]
        t = times.get(str(l["num"]))
        tt = (" ⏱ %d min" % round(t / 60.0)) if t else ""
        write("\n%s %s Q%d — %s  [%.2f / %.2f]%s" % (icon(l["status"]), ui.bold(""), l["q"], l["titre"], l["points"], l["max"], ui.dim(tt)))
        for msg in r.reussis():
            write(ui.green("     ✓ " + msg))
        for msg in r.manquants():
            write(ui.red("     ✗ " + msg))
        for msg in r.notes + l["remarques"]:
            write(ui.yellow("     ! " + msg))
        if l["status"] != "ok" and show_solutions:
            mission = MISSIONS[l["num"]]
            write(ui.cyan("     Solution commentée :"))
            for cmd, inputs, comment in mission.solution(m, p):
                extra = ("   ⟶ saisies : %s" % " | ".join(x if x else "(Entrée)" for x in inputs)) if inputs else ""
                write("       %s%s" % (ui.bold(cmd), ui.dim(extra)))
                if comment:
                    write(ui.dim("         # " + comment))
            write(ui.dim("     Pourquoi : " + mission.pourquoi(p)))
            write(ui.magenta("     → À revoir : étape %d de la roadmap" % l["etape"]))
    weak = sorted(set(l["etape"] for l in lignes if l["status"] != "ok"))
    if weak:
        from .contenu import ETAPES
        write("\n" + ui.bold("Notions faibles → étapes conseillées : ") + ", ".join("%d (%s)" % (e, ETAPES[e]["titre"]) for e in weak))
    else:
        write("\n" + ui.green("Aucune notion faible détectée : bravo !"))
    return weak
