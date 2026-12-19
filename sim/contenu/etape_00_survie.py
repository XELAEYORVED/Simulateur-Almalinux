from ._aide import tape, vu, dossier, fichier, contenu, ok_si

ETAPE = {
    "num": 0,
    "titre": "Survie dans le terminal",
    "missions": [],
    "lecon": [
        """LE TERMINAL : TU TAPES UNE COMMANDE, LINUX RÉPOND

  [root@alma ~]#  ← le « prompt » : utilisateur root, machine alma, dossier ~ (ton home)
                    # = tu es root (administrateur)   $ = utilisateur normal

Une commande = un NOM + des OPTIONS (avec -) + des ARGUMENTS :
      ls      -l       /etc
      │       │        └── sur quoi (argument)
      │       └── comment (option : format long)
      └── quoi (la commande)

L'ARBORESCENCE commence à / (la « racine ») :
      /
      ├── etc/      configuration du système (fstab, passwd...)
      ├── home/     dossiers des utilisateurs (/home/user1)
      ├── root/     dossier personnel de root ( = ~ quand tu es root)
      ├── tmp/      fichiers temporaires
      └── boot/     noyau Linux""",
        """SE DÉPLACER ET REGARDER

  pwd              affiche le dossier où tu es (Print Working Directory)
  ls               liste le contenu ;  ls -l : détails ;  ls -a : fichiers cachés (.bashrc)
  ls -la /etc      les deux, pour le dossier /etc ;  ls -ld /tmp : le dossier LUI-MÊME
  cd /etc          va dans /etc (chemin ABSOLU : commence par /)
  cd tp            va dans le sous-dossier tp du dossier actuel (chemin RELATIF)
  cd ..            remonte d'un niveau ;   cd ~ ou cd : retour au home ;  cd - : dossier précédent
  cat fichier      affiche le contenu d'un fichier

LIRE UNE ERREUR : elle dit QUI parle et POURQUOI
  ls: cannot access '/nope': No such file or directory
  └─ commande   └─ fichier          └─ raison : « n'existe pas »
  Permission denied = pas les droits ;  command not found = commande mal écrite""",
        """CRÉER, ÉCRIRE, SUPPRIMER

  touch f.txt             crée un fichier vide
  mkdir dossier           crée un dossier ;  mkdir -p a/b/c : crée aussi les parents
  echo "texte" > f.txt    ÉCRASE f.txt avec « texte »      ⚠️  > efface tout !
  echo "texte" >> f.txt   AJOUTE « texte » à la fin         ✅ >> est sans danger
  cp source dest          copie ;   mv source dest : déplace / renomme
  rm f.txt                supprime un fichier ;  rm -r dossier : supprime un dossier et son contenu

LE MINI-ÉDITEUR (nano / vi) du simulateur :
  nano fichier  puis :  a texte (ajouter)   r 3 texte (remplacer ligne 3)   d 3 (supprimer)
                        wq (enregistrer et quitter)   q! (quitter sans enregistrer)""",
    ],
    "demo": [
        {"cmd": "pwd", "avant": "Où suis-je ? pwd affiche le dossier courant.",
         "apres": "Tu es dans /root, le dossier personnel de root (on l'écrit aussi ~)."},
        {"cmd": "ls -la", "avant": "On liste le contenu, en détail (-l), y compris les fichiers cachés (-a).",
         "apres": "Les fichiers qui commencent par un point (.bashrc) sont « cachés ». . = ce dossier, .. = le parent."},
        {"cmd": "echo \"bonjour\" > demo.txt", "avant": "> écrit dans un fichier (et l'écrase s'il existe).",
         "apres": "Rien ne s'affiche : la sortie est partie dans demo.txt. Pas de message = pas d'erreur."},
        {"cmd": "echo \"suite\" >> demo.txt", "avant": ">> AJOUTE à la fin du fichier.", "apres": "Le fichier a maintenant 2 lignes."},
        {"cmd": "cat demo.txt", "avant": "cat affiche le contenu.", "apres": "Les deux lignes sont là : >> n'a rien effacé."},
    ],
    "exercices": [
        {"consigne": "Affiche le chemin du dossier dans lequel tu te trouves.",
         "indices": ["C'est une commande de 3 lettres.", "Print Working Directory."],
         "solution": ["pwd"],
         "check": lambda m, ex: ok_si(tape(ex, r"^\s*pwd\b"), "utilise la commande pwd"),
         "explication": "pwd = Print Working Directory."},
        {"consigne": "Va dans le dossier /etc puis affiche son contenu en format long (détaillé).",
         "indices": ["cd pour se déplacer, ls pour lister.", "L'option du format long est -l."],
         "solution": ["cd /etc", "ls -l"],
         "check": lambda m, ex: ok_si(ex.sh.session.cwd == "/etc" and tape(ex, r"\bls\s+(-\w*l|.*-l)"),
                                      "il faut être dans /etc (cd /etc) ET avoir tapé ls -l"),
         "explication": "cd /etc change de dossier ; ls -l liste avec droits, propriétaire, taille, date."},
        {"consigne": "Crée en UNE seule commande les dossiers /root/tp/a/b (tp et a n'existent pas encore).",
         "indices": ["mkdir crée un dossier.", "Une option permet de créer aussi les dossiers parents."],
         "solution": ["mkdir -p /root/tp/a/b"],
         "check": lambda m, ex: ok_si(dossier(m, "/root/tp/a/b"), "/root/tp/a/b n'existe pas (mkdir -p)"),
         "explication": "-p (parents) crée toute la chaîne de dossiers ; sans -p, mkdir échoue si le parent manque."},
        {"consigne": "Écris la ligne « bonjour » dans /root/tp/note.txt, puis AJOUTE la ligne « au revoir » sans effacer la première.",
         "indices": ["echo \"...\" > fichier écrit (écrase).", "Pour ajouter à la fin : >>"],
         "solution": ["echo \"bonjour\" > /root/tp/note.txt", "echo \"au revoir\" >> /root/tp/note.txt"],
         "setup": ["mkdir -p /root/tp"],
         "check": lambda m, ex: ok_si(contenu(m, "/root/tp/note.txt") == "bonjour\nau revoir\n",
                                      "le fichier doit contenir exactement 2 lignes : bonjour puis au revoir (contenu actuel : %r)"
                                      % contenu(m, "/root/tp/note.txt")),
         "explication": "> crée/écrase, >> ajoute. Si tu as utilisé > deux fois, la première ligne a été effacée."},
        {"consigne": "Avec l'éditeur (nano), ajoute la ligne « fin » à la fin de /root/tp/note.txt.",
         "indices": ["nano /root/tp/note.txt ouvre le mini-éditeur.", "Dans l'éditeur : a fin   puis   wq"],
         "solution": [("nano /root/tp/note.txt", ["a fin", "wq"])],
         "setup": ["mkdir -p /root/tp", "echo bonjour > /root/tp/note.txt"],
         "check": lambda m, ex: ok_si(contenu(m, "/root/tp/note.txt").rstrip("\n").split("\n")[-1] == "fin",
                                      "la dernière ligne de note.txt n'est pas « fin » (as-tu enregistré avec wq ?)"),
         "explication": "Dans le mini-éditeur : a = ajouter, wq = enregistrer et quitter."},
    ],
    "libre": {"custom": "survie"},
    "quiz": [
        {"q": "Quelle commande affiche le dossier dans lequel tu te trouves ?", "ok": [[r"\bpwd\b"]],
         "reponse": "pwd", "explication": "Print Working Directory."},
        {"q": "Quelle est la différence entre > et >> ?", "ok": [[r"ecras", r"remplac", r"effac", r"vide"], [r"ajout", r"fin", r"suite", r"append"]],
         "reponse": "> écrase le fichier, >> ajoute à la fin", "explication": "Avec > le contenu précédent est perdu."},
        {"q": "Comment écrit-on le dossier PARENT du dossier courant ?", "ok": [[r"^\.\.$", r"\.\."]],
         "reponse": "..", "explication": "cd .. remonte d'un niveau ; . est le dossier courant."},
        {"q": "Quelle option de mkdir crée aussi les dossiers parents manquants ?", "ok": [[r"-p\b", r"parent"]],
         "reponse": "-p", "explication": "mkdir -p /a/b/c crée a, b et c."},
        {"q": "Quelle commande supprime un DOSSIER et tout son contenu ?", "ok": [[r"rm\s+-\w*r", r"rm -rf", r"rm -r"]],
         "reponse": "rm -r dossier", "explication": "-r = récursif. rmdir ne supprime que les dossiers vides."},
    ],
    "revoir": "les chemins absolus (/...) et relatifs, la différence > / >>, et l'usage du mini-éditeur (a, r, d, wq).",
}
