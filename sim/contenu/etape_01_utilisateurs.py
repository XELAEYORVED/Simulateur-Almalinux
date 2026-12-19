import datetime

from ._aide import tape, user, ok_si
from .. import checks as C


def _demain(m):
    return (m.today() + datetime.timedelta(days=1)).isoformat()


def _jours(m, iso):
    return (datetime.date.fromisoformat(iso) - datetime.date(1970, 1, 1)).days


def _ex_expire_compte(m, ex):
    r = C.shadow_row(m, "invite")
    if not r:
        return "l'utilisateur invite n'existe pas"
    return ok_si(r[7] not in ("", "-1") and int(r[7]) == _jours(m, _demain(m)),
                 "le COMPTE d'invite n'expire pas demain (%s). Utilise chage -E AAAA-MM-JJ invite" % _demain(m))


def _ex_expire_mdp(m, ex):
    r = C.shadow_row(m, "invite")
    if not r:
        return "l'utilisateur invite n'existe pas"
    if r[4] and r[4] != "99999" and int(r[2]) + int(r[4]) == _jours(m, _demain(m)):
        return True
    return "le MOT DE PASSE d'invite n'expire pas demain : chage -M 1 invite (durée de vie max = 1 jour)"


ETAPE = {
    "num": 1,
    "titre": "Utilisateurs",
    "missions": [1],
    "lecon": [
        """À QUOI ÇA SERT ?  Chaque personne a son compte : ses fichiers, ses droits, sa traçabilité.
L'examen demande TOUJOURS de créer des utilisateurs (mission 1).

LES 3 FICHIERS À CONNAÎTRE (lisibles avec cat) :
  /etc/passwd   la liste des comptes          user1:x:1001:1001::/home/user1:/bin/bash
                                              │     │ │    │      │           └ shell
                                              nom   │ UID  GID    home
                                                    x = mot de passe rangé dans /etc/shadow
  /etc/shadow   mots de passe chiffrés + dates d'expiration (lisible par root seulement)
  /etc/group    les groupes et leurs membres

  useradd user1        crée le compte, son groupe user1, et son home /home/user1
                       (copie de /etc/skel)
  passwd user1         définit son mot de passe (demandé 2 fois, rien ne s'affiche quand tu tapes)
  id user1             affiche UID, GID et groupes → uid=1001(user1) gid=1001(user1) groups=...""",
        """EXPIRATION : LE PIÈGE CLASSIQUE  -E  ≠  -M

  chage -E 2026-12-31 user1   → le COMPTE expire le 31/12 : impossible de se connecter ensuite.
          └── E comme « Expiration du compte » (une DATE)

  chage -M 1 user1            → le MOT DE PASSE est valable au maximum 1 jour : demain il
          └── M comme « Maximum de jours »   faudra le CHANGER (le compte reste valide).
             (un NOMBRE de jours, compté depuis le dernier changement de mot de passe)

  chage -l user1              → affiche tout : c'est LA preuve pour l'oral.
      Last password change         : Dec 19, 2026
      Password expires             : Dec 20, 2026    ← modifié par -M
      Account expires              : never           ← modifié par -E

  su - user1      devient user1 (le « - » charge son environnement) ; exit pour revenir.
  userdel -r user1  supprime l'utilisateur ET son home.""",
    ],
    "demo": [
        {"cmd": "useradd alice", "avant": "On crée l'utilisatrice alice.", "apres": "Pas de message = réussi. Son home /home/alice a été créé."},
        {"cmd": "id alice", "avant": "id montre l'identité d'un utilisateur.", "apres": "UID 1001 : le premier UID libre (1000 est déjà pris par « etudiant »)."},
        {"cmd": "tail -n 2 /etc/passwd", "avant": "La fin de /etc/passwd contient les derniers comptes créés.",
         "apres": "Chaque ligne = un compte, 7 champs séparés par « : »."},
        {"cmd": "chage -l alice", "avant": "On regarde les dates d'expiration.", "apres": "Tout est à « never » : rien n'expire par défaut."},
    ],
    "exercices": [
        {"consigne": "Crée l'utilisateur bob.", "indices": ["La commande commence par user...", "useradd bob"],
         "solution": ["useradd bob"],
         "check": lambda m, ex: ok_si(user(m, "bob"), "bob n'existe pas encore"),
         "explication": "useradd crée le compte, le groupe du même nom et le home."},
        {"consigne": "Donne le mot de passe « Exam2026! » à bob.", "indices": ["passwd suivi du nom.", "passwd bob, puis tape 2 fois le mot de passe"],
         "setup": ["useradd bob"], "solution": [("passwd bob", ["Exam2026!", "Exam2026!"])],
         "check": lambda m, ex: ok_si(C.has_password(m, "bob"), "bob n'a pas de mot de passe (passwd bob)"),
         "explication": "Sans mot de passe, le compte est verrouillé (!! dans /etc/shadow)."},
        {"consigne": "Crée l'utilisateur invite et fais expirer son COMPTE demain.",
         "indices": ["Pour le COMPTE, l'option est -E avec une date AAAA-MM-JJ.", "chage -E <date de demain> invite (tape « date » pour connaître la date du jour)"],
         "solution": ["useradd invite", lambda m: "chage -E %s invite" % _demain(m)],
         "check": _ex_expire_compte, "explication": "-E fixe la date d'expiration du compte (Account expires)."},
        {"consigne": "Annule l'expiration du compte d'invite (chage -E -1 invite), puis fais plutôt expirer son MOT DE PASSE demain.",
         "indices": ["Pour le mot de passe : durée de vie maximale en jours.", "chage -M 1 invite"],
         "setup": ["useradd invite"], "solution": ["chage -E -1 invite", "chage -M 1 invite"],
         "check": _ex_expire_mdp, "explication": "-M 1 : le mot de passe change aujourd'hui + 1 jour max = expire demain."},
        {"consigne": "Affiche les informations d'expiration d'invite (la commande de preuve pour l'oral).",
         "indices": ["chage avec l'option de liste.", "chage -l invite"], "setup": ["useradd invite"],
         "solution": ["chage -l invite"],
         "check": lambda m, ex: ok_si(tape(ex, r"chage\s+-l\s+invite"), "utilise chage -l invite"),
         "explication": "chage -l est la preuve attendue à l'oral."},
    ],
    "libre": {"missions": [1]},
    "quiz": [
        {"q": "Quelle est la différence entre chage -E et chage -M ?", "ok": [[r"compte"], [r"mot de passe|mdp|password"]],
         "reponse": "-E : date d'expiration du COMPTE ; -M : durée max (jours) du MOT DE PASSE",
         "explication": "Après -E, le compte est inutilisable ; après -M, il faut seulement changer le mot de passe."},
        {"q": "Comment prouves-tu à l'oral que le compte de lastuser expire demain ? (commande)", "ok": [[r"chage\s+-l"]],
         "reponse": "chage -l lastuser", "explication": "La ligne « Account expires » affiche la date."},
        {"q": "Dans quel fichier sont stockés les mots de passe chiffrés ?", "ok": [[r"shadow"]],
         "reponse": "/etc/shadow", "explication": "/etc/passwd ne contient qu'un x à la place."},
        {"q": "Quelle commande affiche l'UID, le GID et les groupes de user1 ?", "ok": [[r"^id\b|\bid user1"]],
         "reponse": "id user1", "explication": "Utile aussi pour trouver anonuid/anongid (NFS)."},
        {"q": "Comment devenir user1 avec son environnement complet ?", "ok": [[r"su\s+-\s+user1|su\s+-l\s+user1|su -"]],
         "reponse": "su - user1", "explication": "Le - charge son .bash_profile et va dans son home. exit pour revenir."},
    ],
    "revoir": "la différence chage -E (compte, une date) / chage -M (mot de passe, un nombre de jours) et chage -l pour vérifier.",
}
