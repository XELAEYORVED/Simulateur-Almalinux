from ._aide import tape, vu, contenu, ok_si
from .. import checks as C


def _alias_in(m, name, path="/root/.bashrc"):
    return C.aliases_in_text(contenu(m, path)).get(name)


ETAPE = {
    "num": 4,
    "titre": "Fichiers du shell et alias",
    "missions": [7],
    "lecon": [
        """DEUX FICHIERS LUS PAR BASH (dans ton home)

  ~/.bash_profile   lu UNE FOIS à la CONNEXION (login, su -, ssh)
                    → idéal pour : afficher un message, tail d'un fichier de surveillance
  ~/.bashrc         lu à l'ouverture de chaque SHELL (et .bash_profile le charge)
                    → idéal pour : les alias, les variables

     connexion ──► .bash_profile ──► (charge) .bashrc ──► alias disponibles

  Pour root : /root/.bashrc et /root/.bash_profile   ( ~ = /root quand on est root )""",
        """L'ALIAS : UN RACCOURCI DE COMMANDE

  alias hello='cat /etc/fstab'      →  taper hello exécute cat /etc/fstab
  │     │      └── la commande, entre apostrophes (elle contient un espace)
  │     └── le nouveau nom   (PAS d'espace autour du = !)
  └── mot-clé

  Tapé dans le terminal → disparaît à la déconnexion.
  Pour le garder : l'écrire dans ~/.bashrc
     echo "alias hello='cat /etc/fstab'" >> ~/.bashrc
          └ guillemets " dehors, apostrophes ' dedans      └ >> pour AJOUTER (> effacerait .bashrc !)

  ⚠️ Le fichier n'est relu qu'à la prochaine connexion. Pour l'appliquer TOUT DE SUITE :
     source ~/.bashrc      (ou :  . ~/.bashrc)

  Vérifier :  alias  (liste)   type hello  →  hello is aliased to `cat /etc/fstab'""",
    ],
    "demo": [
        {"cmd": "alias", "avant": "alias sans argument liste les alias actifs.", "apres": "root a déjà rm='rm -i' etc. (demande confirmation)."},
        {"cmd": "echo \"alias ll2='ls -la'\" >> ~/.bashrc", "avant": "On ajoute un alias dans .bashrc.", "apres": "Il est écrit... mais pas encore actif."},
        {"cmd": "ll2", "avant": "Essayons-le tout de suite.", "apres": "command not found : le fichier n'a pas été relu !"},
        {"cmd": "source ~/.bashrc", "avant": "On recharge le fichier.", "apres": ""},
        {"cmd": "type ll2", "avant": "Maintenant l'alias existe.", "apres": "type est une bonne preuve pour l'oral."},
    ],
    "exercices": [
        {"consigne": "Crée (pour la session actuelle seulement) un alias « lst » qui exécute « ls -lt ».",
         "indices": ["alias nom='commande'", "alias lst='ls -lt'"], "solution": ["alias lst='ls -lt'"],
         "check": lambda m, ex: ok_si(ex.sh.session.aliases.get("lst", "").strip() == "ls -lt", "l'alias lst n'est pas actif ou ne vaut pas 'ls -lt'"),
         "explication": "Pas d'espace autour du = ; apostrophes autour de la commande."},
        {"consigne": "Rends permanent un alias « voirpasswd » qui affiche /etc/passwd (écris-le dans ~/.bashrc), puis active-le.",
         "indices": ["echo \"alias ...='...'\" >> ~/.bashrc puis source.", "echo \"alias voirpasswd='cat /etc/passwd'\" >> ~/.bashrc ; source ~/.bashrc"],
         "solution": ["echo \"alias voirpasswd='cat /etc/passwd'\" >> ~/.bashrc", "source ~/.bashrc"],
         "check": lambda m, ex: (ok_si(_alias_in(m, "voirpasswd") == "cat /etc/passwd", "l'alias n'est pas dans ~/.bashrc avec la valeur 'cat /etc/passwd'")
                                 if _alias_in(m, "voirpasswd") != "cat /etc/passwd" else
                                 ok_si("voirpasswd" in ex.sh.session.aliases, "il est dans ~/.bashrc mais pas actif : source ~/.bashrc")),
         "explication": "Écrire dans .bashrc = permanent ; source = tout de suite."},
        {"consigne": "Fais en sorte que root voie la date à chaque CONNEXION (ajoute la commande date dans le bon fichier).",
         "indices": ["Le fichier lu à la connexion est ~/.bash_profile.", "echo 'date' >> ~/.bash_profile"],
         "solution": ["echo 'date' >> ~/.bash_profile"],
         "check": lambda m, ex: ok_si(any(l.strip() == "date" for l in contenu(m, "/root/.bash_profile").split("\n")),
                                      "la ligne « date » n'est pas dans /root/.bash_profile"),
         "explication": ".bash_profile est exécuté à chaque connexion (comme tail -n 10 de la mission 8)."},
    ],
    "libre": {"missions": [7]},
    "quiz": [
        {"q": "Quel fichier faut-il modifier pour qu'un alias soit permanent ?", "ok": [[r"bashrc"]], "reponse": "~/.bashrc", "explication": ""},
        {"q": "Quelle commande recharge ~/.bashrc sans se reconnecter ?", "ok": [[r"source|^\.\s"]], "reponse": "source ~/.bashrc", "explication": "ou . ~/.bashrc"},
        {"q": "Quel fichier est lu à chaque connexion (login) ?", "ok": [[r"bash_profile|profile"]], "reponse": "~/.bash_profile", "explication": ""},
        {"q": "Écris l'alias hello qui affiche /etc/fstab.", "ok": [[r"alias\s+hello=['\"]?\s*cat\s+/etc/fstab"]], "reponse": "alias hello='cat /etc/fstab'", "explication": ""},
        {"q": "Comment prouves-tu qu'une commande hello est un alias ?", "ok": [[r"type\s+hello|^alias|which\s+hello|alias hello"]], "reponse": "type hello (ou alias)", "explication": ""},
    ],
    "revoir": "la différence .bashrc / .bash_profile, la syntaxe alias nom='cmd', >> et source.",
}
