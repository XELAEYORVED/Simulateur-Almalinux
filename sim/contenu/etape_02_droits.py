from ._aide import tape, dossier, mode, proprio, membres, ok_si

SETUP_USERS = ["useradd alice", "useradd bob", "useradd chloe"]


def _ex_groupe(m, ex):
    g = m.group("compta")
    if not g:
        return "le groupe compta n'existe pas (groupadd compta)"
    return ok_si(membres(m, "compta") == {"alice", "bob"},
                 "compta doit contenir exactement alice et bob (actuellement : %s)" % (", ".join(sorted(membres(m, "compta"))) or "personne"))


def _ex_dossier(m, ex):
    if not dossier(m, "/compta"):
        return "/compta n'existe pas"
    o, g = proprio(m, "/compta")
    if g != "compta":
        return "le groupe propriétaire de /compta est %s, pas compta (chgrp compta /compta)" % g
    md = mode(m, "/compta") & 0o777
    return ok_si(md == 0o770, "les droits de /compta sont %o au lieu de 770" % md)


def _ex_750(m, ex):
    md = mode(m, "/rapports")
    if md is None:
        return "/rapports n'existe pas"
    return ok_si(md & 0o777 == 0o750, "droits %o au lieu de 750 (rwx pour le propriétaire, r-x pour le groupe, rien pour les autres)" % (md & 0o777))


def _ex_sym(m, ex):
    md = mode(m, "/rapports/script.sh")
    if md is None:
        return "le fichier n'existe pas"
    if not tape(ex, r"chmod\s+[ugoa]*[+-=]"):
        return "utilise la notation SYMBOLIQUE (ex. u+x, o-r)"
    return ok_si(md & 0o100 and not md & 0o007, "il faut x pour le propriétaire et AUCUN droit pour les autres (droits actuels %o)" % (md & 0o777))


