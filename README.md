# 🐧 Simulateur d'examen de labo Linux — AlmaLinux 10

> Apprendre les bases de l'administration d'AlmaLinux **sans machine virtuelle**, sans rien casser,
> et s'entraîner à l'examen de laboratoire dans des conditions qui ressemblent au vrai.

```bash
git clone https://github.com/XELAEYORVED/Simulateur-Almalinux.git
cd Simulateur-Almalinux
python3 simulateur.py
```

Rien à installer : Python 3.9 ou plus récent suffit (bibliothèque standard uniquement).
Fonctionne sur macOS, Linux et Windows (sous Windows, Tab et l'historique peuvent être limités).

---

## Sommaire

1. [Le but du projet](#-le-but-du-projet)
2. [Ce qu'on apprend (les bases d'AlmaLinux)](#-ce-quon-apprend--les-bases-dalmalinux)
3. [L'interface, écran par écran](#-linterface-écran-par-écran)
4. [Les commandes spéciales](#-les-commandes-spéciales-du-simulateur)
5. [Comment la note est calculée](#-comment-la-note-est-calculée)
6. [La sauvegarde de la progression](#-la-sauvegarde-de-la-progression)
7. [Les pièges reproduits](#-les-pièges-reproduits-comme-sur-une-vraie-machine)
8. [Conseils pour réussir l'examen](#-conseils-pour-réussir-lexamen)
9. [Pour les curieux : comment c'est fait](#-pour-les-curieux--comment-cest-fait)

---

## 🎯 Le but du projet

**AlmaLinux** est une distribution Linux gratuite, compatible avec Red Hat Enterprise Linux (RHEL).
On la trouve sur énormément de serveurs en entreprise. Savoir l'administrer, c'est savoir :
créer des comptes, gérer des droits, configurer le réseau, ajouter du disque, lancer des services,
sécuriser la machine…

Le problème quand on débute : pour s'entraîner, il faut une machine virtuelle, et la moindre erreur
(un `/etc/fstab` mal écrit, une règle de pare-feu de trop) peut la rendre inutilisable.

Ce simulateur règle ce problème :

- 🖥️ **Un faux terminal AlmaLinux réaliste** : même prompt `[root@alma ~]#`, mêmes commandes, mêmes messages
  d'erreur (en anglais, comme sur la vraie machine). Tout se passe **en mémoire** : ta vraie machine n'est
  jamais modifiée.
- 📚 **Un parcours pour apprendre de zéro** : 14 étapes, chacune avec une leçon courte, une démo,
  des exercices guidés, un exercice libre et un quiz.
- 📝 **Des examens blancs** reprenant les 13 missions typiques de l'examen de labo (versions GR1, GR2 et
  aléatoire), avec une note sur 20, une correction détaillée et un oral simulé.
- 🔍 **Une correction qui explique** : pas seulement « faux », mais *ce qui manque*, *pourquoi c'est utile
  dans la vraie vie* et *quelle étape revoir*.

Tous les textes du simulateur sont en français, les sorties des commandes restent en anglais, comme
sur un vrai serveur.

---

## 🧠 Ce qu'on apprend : les bases d'AlmaLinux

| Étape | Thème | Ce que tu sauras faire | Commandes clés |
|:---:|---|---|---|
| 0 | Survie dans le terminal | se déplacer, lire et écrire des fichiers, comprendre une erreur | `pwd` `ls` `cd` `cat` `echo >` `>>` `nano` |
| 1 | Utilisateurs | créer des comptes, mots de passe, expiration | `useradd` `passwd` `chage -E` `id` |
| 2 | Groupes et droits | dossier partagé entre deux utilisateurs | `groupadd` `gpasswd` `chgrp` `chmod 770` |
| 3 | Droits spéciaux | sticky bit, SUID, fichiers par défaut des nouveaux comptes | `chmod 1777` `find -perm -4000` `/etc/skel` |
| 4 | Fichiers du shell | créer ses propres commandes (alias) qui survivent à la reconnexion | `alias` `~/.bashrc` `source` |
| 5 | Planification | lancer une tâche automatiquement à heure fixe | `crontab -e` `*/7 8-11 …` |
| 6 | fstab et montage | monter, remonter en lecture seule, ne pas casser le démarrage | `/etc/fstab` `mount -o remount` `findmnt` |
| 7 | Quotas | limiter l'espace ou le nombre de fichiers d'un utilisateur | `usrquota` `quotacheck` `setquota` `repquota` |
| 8 | Disques et LVM | ajouter de la place à `/home` sans tout réinstaller | `fdisk` `pvcreate` `vgextend` `lvextend -r` |
| 9 | Réseau | IP fixe, passerelle, DNS | `nmcli con mod` `nmcli con up` `ip a` |
| 10 | Services systemd | démarrer un service et l'activer au boot | `systemctl enable --now` `daemon-reload` |
| 11 | Scripts et iptables | pare-feu qui n'autorise que certains ports, lancé au démarrage | `iptables -P INPUT DROP` script + service |
| 12 | NFS | partager un dossier sur le réseau | `/etc/exports` `exportfs -ra` `showmount -e` |
| 13 | Révision mélangée | 10 missions tirées au hasard, comme un mini-examen | tout ce qui précède |

Chaque étape correspond à une ou plusieurs **missions de l'examen** (M1 à M13). Une fois la roadmap finie,
tu as vu tout ce qui peut tomber.

---

## 🖥️ L'interface, écran par écran

Le simulateur fonctionne entièrement dans le terminal (pas de fenêtre graphique) : c'est voulu,
l'examen se passe aussi en ligne de commande. L'interface utilise des couleurs, des cadres et des icônes
pour rester lisible (`--no-color` pour les désactiver).

### 1. Le menu principal

C'est l'écran d'accueil. En haut : ta progression dans la roadmap, ta dernière note et le nombre
d'erreurs notées. On choisit en tapant le chiffre puis Entrée.

```
   Simulateur d'examen de labo Linux — AlmaLinux 10 — rien n'est modifié sur ta vraie machine
   Roadmap : ███░░░░░░░░░░░ 3/14 étapes   │   Dernière note : 14.50/20   │   Erreurs notées : 12
   💾 Sauvegarde automatique : …/Simulateur-Almalinux/sauvegarde

┌─ MENU PRINCIPAL ──────────────────────────────────────────────────────────────
  1  Roadmap d'apprentissage              les notions une par une, de zéro
  2  Examen AVEC assistance               indices, vérification, chrono non bloquant
  3  Examen SANS assistance               conditions réelles : 2 h strict, oral, note /20
  4  Entraînement libre par mission       une mission précise, valeurs aléatoires
  5  Mode oral                            les questions du prof
  6  Progression                          tableau de bord, notes, notions faibles
  7  Reprendre la session sauvegardée
  8  Carnet d'erreurs
  9  Réinitialiser                        effacer la progression
  0  Quitter
└───────────────────────────────────────────────────────────────────────────────
menu> _
```

| Choix | À utiliser quand… |
|---|---|
| **1 Roadmap** | tu débutes, ou tu veux revoir une notion précise |
| **2 Examen avec assistance** | tu connais les notions et veux t'entraîner sur un examen complet, avec de l'aide si tu bloques |
| **3 Examen sans assistance** | tu veux te tester en conditions réelles (débloqué après la roadmap) |
| **4 Entraînement par mission** | une mission précise te pose problème (ex. : LVM) et tu veux la refaire plusieurs fois |
| **5 Mode oral** | tu veux réviser les questions théoriques du prof |
| **6 Progression** | tu veux voir où tu en es et tes points faibles |
| **7 Reprendre** | tu avais quitté un examen en cours |
| **8 Carnet d'erreurs** | tu veux revoir tes erreurs et les bonnes réponses |

### 2. La roadmap

La liste des 14 étapes. ✅ = validée, ▶ = ouverte, 🔒 = verrouillée (il faut valider la précédente).

```
╔═══════════════════════════════════════════════════════════════════════╗
║ ROADMAP D'APPRENTISSAGE                                               ║
╚═══════════════════════════════════════════════════════════════════════╝
  ✅  0. Survie dans le terminal
  ✅  1. Utilisateurs                        → missions M1
  ▶   2. Groupes et droits                   → missions M2
  🔒  3. Droits spéciaux et /etc/skel        → missions M3, M4, M12
  🔒  4. Fichiers du shell et alias          → missions M7
  ...
roadmap> _
```

Une étape se déroule toujours dans cet ordre :

1. **Révision espacée** : 2 mini-exercices tirés des étapes déjà validées (en priorité celles où tu t'es trompé).
2. **Leçon** : 2 à 3 écrans courts avec des schémas. Entrée pour passer à la suite.
3. **Démo** : tu recopies les commandes une par une et tu vois le résultat, avec une explication.
4. **Exercices guidés** : une consigne, tu tapes tes commandes, l'exercice est validé **automatiquement** dès
   que c'est juste. Tu peux demander `indice`, `verifier` ou `solution`.
5. **Exercice libre** : formulé comme à l'examen, sur une machine neuve, **sans aide**. Tape `corriger` quand tu as fini.
6. **Quiz** : 5 questions comme à l'oral. Réponds avec une commande ou quelques mots-clés.
7. **Résultat** : l'étape est validée à **80 %** (exercice libre réussi = 50 %, chaque bonne réponse au quiz = 10 %).
   Sinon, le simulateur liste précisément ce qu'il faut revoir.

Pendant une étape, tape `menu` pour l'interrompre.

### 3. Le terminal d'examen

Après l'énoncé, l'écran de connexion d'AlmaLinux s'affiche, puis le prompt. À partir de là, **tu es sur
une machine AlmaLinux** : tu tapes de vraies commandes Linux.

```
AlmaLinux 10.0 (Purple Lion)
Kernel 6.12.0-55.el10.x86_64 on x86_64

alma login: root
Password:
Last login: Sat Dec 19 20:57:54 2026 from 192.168.0.10
[root@alma ~]# useradd user1
[root@alma ~]# passwd user1
Changing password for user user1.
New password:
Retype new password:
passwd: all authentication tokens updated successfully.
[root@alma ~]# verifier 1
❌ Question 1 — Utilisateurs et expiration : 0 %
   ✗ utilisateur(s) manquant(s) : user2, examuser, lastuser
   ✗ pas de mot de passe pour : user2, examuser, lastuser (passwd <user>)
   ✗ le COMPTE de lastuser n'expire pas demain (chage -E 2026-12-20 lastuser)
[root@alma ~]# indice 1
💡 Indice 1/3 : Notion : création d'utilisateurs (étape 1) et date d'expiration du COMPTE.
[root@alma ~]# ls -ld /tmp
drwxrwxrwt. 2 root root  4096 Dec 19 20:57 /tmp
[root@alma ~]# _
```

Ce qui rend le terminal réaliste :

- **Le prompt change** selon l'utilisateur : `[root@alma ~]#` pour root, `[user1@alma ~]$` après `su - user1`.
- **Tab** complète les commandes et les chemins, **↑ / ↓** parcourent l'historique, **Ctrl-C** annule la ligne,
  **Ctrl-D** quitte un `su`.
- **Le chrono** s'affiche dans le titre de la fenêtre du terminal et régulièrement sous le prompt.
- Pipes `|`, redirections `>` `>>` `2>/dev/null`, `&&`, `;`, variables, `$(…)`, `{1..5}`, jokers `*`.
- Une faute de frappe donne `-bash: lss: command not found`, et en mode assisté une suggestion
  `(vouliez-vous dire « less » ?)`.

### 4. L'éditeur de texte (nano / vi)

Pour modifier un fichier (`nano /etc/fstab`, `vi ~/.bashrc`, `crontab -e`…), le simulateur ouvre un
**mini-éditeur ligne par ligne**. Il affiche le fichier numéroté, et on le modifie avec des commandes courtes :

```
── nano /etc/fstab ──
  1 │ UUID=… /                       xfs     defaults        0 0
  2 │ UUID=… /boot                   xfs     defaults        0 0
  3 │ /dev/mapper/almalinux-home /home ext4  defaults        1 2
édition> r 3 /dev/mapper/almalinux-home /home ext4  defaults,usrquota 1 2
édition> wq
```

| Commande | Effet |
|---|---|
| `a texte` | ajoute une ligne à la fin |
| `i 3 texte` | insère une ligne avant la ligne 3 |
| `r 3 texte` | remplace la ligne 3 |
| `d 3` | supprime la ligne 3 |
| `p` | réaffiche le fichier |
| `w` / `wq` | enregistre / enregistre et quitte |
| `q!` | quitte sans enregistrer |
| `h` | aide |

### 5. La correction

Quand tu tapes `corriger`, chaque question est notée et expliquée :

```
╔═══════════════════════════════════════════════════════════════════════╗
║ CORRECTION — note : 14.55 / 20                                        ║
╚═══════════════════════════════════════════════════════════════════════╝
✅  Q1 — Utilisateurs et expiration          [1.82 / 1.82]
⚠️  Q10 — Agrandir /home de 1 Go (LVM)       [0.91 / 1.82]
     ✓ le volume logique home fait bien 1 Go de plus
     ✗ le système de fichiers n'a pas été agrandi : df -h ne voit rien
     Solution commentée :
       lvextend -r -L +1G /dev/almalinux/home
         # -r agrandit AUSSI le système de fichiers (sinon df -h ne change pas)
     Pourquoi : …
     → À revoir : étape 8 de la roadmap
Notions faibles → étapes conseillées : 8 (Disques et LVM)
```

✅ = juste, ⚠️ = partiel, ❌ = faux. En examen sans assistance, il y a aussi le **temps passé par question**
et le résultat de l'**oral**.

### 6. L'oral

À la fin de l'examen sans assistance, le « prof » choisit 4 à 5 questions que tu as traitées et te demande
de **prouver** ta réponse avec une commande, comme à l'examen :

```
🎓 Prof (question 4) : Montre-moi le sticky bit sur /exam.
[root@alma ~]# ls -ld /exam
drwxrwxrwt. 2 root root  4096 Dec 19 21:10 /exam
   ✅ Le prof hoche la tête : c'est la bonne preuve.
```

Le **mode oral** du menu (choix 5) pose quant à lui des questions de cours :
« À quoi sert le sticky bit ? », « Quelle différence entre `chage -E` et `chage -M` ? »…

### 7. Progression et carnet d'erreurs

```
Roadmap :
   0. Survie dans le terminal          ✅ validée  ██████████ 100 %  (1 essai(s))
   1. Utilisateurs                     ✅ validée  █████████·  90 %  (2 essai(s))
   2. Groupes et droits                ▶ ouverte   █████·····  50 %  (1 essai(s))
Examens (3) :
  2026-12-19 14:02  assist GR1  12.40/20 ▇▇▇▇▇▇▇▇▇▇▇▇
  2026-12-19 18:30  sans   GR2  14.55/20 ▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇
  Tendance : +2.15 ↑
Notions faibles (erreurs par étape) :
  étape  8 Disques et LVM                   ■■■■■ 5
```

Le **carnet d'erreurs** (menu 8, ou la commande `erreurs`) garde chaque erreur avec ta réponse,
la bonne réponse et l'explication.

---

## ⌨️ Les commandes spéciales du simulateur

Ces commandes ne sont pas des commandes Linux : elles parlent au simulateur.

| Commande | Effet | Avec assistance | Sans assistance |
|---|---|:---:|:---:|
| `enonce` | réaffiche l'énoncé | ✅ | ✅ |
| `temps` | temps écoulé et restant | ✅ | ✅ |
| `corriger` | rendre la copie et voir la note | ✅ | ✅ |
| `quitter` / `menu` | sauvegarder et revenir au menu | ✅ | ✅ |
| `indice n` | indice pour la question n (3 niveaux, du plus vague au plus précis) | ✅ | ❌ |
| `verifier n` | dit ce qui est juste et ce qui manque à la question n | ✅ | ❌ |
| `pourquoi n` | à quoi sert la question dans la vraie vie | ✅ | ❌ |
| `erreurs` | carnet d'erreurs | ✅ | ❌ |
| `progression` | tableau de bord | ✅ | ❌ |
| `aide` | liste des commandes spéciales | ✅ | ❌ |

Dans la roadmap, il y a aussi `solution`, `passer` et `lecon` (revoir la leçon).

---

## 📊 Comment la note est calculée

- La note est sur **20**, et chaque question vaut la même chose (20 / nombre de questions).
- Une question peut être **partiellement juste** : chaque élément vérifié rapporte une partie des points.
- **Indices** : chaque niveau utilisé retire 10 % des points de la question.
- **Solution affichée** (proposée après 3 `verifier` ratés) : la question est plafonnée à 50 %.
- **Examen sans assistance** : le chrono de **2 h** est strict. À 0, la session se ferme et la correction démarre.
- **Redémarrage** : `reboot` fonctionne vraiment. Si `/etc/fstab` est cassé, la machine démarre en
  **mode urgence**, et les questions qui dépendent des services sont perdues tant que ce n'est pas réparé.

---

## 💾 La sauvegarde de la progression

**Tout est sauvegardé automatiquement**, tu n'as rien à faire :

| Quoi | Quand | Fichier |
|---|---|---|
| Étapes validées, notes, carnet d'erreurs, oral | dès qu'une étape, un examen ou une erreur est enregistré | `sauvegarde/progression.json` |
| Examen en cours (machine, commandes, chrono, indices) | après **chaque commande** | `sauvegarde/session.json` |

- Le menu affiche `💾 Sauvegarde automatique : …` avec l'emplacement du dossier.
- Tu peux fermer le simulateur au milieu d'un examen (`quitter`, ou même fermer la fenêtre) : au
  prochain lancement, le choix **7 Reprendre la session sauvegardée** te remet exactement où tu en étais.
- Une étape de roadmap interrompue n'est pas reprise au milieu : seul son résultat final compte.
- Le dossier `sauvegarde/` reste sur ton ordinateur (il n'est pas envoyé sur GitHub).
  Pour le déplacer : variable d'environnement `SIMULATEUR_DATA=/autre/dossier`.
- **9 Réinitialiser** efface tout (confirmation en tapant `oui`).

---

## 🪤 Les pièges reproduits, comme sur une vraie machine

Le simulateur ne se contente pas d'accepter les commandes : il reproduit les comportements qui font
perdre des points à l'examen.

| Piège | Ce qui se passe |
|---|---|
| `lvextend` sans `-r` | le volume grossit, mais `df -h` ne voit rien : il faut aussi `resize2fs` |
| `pvcreate` juste après `fdisk` | `No device found` : le noyau n'a pas relu la table, il faut `partprobe` |
| alias ajouté dans `~/.bashrc` sans `source` | `command not found` tant qu'on ne recharge pas le fichier |
| `quotacheck` avant `mount -o remount` | `Cannot find filesystem` : l'option `usrquota` n'est pas encore active |
| faute dans `/etc/fstab` puis `reboot` | démarrage en **mode urgence**, `/` en lecture seule |
| `usermod -G` sans `-a` | l'utilisateur perd ses autres groupes |
| espace dans `/etc/exports` : `toto (rw)` | l'option s'applique à **tout le monde**, pas à toto |
| fichier `.service` modifié sans `daemon-reload` | systemd prévient que l'unité a changé sur le disque |
| `chage -M` au lieu de `chage -E` | expire le **mot de passe** au lieu du **compte** |
| droits `775` au lieu de `770` | les « autres » gardent l'accès au dossier |
| ligne cron invalide | `crontab` refuse d'installer le fichier (`bad minute`) |

---

## 🏆 Conseils pour réussir l'examen

1. **Fais la roadmap dans l'ordre**, même si tu crois connaître : les quiz préparent l'oral.
2. **Vérifie toujours ton travail** : `id user1`, `ls -ld /dossier`, `df -h`, `systemctl status`, `crontab -l`.
   C'est exactement ce que le prof demandera à l'oral.
3. **Lis les messages d'erreur** : ils disent quelle commande parle, sur quel fichier, et pourquoi.
4. **Méfie-toi de `>`** : il écrase le fichier. Pour ajouter, utilise `>>`.
5. **Ne redémarre pas sans raison**, et relis `/etc/fstab` avec `mount -a` avant tout `reboot`.
6. Passe l'**examen avec assistance** plusieurs fois (GR1, GR2, puis aléatoire), puis l'examen **sans assistance**
   jusqu'à dépasser 16/20.

---

## 🔧 Pour les curieux : comment c'est fait

Tout est écrit en Python, sans aucune dépendance.

```
simulateur.py          point d'entrée
sim/
  fs.py                faux système de fichiers (droits, propriétaires, sticky, SUID, lecture seule, quotas)
  machine.py           état de la machine : utilisateurs, disques, LVM, réseau, services… (sauvegardable en JSON)
  shell.py             interpréteur façon bash : guillemets, pipes, redirections, alias, su, scripts
  editor.py            mini-éditeur ligne par ligne
  commands/            plus de 150 commandes Linux simulées (fichiers, utilisateurs, droits, réseau, stockage, système)
  missions.py          les 13 missions : énoncé, vérification, indices, solution, pièges
  checks.py, grader.py correction et notation
  exam.py              examens, entraînement, oral simulé
  roadmap.py           déroulement des étapes
  terminal.py          interface : prompt, couleurs, chrono, historique, complétion
  app.py               menu principal
  contenu/             tout le contenu pédagogique : un fichier par étape + questions d'oral
tests/                 tests automatiques
```

Lancer les tests :

```bash
python3 -m unittest
```

Ils vérifient que les solutions de GR1, GR2 et des examens aléatoires donnent 20/20, que les pièges sont
bien reproduits, que chaque exercice de la roadmap se résout avec sa propre solution, et que l'aide est
bien refusée en examen sans assistance.

> 🔓 Astuce : la commande cachée `debloquer` (dans la roadmap, ou au verrou de l'examen sans assistance)
> ouvre toutes les étapes.
