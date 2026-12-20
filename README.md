<div align="center">

# 🐧 Simulateur AlmaLinux

**Un faux terminal AlmaLinux 10 pour apprendre et passer l'examen de labo, sans machine virtuelle.**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white)
![Dépendances](https://img.shields.io/badge/dépendances-aucune-brightgreen)
![AlmaLinux](https://img.shields.io/badge/AlmaLinux-10-0F4266?logo=almalinux&logoColor=white)
![Plateformes](https://img.shields.io/badge/macOS%20·%20Linux%20·%20Windows-lightgrey)

```bash
python3 simulateur.py
```

</div>

---

## ✨ En un coup d'œil

<table>
<tr>
<td align="center" width="25%">🖥️<br><b>Vrai terminal</b><br><sub>prompt, Tab, historique,<br>150+ commandes</sub></td>
<td align="center" width="25%">🗺️<br><b>Roadmap</b><br><sub>14 étapes, de zéro<br>à l'examen</sub></td>
<td align="center" width="25%">📝<br><b>Examens blancs</b><br><sub>13 missions, note /20,<br>chrono 2 h</sub></td>
<td align="center" width="25%">🎓<br><b>Oral simulé</b><br><sub>le prof demande<br>des preuves</sub></td>
</tr>
<tr>
<td align="center">🔍<br><b>Correction expliquée</b><br><sub>ce qui manque<br>et pourquoi</sub></td>
<td align="center">🪤<br><b>Pièges réels</b><br><sub>fstab cassé, lvextend<br>sans -r…</sub></td>
<td align="center">📈<br><b>Progression</b><br><sub>notes, tendance,<br>notions faibles</sub></td>
<td align="center">💾<br><b>Sauvegarde auto</b><br><sub>après chaque<br>commande</sub></td>
</tr>
</table>

---

## 🏠 Menu principal

```
   Roadmap : ███░░░░░░░░░░░ 3/14 étapes   │   Dernière note : 14.50/20   │   Erreurs notées : 12

┌─ MENU PRINCIPAL ─────────────────────────────────────────────────────
  1  Roadmap d'apprentissage        les notions une par une, de zéro
  2  Examen AVEC assistance         indices, vérification, chrono souple
  3  Examen SANS assistance         conditions réelles : 2 h, oral, /20
  4  Entraînement par mission       une mission précise, valeurs aléatoires
  5  Mode oral                      les questions du prof
  6  Progression                    tableau de bord, notions faibles
  7  Reprendre la session
  8  Carnet d'erreurs
└──────────────────────────────────────────────────────────────────────
menu> _
```

## 🗺️ Roadmap

```
  ✅  0. Survie dans le terminal
  ✅  1. Utilisateurs                     → M1
  ▶   2. Groupes et droits                → M2
  🔒  3. Droits spéciaux et /etc/skel     → M3, M4, M12
  🔒  4. Fichiers du shell et alias       → M7
  ...
```

Chaque étape suit le même parcours :

```mermaid
flowchart LR
    A[🔁 Révision] --> B[📖 Leçon] --> C[👀 Démo] --> D[🧩 Exercices guidés] --> E[🎯 Exercice libre] --> F[❓ Quiz] --> G{≥ 80 % ?}
    G -- oui --> H[✅ Étape validée]
    G -- non --> I[📌 À revoir]
```

<details>
<summary><b>Les 14 étapes</b></summary>

| # | Thème | # | Thème |
|:-:|---|:-:|---|
| 0 | Survie dans le terminal | 7 | Quotas |
| 1 | Utilisateurs | 8 | Disques et LVM |
| 2 | Groupes et droits | 9 | Réseau (`nmcli`) |
| 3 | Droits spéciaux | 10 | Services systemd |
| 4 | Alias et `~/.bashrc` | 11 | Scripts et iptables |
| 5 | Cron | 12 | NFS |
| 6 | fstab et montage | 13 | Révision mélangée |

</details>

## 🖥️ Terminal d'examen

```
AlmaLinux 10.0 (Purple Lion)
alma login: root

[root@alma ~]# useradd user1
[root@alma ~]# verifier 1
❌ Question 1 — Utilisateurs et expiration : 0 %
   ✗ utilisateur(s) manquant(s) : user2, examuser, lastuser
   ✗ le COMPTE de lastuser n'expire pas demain (chage -E …)
[root@alma ~]# indice 1
💡 Indice 1/3 : création d'utilisateurs (étape 1) et expiration du COMPTE.
[root@alma ~]# lss
-bash: lss: command not found   (vouliez-vous dire « less » ?)
```

| ⌨️ Raccourcis | 🔧 Shell | 🧰 Commandes du simulateur |
|---|---|---|
| `Tab` complétion<br>`↑ ↓` historique<br>`Ctrl-C` / `Ctrl-D` | pipes `\|`, `>` `>>` `2>`<br>`&&` `;` `$(…)` `{1..5}` `*`<br>`su - user`, scripts | `indice n` · `verifier n` · `pourquoi n`<br>`enonce` · `temps` · `corriger`<br>`erreurs` · `progression` · `menu` |

## ✏️ Éditeur (nano / vi / crontab -e)

```
── nano /etc/fstab ──
  1 │ UUID=… /        xfs   defaults   0 0
  2 │ UUID=… /boot    xfs   defaults   0 0
  3 │ /dev/mapper/almalinux-home /home ext4 defaults 1 2
édition> r 3 /dev/mapper/almalinux-home /home ext4 defaults,usrquota 1 2
édition> wq
```

`a` ajouter · `i n` insérer · `r n` remplacer · `d n` supprimer · `wq` enregistrer · `q!` annuler

## 📋 Correction

```
╔══════════════════════════════════════════════════════╗
║ CORRECTION — note : 14.55 / 20                       ║
╚══════════════════════════════════════════════════════╝
✅  Q1  — Utilisateurs et expiration      [1.82 / 1.82]
⚠️  Q10 — Agrandir /home de 1 Go (LVM)    [0.91 / 1.82]
     ✓ le volume logique fait bien 1 Go de plus
     ✗ le système de fichiers n'a pas été agrandi
       lvextend -r -L +1G /dev/almalinux/home
     → À revoir : étape 8
```

## 🎓 Oral

```
🎓 Prof (question 4) : Montre-moi le sticky bit sur /exam.
[root@alma ~]# ls -ld /exam
drwxrwxrwt. 2 root root 4096 Dec 19 21:10 /exam
   ✅ Le prof hoche la tête : c'est la bonne preuve.
```

## 📈 Progression

```
   0. Survie dans le terminal   ✅  ██████████ 100 %
   1. Utilisateurs              ✅  █████████·  90 %
   2. Groupes et droits         ▶   █████·····  50 %

  assist GR1  12.40/20 ▇▇▇▇▇▇▇▇▇▇▇▇
  sans   GR2  14.55/20 ▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇     Tendance : +2.15 ↑

  Notions faibles : étape 8 Disques et LVM  ■■■■■ 5
```

---

## ⚖️ Avec ou sans assistance

| | 🟢 Avec assistance | 🔴 Sans assistance |
|---|:-:|:-:|
| Indices, `verifier`, `pourquoi` | ✅ | ❌ |
| Suggestions de commandes | ✅ | ❌ |
| Chrono | souple | **2 h strict** |
| Oral à la fin | ❌ | ✅ |
| Temps par question dans la correction | ❌ | ✅ |

<div align="center">
<sub>Tout se passe en mémoire : ta vraie machine n'est jamais modifiée. · <code>--no-color</code> pour désactiver les couleurs</sub>
</div>