ETAPE = {
    "num": 2,
    "titre": "Groupes et droits",
    "missions": [2],
    "lecon": [
        """LIRE LES DROITS :  ls -ld /users

  d rwx r-x ---.  2  root  equipe  4096 Dec 19 10:00 /users
  │ └┬┘ └┬┘ └┬┘      └┬─┘  └─┬──┘
  │  │   │   │        │      └── groupe propriétaire
  │  │   │   │        └── utilisateur propriétaire
  │  │   │   └── droits des AUTRES (tout le monde sauf propriétaire et groupe)
  │  │   └── droits du GROUPE
  │  └── droits du PROPRIÉTAIRE
  └── type : d = dossier, - = fichier, l = lien      (le « . » final = contexte SELinux, à ignorer)

  r = lire (lister le dossier)   w = écrire (créer/supprimer dedans)   x = exécuter (ENTRER dans le dossier)""",
        """CALCULER UN OCTAL :  r = 4   w = 2   x = 1   on additionne

   rwx = 4+2+1 = 7      r-x = 4+0+1 = 5      rw- = 6      r-- = 4      --- = 0

   chmod 750 /users   →  7 = propriétaire rwx │ 5 = groupe r-x │ 0 = autres rien
   chmod 770 /users   →  propriétaire rwx, groupe rwx, autres rien

  Consigne en français → octal :
   « user1 et user2 peuvent lire et entrer mais pas écrire, les autres rien »
      → on met user1 et user2 dans un GROUPE → groupe = r-x = 5, autres = 0 → 750

NOTATION SYMBOLIQUE :  qui (u g o a) + ou - ou = droits (r w x)
   chmod u+x f      ajoute x au propriétaire      chmod o-rwx d    enlève tout aux autres
   chmod g=rx d     groupe exactement r-x          chmod a+r f      lecture pour tous""",
        """GROUPES ET PROPRIÉTAIRES

  groupadd equipe                 crée le groupe
  gpasswd -M user1,user2 equipe   fixe la liste EXACTE des membres (remplace l'ancienne)
  gpasswd -a user3 equipe         ajoute UN membre
  usermod -aG equipe user1        ajoute user1 au groupe (⚠️ sans -a, ses autres groupes sont supprimés !)
  chgrp equipe /users             change le groupe propriétaire du dossier
  chown user1:equipe /users       change propriétaire ET groupe
  getent group equipe             affiche le groupe et ses membres → equipe:x:1005:user1,user2

  MÉTHODE MISSION 2 : mkdir → groupadd → gpasswd -M → chgrp → chmod → ls -ld (vérifier)""",
    ],
    "demo": [
        {"cmd": "ls -ld /tmp /root", "avant": "Comparons deux dossiers.",
         "apres": "/root : dr-xr-x--- (les autres n'ont rien). /tmp : drwxrwxrwt (tout le monde écrit ; le t est vu à l'étape 3)."},
        {"cmd": "mkdir /demo", "avant": "On crée un dossier.", "apres": "Par défaut : drwxr-xr-x (755)."},
        {"cmd": "chmod 750 /demo", "avant": "750 : 7=rwx propriétaire, 5=r-x groupe, 0=rien pour les autres.", "apres": ""},
        {"cmd": "ls -ld /demo", "avant": "Vérifions.", "apres": "drwxr-x--- : regarde les 3 blocs rwx | r-x | ---."},
    ],
    "exercices": [
        {"consigne": "Crée le groupe compta qui contient exactement alice et bob (ils existent déjà).",
         "indices": ["groupadd crée un groupe.", "groupadd compta ; gpasswd -M alice,bob compta"],
         "setup": SETUP_USERS, "solution": ["groupadd compta", "gpasswd -M alice,bob compta"],
         "check": _ex_groupe, "explication": "gpasswd -M fixe la liste exacte ; usermod -aG ajoute un par un."},
        {"consigne": "Crée le dossier /compta appartenant au groupe compta, avec tous les droits pour le propriétaire et le groupe, rien pour les autres.",
         "indices": ["mkdir, chgrp, chmod.", "rwx rwx --- = 770"],
         "setup": SETUP_USERS + ["groupadd compta", "gpasswd -M alice,bob compta"],
         "solution": ["mkdir /compta", "chgrp compta /compta", "chmod 770 /compta"],
         "check": _ex_dossier, "explication": "7 = rwx, 0 = rien."},
        {"consigne": "Crée /rapports : le propriétaire fait tout, le groupe peut lire et entrer mais pas écrire, les autres rien.",
         "indices": ["Calcule : rwx / r-x / ---", "chmod 750 /rapports"], "solution": ["mkdir /rapports", "chmod 750 /rapports"],
         "check": _ex_750, "explication": "r-x = 4+1 = 5."},
        {"consigne": "Le fichier /rapports/script.sh existe. Avec la notation SYMBOLIQUE, rends-le exécutable par son propriétaire et retire tous les droits aux autres.",
         "indices": ["u = propriétaire, o = autres.", "chmod u+x,o-rwx /rapports/script.sh"],
         "setup": ["mkdir -p /rapports", "touch /rapports/script.sh", "chmod 644 /rapports/script.sh"],
         "solution": ["chmod u+x,o-rwx /rapports/script.sh"], "check": _ex_sym,
         "explication": "On peut enchaîner plusieurs changements avec une virgule."},
    ],
    "libre": {"missions": [2]},
    "quiz": [
        {"q": "Quel octal correspond à rwxr-x--- ?", "ok": [[r"\b750\b"]], "reponse": "750", "explication": "rwx=7, r-x=5, ---=0"},
        {"q": "Quel octal pour : propriétaire et groupe rwx, autres rien ?", "ok": [[r"\b770\b"]], "reponse": "770", "explication": "7, 7, 0"},
        {"q": "Que signifie le droit x sur un DOSSIER ?", "ok": [[r"entr", r"travers", r"acc[eé]d", r"cd"]],
         "reponse": "pouvoir entrer dedans (cd)", "explication": "Sans x, on ne peut pas entrer même avec r."},
        {"q": "Quelle commande change le groupe propriétaire d'un dossier ?", "ok": [[r"chgrp", r"chown\s+:"]],
         "reponse": "chgrp groupe dossier (ou chown :groupe dossier)", "explication": ""},
        {"q": "Pourquoi faut-il -a avec usermod -G ?", "ok": [[r"ajout", r"suppr", r"remplac", r"perd", r"enl[eè]v", r"[ée]cras"]],
         "reponse": "sans -a, la liste des groupes secondaires est REMPLACÉE ; -a AJOUTE", "explication": "Erreur classique qui retire un utilisateur de ses autres groupes."},
    ],
    "revoir": "le calcul octal (r=4 w=2 x=1), la lecture de drwxr-x---, et la méthode groupadd → gpasswd -M → chgrp → chmod.",
}
