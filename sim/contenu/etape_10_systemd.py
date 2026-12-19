import random

from ._aide import tape, vu, contenu, ok_si
from .. import checks as C

UNIT = ["[Unit]", "Description=Sauvegarde au demarrage", "", "[Service]", "Type=oneshot",
        "ExecStart=/usr/local/bin/sauvegarde.sh", "", "[Install]", "WantedBy=multi-user.target"]
SETUP_SCRIPT = ["echo '#!/bin/bash' > /usr/local/bin/sauvegarde.sh", "echo 'date >> /tmp/sauvegarde.log' >> /usr/local/bin/sauvegarde.sh",
                "chmod +x /usr/local/bin/sauvegarde.sh"]


def _unit_ok(m, ex):
    info = C.service_info(m, "sauvegarde.service")
    if not info["content"]:
        return "/etc/systemd/system/sauvegarde.service n'existe pas"
    if info["script"] != "/usr/local/bin/sauvegarde.sh":
        return "ExecStart doit valoir /usr/local/bin/sauvegarde.sh"
    return ok_si("multi-user.target" in info["wanted"], "il manque WantedBy=multi-user.target dans [Install]")


def _enabled(m, ex):
    from ..commands.systeme import changed_on_disk
    if "multi-user.target" not in m.unit_enabled_targets("sauvegarde.service"):
        return "le service n'est pas activé (systemctl enable sauvegarde)"
    return ok_si(not changed_on_disk(m, "sauvegarde.service"), "fais systemctl daemon-reload après avoir modifié le fichier")


def _graph(m, ex):
    from ..commands.systeme import changed_on_disk
    info = C.service_info(m, "sauvegarde.service")
    if "graphical.target" not in info["wanted"]:
        return "le fichier doit maintenant contenir WantedBy=graphical.target"
    if changed_on_disk(m, "sauvegarde.service"):
        return "systemd n'a pas relu le fichier : systemctl daemon-reload"
    t = m.unit_enabled_targets("sauvegarde.service")
    return ok_si(t == ["graphical.target"], "le lien doit être dans graphical.target.wants uniquement : systemctl disable puis enable (actuel : %s)" % t)


def gen_libre(rng):
    nom = rng.choice(["nettoyage", "rapport", "inventaire", "monitoring"])
    return {"nom": nom, "script": "/usr/local/bin/%s.sh" % nom,
            "target": rng.choice(["multi-user.target", "graphical.target"])}


def setup_libre(sh, p):
    sh.run_line("echo '#!/bin/bash' > %s" % p["script"], record=False)
    sh.run_line("echo 'uptime >> /tmp/%s.log' >> %s" % (p["nom"], p["script"]), record=False)


def consigne_libre(p):
    return ("Le script %s existe déjà (mais il n'est peut-être pas exécutable). Créez un service systemd « %s » qui "
            "lance ce script au démarrage du système (%s). Il doit être activé." % (p["script"], p["nom"], p["target"]))


def check_libre(m, p, sh=None):
    from ..checks import Result
    from ..commands.systeme import changed_on_disk
    r = Result()
    name = p["nom"] + ".service"
    info = C.service_info(m, name)
    r.add(0.2, bool(info["content"]), "fichier /etc/systemd/system/%s créé" % name, "pas de fichier /etc/systemd/system/%s" % name)
    r.add(0.2, info["script"] == p["script"], "ExecStart=%s" % p["script"], "ExecStart doit lancer %s" % p["script"])
    n = m.fs.get(p["script"])
    r.add(0.15, bool(n and n["m"] & 0o111), "script exécutable", "le script n'est pas exécutable (chmod +x) : le service échouera (203/EXEC)")
    r.add(0.15, p["target"] in info["wanted"], "WantedBy=%s" % p["target"], "WantedBy=%s manquant" % p["target"])
    r.add(0.2, p["target"] in m.unit_enabled_targets(name), "service activé", "service non activé (systemctl enable %s)" % p["nom"])
    r.add(0.1, name in m.systemd["loaded"] and not changed_on_disk(m, name), "daemon-reload fait", "systemctl daemon-reload manquant")
    return r


def solution_libre(m, p):
    unit = ["[Unit]", "Description=%s" % p["nom"], "", "[Service]", "Type=oneshot", "ExecStart=%s" % p["script"], "",
            "[Install]", "WantedBy=%s" % p["target"]]
    return [("chmod +x %s" % p["script"], [], "le script doit être exécutable"),
            ("nano /etc/systemd/system/%s.service" % p["nom"], ["a " + l for l in unit] + ["wq"], "le fichier d'unité"),
            ("systemctl daemon-reload", [], "systemd relit les fichiers"),
            ("systemctl enable %s" % p["nom"], [], "crée le lien dans %s.wants" % p["target"])]


