"""Contenu pédagogique (leçons, démos, exercices, quiz), séparé du code.

Pour corriger ou ajouter un exercice, modifie le fichier etape_XX_*.py correspondant.
"""
from . import (etape_00_survie, etape_01_utilisateurs, etape_02_droits, etape_03_droits_speciaux, etape_04_alias,
               etape_05_cron, etape_06_fstab, etape_07_quotas, etape_08_lvm, etape_09_reseau, etape_10_systemd,
               etape_11_iptables, etape_12_nfs, etape_13_revision)

_MODULES = [etape_00_survie, etape_01_utilisateurs, etape_02_droits, etape_03_droits_speciaux, etape_04_alias,
            etape_05_cron, etape_06_fstab, etape_07_quotas, etape_08_lvm, etape_09_reseau, etape_10_systemd,
            etape_11_iptables, etape_12_nfs, etape_13_revision]

ETAPES = [m.ETAPE for m in _MODULES]


# ------------------------------------------------------------------ exercices libres « custom »
def _survie_gen(rng):
    d = rng.choice(["projet", "travail", "archives", "notes"])
    f = rng.choice(["liste.txt", "todo.txt", "memo.txt"])
    return {"dir": "/root/" + d, "file": f, "l1": rng.choice(["alpha", "linux", "examen"]), "l2": rng.choice(["beta", "almalinux", "reussite"]),
            "copy": "copie_" + f}


def _survie_consigne(p):
    return ("Crée le dossier %s/sauvegarde (en une commande). Dans %s, crée le fichier %s contenant exactement deux "
            "lignes : « %s » puis « %s ». Copie ce fichier dans %s/sauvegarde sous le nom %s."
            % (p["dir"], p["dir"], p["file"], p["l1"], p["l2"], p["dir"], p["copy"]))


def _survie_check(m, p, sh=None):
    from ..checks import Result, read
    r = Result()
    r.add(0.3, m.fs.isdir(p["dir"] + "/sauvegarde"), "dossier %s/sauvegarde créé" % p["dir"], "le dossier %s/sauvegarde n'existe pas" % p["dir"])
    want = "%s\n%s\n" % (p["l1"], p["l2"])
    got = read(m, "%s/%s" % (p["dir"], p["file"]))
    r.add(0.4, got == want, "contenu de %s correct" % p["file"], "%s/%s doit contenir %r (trouvé %r)" % (p["dir"], p["file"], want, got))
    r.add(0.3, read(m, "%s/sauvegarde/%s" % (p["dir"], p["copy"])) == want, "copie présente", "la copie %s/sauvegarde/%s est absente ou différente" % (p["dir"], p["copy"]))
    return r


def _survie_solution(m, p):
    return [("mkdir -p %s/sauvegarde" % p["dir"], [], "-p crée aussi le parent"),
            ("echo '%s' > %s/%s" % (p["l1"], p["dir"], p["file"]), [], "> crée le fichier"),
            ("echo '%s' >> %s/%s" % (p["l2"], p["dir"], p["file"]), [], ">> ajoute"),
            ("cp %s/%s %s/sauvegarde/%s" % (p["dir"], p["file"], p["dir"], p["copy"]), [], "copie sous un autre nom")]


CUSTOM = {
    "survie": {"gen": _survie_gen, "consigne": _survie_consigne, "check": _survie_check, "solution": _survie_solution, "setup": None},
    "service": {"gen": etape_10_systemd.gen_libre, "consigne": etape_10_systemd.consigne_libre, "check": etape_10_systemd.check_libre,
                "solution": etape_10_systemd.solution_libre, "setup": etape_10_systemd.setup_libre},
}
