from ._aide import tape, contenu, ok_si
from .. import checks as C


def _line_ok(m, mins, hours, dom, mon, cmd_re, dow="*"):
    import re
    for src, mi, ho, dm, mo, dw, cmd in C.cron_entries(m):
        if C.field_values(mi, 0, 59) == mins and C.field_values(ho, 0, 23) == hours and \
                C.field_values(dm, 1, 31) == dom and C.field_values(mo, 1, 12, C.MONTHS) == mon and \
                (dw == dow or C.field_values(dw, 0, 7, C.DAYS) == C.field_values(dow, 0, 7, C.DAYS)) and re.search(cmd_re, cmd):
            return True
    return False


def _ex1(m, ex):
    return ok_si(_line_ok(m, {30}, {2}, set(range(1, 32)), set(range(1, 13)), r"date\s*>>\s*/tmp/date\.log"),
                 "aucune ligne « 30 2 * * * date >> /tmp/date.log » dans la crontab de root (crontab -l pour voir)")


def _ex2(m, ex):
    return ok_si(_line_ok(m, set(range(0, 60, 10)), set(range(9, 17)), set(range(1, 32)), set(range(1, 13)), r"free.*>>\s*/tmp/ram"),
                 "il faut */10 9-16 * * * free -m >> /tmp/ram")


def _ex3(m, ex):
    return ok_si(_line_ok(m, {0}, {8}, {14}, {7}, r"uptime.*>>\s*/tmp/up"),
                 "il faut 0 8 14 7 * uptime >> /tmp/up (minute heure jour mois jour_semaine)")