ETAPE = {
    "num": 10,
    "titre": "Services systemd",
    "missions": [],
    "lecon": [
        """SYSTEMD : LE CHEF D'ORCHESTRE DU DÉMARRAGE

  Un SERVICE = un programme géré par systemd (sshd, crond, nfs-server...)
  systemctl start  X    démarre MAINTENANT          systemctl stop X     arrête
  systemctl enable X    démarre AU BOOT (crée un lien) ; enable --now = les deux
  systemctl disable X   ne démarre plus au boot
  systemctl status X    état complet (● active / inactive / failed)
  systemctl is-enabled X   → enabled / disabled   (preuve rapide pour l'oral)

  START ≠ ENABLE :  start = tout de suite (perdu au reboot) ; enable = aux prochains démarrages

  Les CIBLES (targets) = les étapes du démarrage :
     multi-user.target   système complet en mode texte (serveur)
     graphical.target    multi-user + interface graphique (inclut multi-user)""",
        """ÉCRIRE SON PROPRE SERVICE : /etc/systemd/system/nom.service

  [Unit]
  Description=Mon pare-feu             ← texte libre
  After=network.target                 ← démarrer après le réseau

  [Service]
  Type=oneshot                         ← le script s'exécute une fois puis se termine
  ExecStart=/root/firewall.sh          ← CHEMIN ABSOLU du script (qui doit être exécutable)
  RemainAfterExit=yes                  ← reste « active » après la fin du script

  [Install]
  WantedBy=multi-user.target           ← à quelle étape du boot le lancer (enable lit ceci)

  Ensuite :  systemctl daemon-reload   (systemd RELIT les fichiers après chaque modification)
             systemctl enable nom      → Created symlink .../multi-user.target.wants/nom.service""",
    ],
    "demo": [
        {"cmd": "systemctl status sshd", "avant": "L'état d'un service existant.", "apres": "Loaded: ...; enabled → démarre au boot. Active: active (running)."},
        {"cmd": "systemctl is-enabled crond", "avant": "Preuve courte.", "apres": ""},
        {"cmd": "ls /etc/systemd/system/multi-user.target.wants", "avant": "Ce que fait enable : des liens dans ce dossier.", "apres": "Un lien = un service démarré avec multi-user.target."},
        {"cmd": "systemctl get-default", "avant": "La cible de démarrage par défaut.", "apres": "graphical.target : elle inclut multi-user.target."},
    ],
    "exercices": [
        {"consigne": "Le script /usr/local/bin/sauvegarde.sh existe. Crée le service /etc/systemd/system/sauvegarde.service qui le lance (Type=oneshot), lié à multi-user.target.",
         "indices": ["nano /etc/systemd/system/sauvegarde.service, avec les sections [Unit], [Service], [Install].",
                     "[Service] ExecStart=/usr/local/bin/sauvegarde.sh  et  [Install] WantedBy=multi-user.target"],
         "setup": SETUP_SCRIPT, "solution": [("nano /etc/systemd/system/sauvegarde.service", ["a " + l for l in UNIT] + ["wq"])],
         "check": _unit_ok, "explication": "ExecStart = quoi lancer ; WantedBy = quand."},
        {"consigne": "Fais relire les fichiers à systemd, puis active le service au démarrage et vérifie.",
         "indices": ["daemon-reload puis enable.", "systemctl daemon-reload ; systemctl enable sauvegarde ; systemctl is-enabled sauvegarde"],
         "setup": SETUP_SCRIPT + [("nano /etc/systemd/system/sauvegarde.service", ["a " + l for l in UNIT] + ["wq"])],
         "solution": ["systemctl daemon-reload", "systemctl enable sauvegarde", "systemctl is-enabled sauvegarde"],
         "check": _enabled, "explication": "enable lit [Install] et crée le lien."},
        {"consigne": "Change la cible du service : WantedBy=graphical.target. Applique proprement (relecture, et le lien doit passer dans graphical.target.wants).",
         "indices": ["Modifie le fichier, daemon-reload, puis disable et enable (l'ancien lien doit disparaître).",
                     "nano (r 9 WantedBy=graphical.target) ; systemctl daemon-reload ; systemctl disable sauvegarde ; systemctl enable sauvegarde"],
         "setup": SETUP_SCRIPT + [("nano /etc/systemd/system/sauvegarde.service", ["a " + l for l in UNIT] + ["wq"]), "systemctl daemon-reload", "systemctl enable sauvegarde"],
         "solution": ["systemctl disable sauvegarde", ("nano /etc/systemd/system/sauvegarde.service", ["r 9 WantedBy=graphical.target", "wq"]),
                      "systemctl daemon-reload", "systemctl enable sauvegarde"],
         "check": _graph, "explication": "disable supprime l'ancien lien, enable crée le nouveau selon WantedBy."},
    ],
    "libre": {"custom": "service"},
    "quiz": [
        {"q": "Différence entre systemctl start et systemctl enable ?", "ok": [[r"maintenant|tout de suite|imm[ée]diat|start"], [r"boot|d[ée]marrage|red[ée]marr"]],
         "reponse": "start = démarre maintenant ; enable = démarre à chaque boot", "explication": ""},
        {"q": "Quelle commande après avoir modifié un fichier .service ?", "ok": [[r"daemon-reload"]], "reponse": "systemctl daemon-reload", "explication": ""},
        {"q": "Dans quelle section met-on WantedBy= ?", "ok": [[r"install"]], "reponse": "[Install]", "explication": ""},
        {"q": "Différence entre multi-user.target et graphical.target ?", "ok": [[r"graphi|interface|gui|bureau"]],
         "reponse": "graphical = multi-user + l'interface graphique", "explication": ""},
        {"q": "Comment prouves-tu qu'un service démarrera au boot ?", "ok": [[r"is-enabled|status"]], "reponse": "systemctl is-enabled nom", "explication": ""},
    ],
    "revoir": "la structure d'un .service ([Unit]/[Service]/[Install]), daemon-reload, enable, et start ≠ enable.",
}
