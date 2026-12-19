# Projet : Simulateur de terminal Linux pour l'examen de labo (AlmaLinux)

## Ce que je veux

Un **simulateur de terminal en ligne de commande**, écrit en **Python 3 (bibliothèque standard uniquement, aucun `pip install`)**, que je lance en local sur ma machine AlmaLinux 10 avec :

```bash
python3 simulateur.py
```

- **Aucune interface graphique** : tout se passe dans le terminal (prompt, couleurs ANSI autorisées).
- **Rien n'est réellement modifié sur mon système** : le simulateur garde un faux système de fichiers et un faux état machine en mémoire (sauvegardé dans un fichier JSON pour reprendre plus tard).
- But : m'entraîner à l'examen de labo Linux en tapant les **vraies commandes**, et être **corrigé automatiquement** à la fin de chaque mission ou de l'examen.
- Je ne connais pas beaucoup de commandes : le simulateur doit m'aider (indices, messages d'erreur clairs en français).

## Contexte de l'examen

Examen de 2 h, correction orale à la fin. Les questions reviennent toujours selon le même modèle (deux versions connues, GR1 et GR2). Le simulateur doit couvrir **ces 13 types de missions** :

| # | Mission | Variante GR1 | Variante GR2 |
|---|---------|--------------|--------------|
| 1 | Créer user1, user2, examuser, lastuser avec mots de passe | le **compte** de lastuser expire demain (`chage -E`) | le **mot de passe** de lastuser expire demain (`chage -M 1`) |
| 2 | Dossier `/users` accessible seulement à user1 et user2 (+ root) | rwx (770) | r-x (750) |
| 3 | Fichier `roi.txt` automatiquement dans le home de tout nouvel utilisateur | `/etc/skel/roi.txt` | idem |
| 4 | `/exam` : tout le monde écrit, personne n'efface les fichiers des autres | `chmod 1777` (sticky bit) | idem |
| 5 | Config réseau avec `nmcli` | IP 192.168.0.1/24, DNS 192.168.0.2, passerelle 192.168.0.2 | IP 192.168.0.1/24, DNS 192.168.0.1 + 8.8.8.8 |
| 6 | Partage NFS `/partage` en rw, fichiers distants appartenant à un user (`all_squash,anonuid,anongid`) | hôtes `toto` et `ivan`, user1 | réseau 192.168.0.0/24, user2 |
| 7 | Créer une commande (alias dans `~/.bashrc`) | `hello` = `cat /etc/fstab` | `toto` = afficher le fichier de config réseau (`/etc/NetworkManager/system-connections/<iface>.nmconnection`) |
| 8 | Cron entre 8 h et 12 h aujourd'hui + root voit les 10 dernières lignes à la connexion (`tail -n 10` dans `/root/.bash_profile`) | toutes les 7 min, mémoire libre → `/tmp/mem` | toutes les 12 min, CPU → `/tmp/cpu` |
| 9 | Quotas sur `/home` pour examuser (ext4 : `usrquota` dans fstab, remount, `quotacheck -cum`, `quotaon`, `setquota`/`edquota`) | max 50 fichiers (inodes) | max 200 Mo, 1 bloc = 1 ko → 204800 blocs |
| 10 | Ajouter 1 Go à `/home` avec LVM (`fdisk` → `partprobe` → `pvcreate` → `vgextend` → `lvextend -r -L +1G`) | oui | oui |
| 11 | Script iptables (n'autoriser que ports 21 et 22) lancé au démarrage via un service systemd | `WantedBy=multi-user.target` | `WantedBy=graphical.target` |
| 12 | (GR2) Écrire dans `/tmp/exam.txt` la commande qui trouve les fichiers SUID | — | `find / -perm -4000` |
| 13 | (GR2) Mettre `/boot` en lecture seule (`ro` dans fstab + `mount -o remount,ro /boot`) | — | oui |

## Menu principal

Au lancement :

1. **Roadmap d'apprentissage** (voir section suivante) : les notions une par une, de zéro, dans l'ordre.
2. **Examen avec assistance** (GR1, GR2 ou aléatoire).
3. **Examen sans assistance** (GR1, GR2 ou aléatoire), conditions réelles.
4. **Entraînement libre par mission** : je choisis une mission précise.
5. **Mode oral** seul.
6. **Progression** : tableau de bord (étapes validées, notes des examens, notions faibles).
7. Reprendre la session sauvegardée / réinitialiser.

« Aléatoire » = mélange GR1/GR2 et change les valeurs (noms d'utilisateurs, IP, minutes du cron, limite de quota, nom des dossiers, nom de l'alias…) pour que je n'apprenne pas les réponses par cœur.

## Roadmap d'apprentissage (le cœur du projet)

Je pars de presque zéro. La roadmap doit m'apprendre **chaque notion vraiment bien**, une à la fois, dans un ordre où chaque étape s'appuie sur les précédentes. Une étape suivante est **verrouillée** tant que la précédente n'est pas validée (avec une option cachée `debloquer` si je veux sauter).

### Structure identique pour chaque étape

1. **Leçon (2-3 écrans max)** : à quoi ça sert, dans quel cas l'examen le demande, un petit schéma ASCII si utile, les 3-5 commandes de l'étape avec leur syntaxe expliquée morceau par morceau (ex. `chmod 750 /users` → 7 = propriétaire rwx, 5 = groupe r-x, 0 = autres rien).
2. **Démo guidée** : le simulateur affiche une commande, explique ce qu'elle va faire, je la **retape** moi-même, il montre le résultat et le commente (« regarde le `t` à la fin de `drwxrwxrwt` : c'est le sticky bit »).
3. **Exercices guidés (3 à 5)** : petites consignes, indices disponibles, correction immédiate après chaque exercice avec explication de l'erreur.
4. **Exercice libre** : une consigne formulée **comme à l'examen**, sans indice, valeurs aléatoires.
5. **Quiz (5 questions)** : questions de type oral (« quelle différence entre `chage -E` et `chage -M` ? », « comment prouves-tu que… ? ») — réponse par commande ou mot-clé.
6. **Validation** : étape validée si ≥ 80 % (exercice libre réussi + quiz). Sinon : le simulateur dit précisément quoi revoir et je recommence avec d'autres valeurs.

