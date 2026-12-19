from ._aide import tape, vu, contenu, dossier, ok_si


def _installed(m, ex):
    return ok_si("nfs-utils" in m.packages, "nfs-utils n'est pas installé (dnf install nfs-utils)")


def _export(m, ex):
    from ..commands.systeme import parse_exports
    e, err, w = parse_exports(m)
    u = m.user("marc")
    good = [x for x in e if x["path"] == "/data" and x["client"] == "srv1" and "rw" in x["opts"] and "all_squash" in x["opts"]
            and "anonuid=%d" % u["uid"] in x["opts"] and "anongid=%d" % u["gid"] in x["opts"]]
    if not good:
        return "il faut dans /etc/exports : /data srv1(rw,all_squash,anonuid=%d,anongid=%d) — l'UID/GID de marc se trouve avec id marc" % (u["uid"], u["gid"])
    return ok_si(any(x["path"] == "/data" for x in m.nfs["exported"]), "la ligne est écrite mais pas appliquée : exportfs -ra")


def _service(m, ex):
    return ok_si("multi-user.target" in m.unit_enabled_targets("nfs-server.service") and m.systemd["active"].get("nfs-server.service") == "active",
                 "nfs-server doit être démarré ET activé (systemctl enable --now nfs-server)")


SETUP = ["useradd marc", "dnf install -y nfs-utils", "mkdir -p /data"]

ETAPE = {
    "num": 12,
    "titre": "NFS",
    "missions": [6],
    "lecon": [
        """NFS : PARTAGER UN DOSSIER SUR LE RÉSEAU

   SERVEUR (alma)                               CLIENTS
   /partage  ── exporté (NFS) ──────────►  toto : mount alma:/partage /mnt
                                          ivan : mount alma:/partage /mnt

  1. dnf install nfs-utils                 le logiciel serveur (sans lui : exportfs « command not found »)
  2. mkdir /partage                        le dossier à partager
  3. /etc/exports  : QUI a accès et COMMENT (une ligne par dossier)
  4. exportfs -ra                          applique /etc/exports (r = relire, a = tout)
  5. systemctl enable --now nfs-server     démarre le service maintenant ET au boot
  6. exportfs -v                           vérifie (preuve pour l'oral) ;  showmount -e  aussi""",
        """LA LIGNE /etc/exports

  /partage  toto(rw,all_squash,anonuid=1001,anongid=1001)  ivan(rw,all_squash,anonuid=1001,anongid=1001)
  │         │    │  │          │              └── GID utilisé pour les fichiers des clients
  │         │    │  │          └── UID utilisé (celui de user1 → id user1)
  │         │    │  └── all_squash : TOUS les utilisateurs distants sont « écrasés » en anonyme
  │         │    └── rw : lecture/écriture
  │         └── hôte autorisé (nom), ou réseau : 192.168.0.0/24(rw,...)
  └── dossier partagé

  ⚠️ PAS D'ESPACE entre l'hôte et la parenthèse !
     « toto (rw) » = toto en lecture seule + TOUT LE MONDE en rw  → faille de sécurité.
  ⚠️ anonuid/anongid = des NOMBRES (id user1 → uid=1001(user1) gid=1001(user1))
  Conseil : chown user1:user1 /partage pour que l'utilisateur écrasé puisse écrire.""",
    ],
    "demo": [
        {"cmd": "exportfs -v", "avant": "Avant installation...", "apres": "command not found : il faut le paquet nfs-utils."},
        {"cmd": "dnf install -y nfs-utils", "avant": "On installe (-y : sans demander confirmation).", "apres": ""},
        {"cmd": "id etudiant", "avant": "Récupérer UID et GID d'un utilisateur pour anonuid/anongid.", "apres": "uid=1000 gid=1000."},
        {"cmd": "cat /etc/exports", "avant": "Le fichier des partages (vide au départ).", "apres": ""},
    ],
    "exercices": [
        {"consigne": "Installe le paquet du serveur NFS.", "indices": ["dnf install ...", "dnf install -y nfs-utils"],
         "solution": ["dnf install -y nfs-utils"], "check": _installed, "explication": ""},
        {"consigne": "Partage /data (existe déjà) à l'hôte srv1 en lecture/écriture, tous les fichiers distants appartenant à marc. Applique.",
         "indices": ["id marc pour connaître UID/GID ; une ligne dans /etc/exports ; exportfs -ra",
                     "echo '/data srv1(rw,all_squash,anonuid=<UID>,anongid=<GID>)' >> /etc/exports ; exportfs -ra"],
         "setup": SETUP, "solution": [lambda m: "echo '/data srv1(rw,all_squash,anonuid=%d,anongid=%d)' >> /etc/exports" % (m.user("marc")["uid"], m.user("marc")["gid"]), "exportfs -ra"],
         "check": _export, "explication": "all_squash + anonuid/anongid : tous les fichiers créés à distance appartiennent à marc."},
        {"consigne": "Démarre le serveur NFS et fais-le démarrer à chaque boot, en une commande. Vérifie avec showmount -e.",
         "indices": ["systemctl enable avec une option.", "systemctl enable --now nfs-server ; showmount -e"],
         "setup": SETUP, "solution": ["systemctl enable --now nfs-server", "showmount -e"], "check": _service, "explication": "--now = enable + start."},
    ],
    "libre": {"missions": [6]},
    "quiz": [
        {"q": "Que fait all_squash ?", "ok": [[r"tous|tout|chaque"], [r"anonym|anonuid|nobody|un seul|m[eê]me utilisateur|[ée]cras"]],
         "reponse": "tous les utilisateurs distants sont transformés en l'utilisateur anonyme (anonuid/anongid)", "explication": ""},
        {"q": "Quelle commande applique les modifications de /etc/exports ?", "ok": [[r"exportfs\s+-\w*r"]], "reponse": "exportfs -ra", "explication": ""},
        {"q": "Quel paquet faut-il installer pour NFS ?", "ok": [[r"nfs-utils"]], "reponse": "nfs-utils", "explication": ""},
        {"q": "Quelle commande donne l'UID à mettre dans anonuid ?", "ok": [[r"^id\b|\bid\s"]], "reponse": "id user1", "explication": ""},
        {"q": "Comment prouves-tu que le partage est actif ?", "ok": [[r"exportfs\s+-v|showmount\s+-e"]], "reponse": "exportfs -v (ou showmount -e)", "explication": ""},
    ],
    "revoir": "la ligne /etc/exports (hôte(rw,all_squash,anonuid=,anongid=) sans espace), exportfs -ra et systemctl enable --now nfs-server.",
}
