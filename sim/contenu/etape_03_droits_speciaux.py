from ._aide import tape, vu, dossier, fichier, mode, contenu, ok_si


def _ex_sticky(m, ex):
    md = mode(m, "/depot")
    if md is None:
        return "/depot n'existe pas"
    if md & 0o777 != 0o777:
        return "tout le monde doit pouvoir écrire (777) : droits actuels %o" % (md & 0o777)
    return ok_si(md & 0o1000, "il manque le sticky bit (chmod +t /depot ou chmod 1777 /depot)")


ETAPE = {
    "num": 3,
    "titre": "Droits spéciaux et /etc/skel",
    "missions": [3, 4, 12],
    "lecon": [
        """LES 3 DROITS SPÉCIAUX : un 4e chiffre DEVANT l'octal

   chmod 1777 /exam        1 = sticky bit   2 = SGID   4 = SUID
         │└┬┘
         │ └── droits normaux (rwx rwx rwx)
         └── droit spécial

STICKY BIT (1)  → sur un DOSSIER : chacun ne peut supprimer QUE ses propres fichiers.
   ls -ld /tmp   →   drwxrwxrwt      le « t » à la place du dernier x = sticky bit
   chmod 1777 /exam   ou   chmod +t /exam   (+ chmod 777 pour que tout le monde écrive)
   Sans sticky bit, le droit w sur un dossier permet d'effacer les fichiers DES AUTRES.""",
        """SUID (4) → sur un PROGRAMME : il s'exécute avec les droits de son PROPRIÉTAIRE (souvent root).
   ls -l /usr/bin/passwd  →  -rwsr-xr-x  root root   le « s » = SUID
   (passwd doit écrire dans /etc/shadow, réservé à root : d'où le SUID)

TROUVER TOUS LES FICHIERS SUID :
   find / -perm -4000 2>/dev/null
   │    │ │     │     └── cache les erreurs « Permission denied »
   │    │ │     └── -4000 = « AU MOINS le bit SUID » (le tiret est indispensable !)
   │    │ └── critère : les droits
   │    └── chercher à partir de / (tout le disque)
   └── find = chercher des fichiers
   Écrire la COMMANDE dans un fichier (mission 12) :  echo 'find / -perm -4000' > /tmp/exam.txt
   (les apostrophes ' ' : le texte est écrit tel quel, sans être exécuté)""",
        """/etc/skel : LE MODÈLE DES NOUVEAUX HOMES
   Quand useradd crée /home/user1, il y COPIE le contenu de /etc/skel.

   /etc/skel/                       /home/nouveau/
   ├── .bashrc        useradd →     ├── .bashrc
   ├── .bash_profile                ├── .bash_profile
   └── roi.txt                      └── roi.txt     ✅

   touch /etc/skel/roi.txt   → tous les FUTURS utilisateurs l'auront.
   ⚠️  Les utilisateurs déjà créés ne sont pas modifiés.""",
    ],
    "demo": [
        {"cmd": "ls -ld /tmp", "avant": "Le dossier /tmp est l'exemple type du sticky bit.",
         "apres": "Regarde le t à la fin de drwxrwxrwt : c'est le sticky bit."},
        {"cmd": "ls -l /usr/bin/passwd", "avant": "Un programme SUID.", "apres": "Le s à la place du x du propriétaire = SUID."},
        {"cmd": "find / -perm -4000 2>/dev/null", "avant": "On cherche tous les SUID du système.", "apres": "Voici la liste ; 2>/dev/null a caché les erreurs."},
        {"cmd": "ls -a /etc/skel", "avant": "Le contenu du modèle des homes.", "apres": "Ces fichiers seront copiés chez chaque nouvel utilisateur."},
    ],
    "exercices": [
        {"consigne": "Crée le dossier /depot où tout le monde peut écrire mais où personne ne peut effacer les fichiers des autres.",
         "indices": ["C'est le sticky bit, comme /tmp.", "mkdir /depot ; chmod 1777 /depot"],
         "solution": ["mkdir /depot", "chmod 1777 /depot"], "check": _ex_sticky,
         "explication": "1777 = sticky bit + rwx pour tous. ls -ld affiche drwxrwxrwt."},
        {"consigne": "Fais en sorte que le fichier charte.txt soit présent dans le home de tous les NOUVEAUX utilisateurs, puis crée l'utilisateur test1 pour vérifier.",
         "indices": ["Le dossier modèle est /etc/skel.", "touch /etc/skel/charte.txt ; useradd test1 ; ls /home/test1"],
         "solution": ["touch /etc/skel/charte.txt", "useradd test1"],
         "check": lambda m, ex: ok_si(fichier(m, "/etc/skel/charte.txt") and fichier(m, "/home/test1/charte.txt"),
                                      "il faut /etc/skel/charte.txt PUIS créer test1 (son home doit contenir charte.txt)"),
         "explication": "useradd copie /etc/skel dans le nouveau home."},
        {"consigne": "Affiche la liste des fichiers SUID du système, sans les messages d'erreur.",
         "indices": ["find avec -perm.", "find / -perm -4000 2>/dev/null"], "solution": ["find / -perm -4000 2>/dev/null"],
         "check": lambda m, ex: ok_si(vu(ex, "/usr/bin/passwd"), "la sortie doit contenir /usr/bin/passwd (find / -perm -4000)"),
         "explication": "-perm -4000 = au moins le bit SUID."},
        {"consigne": "Écris dans /tmp/suid.txt la COMMANDE (pas le résultat) qui trouve les fichiers SUID.",
         "indices": ["echo '...' > fichier", "echo 'find / -perm -4000 2>/dev/null' > /tmp/suid.txt"],
         "solution": ["echo 'find / -perm -4000 2>/dev/null' > /tmp/suid.txt"],
         "check": lambda m, ex: ok_si("find /" in contenu(m, "/tmp/suid.txt") and "-4000" in contenu(m, "/tmp/suid.txt"),
                                      "/tmp/suid.txt doit contenir la commande find / -perm -4000"),
         "explication": "Les apostrophes empêchent le shell d'interpréter 2>/dev/null."},
    ],
    "libre": {"missions": [3, 4, 12]},
    "quiz": [
        {"q": "Quel chiffre devant l'octal ajoute le sticky bit ? (ex. chmod ?777)", "ok": [[r"^1$|\b1777\b|\b1\b"]], "reponse": "1 (chmod 1777)", "explication": "1=sticky, 2=SGID, 4=SUID"},
        {"q": "Que permet le sticky bit sur un dossier ?", "ok": [[r"suppr|effac|propre|autres|sien"]],
         "reponse": "chacun ne peut supprimer que ses propres fichiers", "explication": "Exemple : /tmp"},
        {"q": "Quelle commande trouve les fichiers SUID ?", "ok": [[r"find\s+/.*-perm\s+[-/]4000|find\s+/.*-perm\s+-u=s"]],
         "reponse": "find / -perm -4000 2>/dev/null", "explication": "Le - devant 4000 signifie « au moins ce bit »."},
        {"q": "Quel dossier est copié dans le home de chaque nouvel utilisateur ?", "ok": [[r"/etc/skel|skel"]], "reponse": "/etc/skel", "explication": ""},
        {"q": "Dans ls -l, quelle lettre signale un SUID ?", "ok": [[r"^s$|\bs\b"]], "reponse": "s (ex. -rwsr-xr-x)", "explication": "S majuscule = SUID sans x."},
    ],
    "revoir": "le sticky bit (chmod 1777, le t de drwxrwxrwt), le SUID (find / -perm -4000) et /etc/skel.",
}
