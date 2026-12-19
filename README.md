# Simulateur d'examen de labo Linux (AlmaLinux 10)

Un faux terminal AlmaLinux en Python pour s'entraîner à l'examen de laboratoire :
utilisateurs, droits, sticky bit, /etc/skel, alias, cron, fstab, quotas, LVM, nmcli, systemd, iptables, NFS.
Rien n'est modifié sur ta vraie machine : tout se passe en mémoire.

## Lancer

```bash
python3 simulateur.py            # option : --no-color
```

Python 3.9+ suffit, bibliothèque standard uniquement (rien à installer).

## Menu

1. **Roadmap** : 14 étapes (0 à 13). Chaque étape contient une leçon, une démo à recopier, des exercices guidés,
   un exercice libre, un quiz et une validation (≥ 80 %). Une étape s'ouvre quand la précédente est validée.
2. **Examen avec assistance** (GR1, GR2 ou aléatoire) : `indice n`, `verifier n`, `pourquoi n`, aide automatique
   sur les erreurs typiques. Le chrono ne bloque pas.
3. **Examen sans assistance** : 2 h strictes, aucune aide, `reboot` a de vraies conséquences. À la fin : oral,
   note /20, temps par question, solutions commentées et notions faibles.
4. **Entraînement libre** sur une mission précise, avec des valeurs aléatoires.
5. **Mode oral** : les questions du prof.
6. **Progression** : étapes, historique des notes, notions faibles.
7. **Reprendre** la session d'examen sauvegardée (sauvegarde automatique après chaque commande).
8. **Carnet d'erreurs**. 9. **Réinitialiser**.

## Commandes spéciales (dans le terminal simulé)

| Commande | Effet |
|---|---|
| `enonce` | réaffiche l'énoncé |
| `indice n` | indice progressif (3 niveaux, -10 % des points de la question par niveau) |
| `verifier n` | corrige la question n ; après 3 échecs, propose la solution (note plafonnée à 50 %) |
| `pourquoi n` | à quoi sert la question en vrai |
| `temps` | temps écoulé / restant |
| `corriger` | rendre la copie |
| `erreurs`, `progression`, `aide`, `quitter` | comme leur nom l'indique |

En examen sans assistance, seules `enonce`, `temps`, `corriger` et `quitter` restent disponibles.
L'éditeur (`nano`/`vi`) est un mini-éditeur ligne par ligne : `a texte`, `r 3 texte`, `d 3`, `wq`, `q!`.
Tab complète les commandes et les chemins ; les flèches parcourent l'historique.

## Organisation

```
simulateur.py          point d'entrée
sim/
  fs.py, machine.py    système de fichiers et état de la machine (sérialisable en JSON)
  shell.py             tokenizer, pipes, redirections, alias, su, scripts
  editor.py            mini-éditeur
  commands/            les commandes Linux simulées
  missions.py          les 13 missions (énoncé, vérification, indices, solution, pièges)
  checks.py, grader.py correction et notation
  exam.py, roadmap.py, oral.py, app.py, terminal.py
  contenu/             contenu pédagogique (leçons, exercices, quiz, oral) : un fichier par étape
sauvegarde/            progression et session (créé automatiquement ; variable SIMULATEUR_DATA pour le déplacer)
tests/
```

## Tests

```bash
python3 -m unittest
```

Les tests vérifient :

- que les solutions GR1, GR2 et aléatoires donnent 20/20 ;
- que les pièges sont bien reproduits (`lvextend` sans `-r`, alias sans `source`, `quotacheck` avant remount,
  fstab cassé et mode urgence, NFS avec un espace avant la parenthèse, daemon-reload oublié…) ;
- que chaque exercice de la roadmap se résout avec sa propre solution ;
- que l'aide est refusée en examen sans assistance.

Commande cachée dans la roadmap ou au verrou de l'examen sans assistance : `debloquer`.