ETAPE = {
    "num": 5,
    "titre": "Planification (cron)",
    "missions": [8],
    "lecon": [
        """CRON : EXÉCUTER UNE COMMANDE AUTOMATIQUEMENT

  Une ligne de crontab = 5 champs de TEMPS + la COMMANDE

   */7   8-11   19    12    *    free -m >> /tmp/mem
   │     │      │     │     │    └── commande (>> pour ajouter au fichier)
   │     │      │     │     └── jour de la semaine (0-7, 0 et 7 = dimanche ; * = tous)
   │     │      │     └── mois (1-12)
   │     │      └── jour du mois (1-31)
   │     └── heure (0-23)
   └── minute (0-59)

  *      = toutes les valeurs        8-11  = de 8 à 11 (plage)
  */7    = toutes les 7 unités       1,15  = le 1 et le 15 (liste)

  « entre 8h et 12h » → heures 8-11  (8h00 … 11h59). 8-12 lancerait aussi à 12h00, 12h07... !""",
        """LES COMMANDES

  crontab -e    éditer la crontab de l'utilisateur courant (ouvre l'éditeur)
  crontab -l    lister (c'est la PREUVE à l'oral)
  crontab -r    tout supprimer (attention !)
  date          pour connaître le jour et le mois d'aujourd'hui

  Mesurer la machine :
    free -m      mémoire (en Mo)          → mémoire libre
    top -bn1     un instantané de top (b = mode batch, n1 = une seule fois) → CPU
    vmstat       résumé mémoire / CPU

  AFFICHER LES 10 DERNIÈRES LIGNES À LA CONNEXION DE ROOT :
    echo 'tail -n 10 /tmp/mem' >> /root/.bash_profile      (.bash_profile = lu à la connexion)

  Si une ligne est invalide, crontab refuse : "bad minute", "bad hour"... → corrige le champ indiqué.""",
    ],
    "demo": [
        {"cmd": "date", "avant": "Quel jour sommes-nous ? (utile pour les champs jour et mois)", "apres": ""},
        {"cmd": "crontab -l", "avant": "Y a-t-il déjà des tâches ?", "apres": "no crontab for root : la crontab est vide."},
        {"cmd": "free -m", "avant": "La commande qui mesure la mémoire.", "apres": "La colonne free = mémoire libre en Mo."},
        {"cmd": "top -bn1 | head -3", "avant": "Le CPU, version script de top.", "apres": "La ligne %Cpu(s) donne l'utilisation du processeur."},
    ],
    "exercices": [
        {"consigne": "Planifie pour root : tous les jours à 2h30, ajouter la date dans /tmp/date.log.",
         "indices": ["minute=30 heure=2, le reste *.", "crontab -e puis :  a 30 2 * * * date >> /tmp/date.log  puis wq"],
         "solution": [("crontab -e", ["a 30 2 * * * date >> /tmp/date.log", "wq"])], "check": _ex1,
         "explication": "Ordre des champs : minute, heure, jour, mois, jour de la semaine."},
        {"consigne": "Ajoute : toutes les 10 minutes, de 9h à 17h (9h00→16h59), ajouter « free -m » dans /tmp/ram.",
         "indices": ["*/10 pour toutes les 10 minutes ; 9-16 pour les heures.", "a */10 9-16 * * * free -m >> /tmp/ram"],
         "solution": [("crontab -e", ["a */10 9-16 * * * free -m >> /tmp/ram", "wq"])], "check": _ex2,
         "explication": "9-16 couvre 9h00 à 16h59 ; 9-17 irait jusqu'à 17h50."},
        {"consigne": "Ajoute : le 14 juillet à 8h00 uniquement, ajouter la sortie de uptime dans /tmp/up.",
         "indices": ["Jour du mois = 14, mois = 7.", "a 0 8 14 7 * uptime >> /tmp/up"],
         "solution": [("crontab -e", ["a 0 8 14 7 * uptime >> /tmp/up", "wq"])], "check": _ex3,
         "explication": "Jour précis = champs 3 et 4 ; jour de la semaine reste *."},
        {"consigne": "Fais en sorte que root voie les 10 dernières lignes de /tmp/ram à chaque connexion.",
         "indices": ["tail -n 10 dans le fichier lu à la connexion.", "echo 'tail -n 10 /tmp/ram' >> /root/.bash_profile"],
         "solution": ["echo 'tail -n 10 /tmp/ram' >> /root/.bash_profile"],
         "check": lambda m, ex: ok_si("tail -n 10 /tmp/ram" in contenu(m, "/root/.bash_profile") or "tail /tmp/ram" in contenu(m, "/root/.bash_profile"),
                                      "la ligne tail -n 10 /tmp/ram n'est pas dans /root/.bash_profile"),
         "explication": ".bash_profile est lu à chaque connexion de root."},
    ],
    "libre": {"missions": [8]},
    "quiz": [
        {"q": "Dans quel ordre sont les 5 champs d'une ligne cron ?", "ok": [[r"minute"], [r"heure"], [r"jour"], [r"mois"]],
         "reponse": "minute heure jour_du_mois mois jour_de_la_semaine", "explication": ""},
        {"q": "Comment écrit-on « toutes les 7 minutes » ?", "ok": [[r"\*/7"]], "reponse": "*/7", "explication": ""},
        {"q": "Quel champ d'heures pour « entre 8h et 12h » ?", "ok": [[r"\b8-11\b"]], "reponse": "8-11", "explication": "8-12 inclurait 12h00-12h59."},
        {"q": "Quelle commande prouve à l'oral que la tâche est planifiée ?", "ok": [[r"crontab\s+-l"]], "reponse": "crontab -l", "explication": ""},
        {"q": "Quelle commande donne l'utilisation CPU en une seule fois, utilisable dans un script ?", "ok": [[r"top\s+-b\s*n\s*1|top -bn1|top -b -n ?1|mpstat|vmstat"]],
         "reponse": "top -bn1", "explication": "-b = batch, -n1 = une itération."},
    ],
    "revoir": "les 5 champs (minute heure jour mois jour_semaine), */N, les plages 8-11 et tail -n 10 dans .bash_profile.",
}
