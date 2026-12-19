ETAPE = {
    "num": 13,
    "titre": "Révision mélangée",
    "missions": list(range(1, 14)),
    "lecon": [
        """RÉVISION FINALE : CONDITIONS PROCHES DE L'EXAMEN

  10 missions tirées au hasard parmi les 13, dans le désordre, avec des valeurs aléatoires
  (noms d'utilisateurs, IP, minutes du cron, limites de quota...).
  Pas d'indice, pas d'aide automatique. Tu tapes « corriger » quand tu as fini.

  Validation : 80 % des points → la roadmap est terminée et l'examen SANS assistance est débloqué.

  Méthode conseillée (comme à l'examen) :
   1. lis tout l'énoncé (enonce), commence par ce que tu maîtrises le mieux ;
   2. VÉRIFIE chaque mission avec la commande de preuve (chage -l, ls -ld, crontab -l, repquota...) ;
   3. ne redémarre jamais sans avoir testé /etc/fstab (mount -a).""",
    ],
    "demo": [],
    "exercices": [],
    "libre": {"revision": 10},
    "quiz": [],
    "revoir": "les missions ratées : refais l'étape correspondante de la roadmap.",
}
