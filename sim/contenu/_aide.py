"""Petites fonctions utilisées par les exercices des fichiers de contenu.

Une fonction de vérification d'exercice reçoit (m, ex) :
  m       : la machine simulée
  ex.cmds : liste des commandes tapées pendant l'exercice
  ex.out  : tout ce qui a été affiché pendant l'exercice
  ex.sh   : le shell (ex.sh.session.cwd = dossier courant...)
  ex.p    : paramètres aléatoires (exercice libre)
Elle retourne True si c'est réussi, sinon un texte qui explique ce qui manque.
"""
import re

from .. import checks as C


def tape(ex, *motifs):
    """Vrai si une des commandes tapées correspond à une des expressions régulières."""
    for c in ex.cmds:
        for mo in motifs:
            if re.search(mo, c):
                return True
    return False


def vu(ex, texte):
    return texte in ex.out


def existe(m, path):
    return m.fs.exists(path)


def dossier(m, path):
    return m.fs.isdir(path)


def fichier(m, path):
    return m.fs.isfile(path)


def contenu(m, path):
    return C.read(m, path) or ""


def mode(m, path):
    return C.perm(m, path)


def proprio(m, path):
    n = m.fs.get(path)
    return (m.uname(n["u"]), m.gname(n["g"])) if n else (None, None)


def user(m, name):
    return m.user(name)


def membres(m, group):
    return C.effective_members(m, group)


def ok_si(cond, msg):
    return True if cond else msg