**Révision espacée** : au début de chaque nouvelle étape, 2 mini-exercices rapides tirés des étapes déjà validées (en priorité celles où j'ai fait des erreurs). Chaque erreur est enregistrée dans un « carnet d'erreurs » consultable avec la commande `erreurs`.

### Les étapes

| Étape | Notion | Ce que je dois savoir faire à la fin | Missions d'examen débloquées |
|---|---|---|---|
| 0 | **Survie dans le terminal** | `pwd`, `ls -l`, `cd` (chemins absolus/relatifs, `~`, `..`), `cat`, `touch`, `mkdir -p`, `rm`, `echo "..." > fichier` vs `>>`, utiliser le mini-éditeur (`nano`), lire un message d'erreur | — |
| 1 | **Utilisateurs** | `useradd`, `passwd`, `id`, lire `/etc/passwd`, `su -`, `chage -E AAAA-MM-JJ` (compte) vs `chage -M 1` (mot de passe), `chage -l` pour prouver | M1 |
| 2 | **Groupes et droits** | lire `drwxr-x---`, `groupadd`, `gpasswd -M`, `usermod -aG`, `chgrp`, `chown`, `chmod` octal et symbolique, calculer un octal depuis une consigne en français | M2 |
| 3 | **Droits spéciaux et /etc/skel** | sticky bit (`chmod 1777`, `+t`), SUID (le `s`, `find / -perm -4000 2>/dev/null`), `/etc/skel` | M3, M4, M12 |
| 4 | **Fichiers du shell et alias** | différence `~/.bashrc` / `~/.bash_profile`, `alias nom='commande'`, `source`, ajouter une ligne avec `echo ... >>` | M7 |
| 5 | **Planification (cron)** | les 5 champs, `*/N`, plages `8-11`, jour/mois précis, `crontab -e/-l`, `free -m`, `top -bn1`, `>>` vers un fichier ; afficher `tail -n 10` à la connexion de root | M8 |
| 6 | **/etc/fstab et montage** | lire une ligne fstab (6 colonnes), options `defaults`, `ro`, `usrquota`, `mount -o remount`, `mount` pour vérifier, **le danger d'une erreur dans fstab** (démo du démarrage en échec) | M13 |
| 7 | **Quotas** | enchaînement complet : fstab → remount → `quotacheck -cum` → `quotaon` → `setquota`/`edquota` → `repquota` ; blocs vs inodes, soft vs hard, conversion Mo → blocs | M9 |
| 8 | **Disques et LVM** | `lsblk`, `df -h`, PV/VG/LV expliqués avec un schéma, `fdisk` interactif, `partprobe`, `pvcreate`, `vgextend`, `lvextend -r -L +1G`, pourquoi `-r` | M10 |
| 9 | **Réseau** | IP/masque/passerelle/DNS expliqués simplement, `nmcli con show/mod/up`, `ip a`, `ip route`, `/etc/resolv.conf`, fichier `.nmconnection` | M5 |
| 10 | **Services systemd** | `systemctl start/stop/enable/status/is-enabled`, écrire un fichier `.service`, `multi-user.target` vs `graphical.target`, `daemon-reload` | — |
| 11 | **Scripts bash + iptables** | `#!/bin/bash`, `chmod +x`, exécuter un script, chaînes et politiques iptables, ordre des règles, `lo` et `ESTABLISHED`, lier le script à un service (étape 10) | M11 |
| 12 | **NFS** | `dnf install nfs-utils`, `/etc/exports` (hôte, réseau, `rw`, `all_squash`, `anonuid`/`anongid` via `id`), `exportfs -ra/-v`, `systemctl enable --now nfs-server` | M6 |
| 13 | **Révision mélangée** | 10 missions tirées au hasard parmi toutes les étapes, ordre mélangé, sans indice → valide la roadmap et débloque l'examen sans assistance | toutes |

## Les deux modes d'examen

### Examen AVEC assistance (pour apprendre en conditions d'examen)

- Énoncé complet d'examen (GR1, GR2 ou aléatoire), chrono affiché mais **non bloquant**.
- `indice <n>` disponible (3 niveaux : notion → commande → syntaxe complète).
- `verifier <n>` disponible à tout moment : dit si la question est juste et **ce qui manque**.
- Message d'aide automatique quand je fais une erreur typique (ex. `lvextend` sans `-r`, alias sans `source`, `quotacheck` avant le remount, confusion `-E`/`-M`, droits « autres » pas à 0).
- Après 3 vérifications ratées sur une question : proposer d'afficher la solution commentée.
- Commande `pourquoi <n>` : explique la logique de la question (à quoi ça sert dans la vraie vie).
- Note finale /20 avec pénalité légère par indice ou solution utilisée, et renvoi vers l'étape de roadmap à revoir pour chaque question ratée.

### Examen SANS assistance (conditions réelles)

- Chrono **2 h strict** : à 0, la session se ferme et passe à la correction.
- **Aucune** aide : `indice`, `verifier`, `pourquoi`, `aide` désactivés. Seules restent `enonce`, `temps`, `corriger` (rendre la copie) et `quitter`.
- Pas de messages d'aide automatiques : les erreurs sont celles qu'afficherait un vrai Linux, rien de plus.
- `reboot` possible mais avec les vraies conséquences (fstab cassé = machine en mode urgence = questions concernées perdues).
- À la fin : **simulation de l'oral** (le prof me demande de prouver 4-5 réponses : je dois taper la bonne commande de vérification), puis note /20 détaillée, temps passé par question, solutions commentées, et liste des notions faibles → étapes de roadmap conseillées.
- Historique de toutes mes notes d'examen dans `progression`, pour voir si je m'améliore.

## Autres modes

- **Entraînement libre par mission** : je choisis une mission précise, valeurs aléatoires, indices disponibles.
- **Mode oral seul** : série de questions du prof (« Comment prouves-tu que le quota est actif ? », « Que fait all_squash ? », « Pourquoi -r dans lvextend ? »…), réponse par commande ou mot-clé, correction par mots-clés.

## Commandes spéciales du simulateur (hors Linux)

- `enonce` : réaffiche l'énoncé de l'examen, de la mission ou de l'exercice.
- `indice <n>` : indice progressif pour la question n (1er indice = quelle notion, 2e = quelle commande, 3e = la syntaxe complète). Les indices utilisés sont comptés dans la note. *(désactivé en examen sans assistance)*
- `verifier <n>` : corrige une seule question et explique ce qui manque. *(désactivé en examen sans assistance)*
- `pourquoi <n>` : explique la logique de la question. *(désactivé en examen sans assistance)*
- `lecon` : réaffiche la leçon de l'étape en cours (roadmap).
- `erreurs` : carnet de mes erreurs passées avec la bonne réponse.
- `progression` : tableau de bord.
- `corriger` : rend la copie, affiche la note /20 et, pour chaque question ratée, la solution et l'explication.
- `temps`, `aide`, `reset`, `menu`, `quitter`.

## Commandes Linux à simuler (avec la syntaxe et les options réelles)

Le simulateur doit accepter la **vraie syntaxe**, avec les options utiles ci-dessous, et répondre comme Linux (sortie réaliste, mêmes messages d'erreur en substance). Toute commande inconnue → `bash: xxx: command not found` + suggestion si une commande proche existe.

**Navigation / fichiers** : `ls` (`-l`, `-a`, `-d`, `-la`), `cd`, `pwd`, `cat`, `touch`, `mkdir` (`-p`), `rm` (`-r`, `-f`), `cp`, `mv`, `echo` (avec `>` et `>>`), `tail -n`, `head -n`, `grep`, `find` (au moins `-perm -4000`, `-name`, `-user`), `clear`, `history`.

**Éditeur** : `nano` et `vi`/`vim` → ouvrir un **mini-éditeur simplifié en ligne** (affiche le fichier numéroté, permet d'ajouter une ligne, remplacer la ligne N, supprimer la ligne N, enregistrer et quitter). Ça suffit, pas besoin de recoder nano.

**Utilisateurs** : `useradd` (`-e`, `-m`, `-g`, `-G`), `passwd` (demande le mot de passe 2 fois, masqué avec `getpass`), `chage` (`-E`, `-M`, `-l`), `usermod -aG`, `groupadd`, `gpasswd -M` / `-a`, `id`, `su -`, `whoami`, `userdel`. Le home est créé en copiant `/etc/skel`. `/etc/passwd`, `/etc/group`, `/etc/shadow` doivent exister et être lisibles avec `cat`.

**Droits** : `chmod` (octal, symbolique `u+x`, `o-rwx`, et `1777` / `+t`), `chown` (`user:group`), `chgrp`. `ls -l` doit afficher les bons droits, y compris le `t` du sticky bit et le `s` du SUID.

**Réseau** : `nmcli con show`, `nmcli con mod <iface> ipv4.method manual ipv4.addresses ... ipv4.gateway ... ipv4.dns "..."`, `nmcli con up <iface>`, `ip a`, `ip route`, `cat /etc/resolv.conf`. Interface simulée : `ens160`. Le fichier `/etc/NetworkManager/system-connections/ens160.nmconnection` doit se mettre à jour.

**NFS** : `dnf install nfs-utils` (simulé, sinon `exportfs` « command not found »), `/etc/exports` éditable, `exportfs -ra`, `exportfs -v`, `systemctl enable --now nfs-server`, `showmount -e`.

**Alias** : `alias`, `source ~/.bashrc` / `. ~/.bashrc` ; un alias défini dans `.bashrc` ne marche qu'après `source` (comme en vrai).

**Cron** : `crontab -e` (ouvre le mini-éditeur), `crontab -l`, `crontab -r`. Vérifier la syntaxe des 5 champs et refuser une ligne invalide avec un message clair. Commandes `free -m`, `top -bn1`, `vmstat` doivent afficher une sortie plausible.

**Quotas (ext4)** : `/etc/fstab` éditable, `mount -o remount /home`, `mount` (affiche les options de montage), `quotacheck -cum /home`, `quotaon /home`, `setquota -u user bs bh is ih /home`, `edquota -u user` (via mini-éditeur), `repquota /home`, `quota -u user`. L'ordre compte : `quotacheck` échoue si `usrquota` n'est pas dans fstab **et** remonté.

**LVM / disques** : `lsblk`, `df -h`, `fdisk /dev/sda` **interactif** (n, p, numéro, premier secteur, `+1G`, `t`, `8e`, `p`, `w`, `q`), `partprobe`, `pvcreate`, `pvs`, `vgs`, `lvs`, `vgextend`, `lvextend` (`-L +1G`, `-r`), `xfs_growfs`, `resize2fs`. Disque simulé : `/dev/sda` 30 Go avec `sda1` (/boot), `sda2` (PV du VG `almalinux` : LV `root`, `swap`, `home`) et de l'espace libre. Sans `-r` (ou sans `resize2fs`/`xfs_growfs`), `df -h` ne doit **pas** montrer l'agrandissement : c'est un piège classique à reproduire.

**iptables / systemd** : `iptables -F`, `-P`, `-A INPUT ... -p tcp --dport N -j ACCEPT`, `-m state --state ESTABLISHED,RELATED`, `-L -n`. `chmod +x`, exécution d'un script `./script.sh` ou `bash script.sh` (interpréter ligne par ligne les commandes connues). Fichiers `.service` dans `/etc/systemd/system/`, `systemctl daemon-reload`, `enable`, `disable`, `start`, `status`, `is-enabled`. Le `status` doit refléter le contenu du fichier service (ExecStart, WantedBy).

**Divers** : `dnf install` (simulé), `reboot` → avertissement « l'énoncé déconseille de redémarrer, êtes-vous sûr ? » ; si `/etc/fstab` contient une erreur, simuler un démarrage en échec (mode urgence) pour me montrer le danger.

## Correction automatique (le plus important)

Chaque mission a une fonction de vérification qui contrôle **l'état final** du faux système, pas les commandes tapées (il y a plusieurs façons correctes). Exemples :

- M1 : les 4 users existent, ont un mot de passe défini, et lastuser a la bonne date d'expiration (compte **ou** mot de passe selon la variante). Signaler si j'ai confondu `-E` et `-M`.
- M2 : `/users` existe, groupe propriétaire contient exactement user1 et user2, droits groupe corrects, « autres » = 0.
- M4 : sticky bit + écriture pour tous.
- M6 : nfs-utils installé, ligne d'export correcte (hôtes/réseau, `rw`, `all_squash`, `anonuid`/`anongid` = l'UID/GID réel du bon user), `exportfs -ra` fait, service activé.
- M8 : ligne cron valide qui correspond (minutes `*/7`, heures `8-11`, jour et mois du jour courant), redirection `>>` vers le bon fichier, `tail -n 10 <fichier>` dans `/root/.bash_profile` ou `/root/.bashrc`.
- M9 : `usrquota` dans fstab, remonté, quotacheck + quotaon faits, limite hard correcte pour examuser.
- M10 : nouvelle partition de type LVM, PV créé, VG étendu, LV home +1 Go **et** système de fichiers agrandi.
- M11 : script exécutable avec politique DROP + ports 21/22 acceptés, service avec le bon `WantedBy`, `daemon-reload` + `enable` faits.

Note finale /20, avec un retour par question : ✅ juste, ⚠️ partiel (ce qui manque), ❌ faux (solution + explication simple en français). Pénalité légère par indice utilisé.

## Contraintes techniques

- Un seul point d'entrée `simulateur.py`, code organisé en modules dans un dossier `sim/` (ex. `fs.py`, `commands/`, `missions.py`, `grader.py`, `editor.py`).
- Python 3.12 (celui d'AlmaLinux 10), stdlib uniquement : `cmd` ou boucle `input()` + `readline` pour l'historique avec les flèches et l'autocomplétion des commandes avec Tab, `shlex` pour parser, `json` pour la sauvegarde.
- Gérer les pipes simples (`cmd | head -5`, `| grep`) et les redirections `>` / `>>` / `2>/dev/null`.
- Prompt réaliste : `[root@alma ~]# ` (et `$` si je fais `su - user1`), répertoire courant affiché.
- Messages, énoncés, indices et corrections **en français**.
- Fournir un `README.md` court : comment lancer, liste des commandes spéciales.
- Écrire des **tests** (`python3 -m unittest`) qui jouent la solution complète de GR1 et de GR2 et vérifient que la note est 20/20, plus quelques tests de pièges (lvextend sans `-r`, alias sans `source`, quotacheck avant remount), et qui vérifient que chaque exercice de la roadmap est réussissable avec sa solution.
- Vérifier que les commandes `indice`, `verifier` et `pourquoi` sont bien refusées en examen sans assistance.

## Ordre de travail suggéré pour Claude Code

1. Faux système de fichiers + droits + utilisateurs + parseur de commandes + prompt + mini-éditeur.
2. Moteur de la roadmap (leçon → démo → exercices guidés → exercice libre → quiz → validation, verrouillage, révision espacée, carnet d'erreurs) avec les étapes 0 à 4 → tester.
3. Étapes 5 à 7 (cron, fstab, quotas).
4. Étapes 8 à 12 (LVM/fdisk interactif, réseau, systemd, iptables, NFS) + missions GR2 (SUID, /boot ro).
5. Examens GR1/GR2/aléatoire en mode **avec assistance**, puis **sans assistance** (chrono strict, oral simulé).
6. Étape 13, mode oral seul, progression, sauvegarde, tests, README.

Le contenu pédagogique (leçons, exercices, quiz, indices, explications) doit être stocké dans des fichiers de données séparés du code (ex. `sim/contenu/etape_05_cron.json` ou `.py`) pour que je puisse corriger ou ajouter des exercices facilement.

Montre-moi chaque étape fonctionnelle avant de passer à la suivante.
