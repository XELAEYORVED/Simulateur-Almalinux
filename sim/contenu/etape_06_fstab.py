from ._aide import tape, vu, dossier, contenu, ok_si


def _fstab_line(m, mp):
    from ..commands.stockage import fstab_for
    return fstab_for(m, mp)


def _ex_mount_data(m, ex):
    e = _fstab_line(m, "/mnt/data")
    if not e:
        return "pas de ligne pour /mnt/data dans /etc/fstab"
    return ok_si("noexec" in e["opts"] and m.mounts.get("/home") is not None,
                 "la ligne /mnt/data doit avoir l'option noexec")


def _ex_remount_home_ro(m, ex):
    info = m.mounts.get("/home")
    return ok_si(info and "ro" in info["opts"], "/home n'est pas remonté en lecture seule (mount -o remount,ro /home)")


ETAPE = {
    "num": 6,
    "titre": "/etc/fstab et montage",
    "missions": [13],
    "lecon": [
        """/etc/fstab : CE QUI EST MONTÉ AU DÉMARRAGE (une ligne = un système de fichiers, 6 colonnes)

 /dev/mapper/almalinux-home   /home   ext4   defaults,usrquota   1   2
 │                            │       │      │                   │   └ ordre de vérification (fsck)
 │                            │       │      │                   └ dump (sauvegarde, 0/1)
 │                            │       │      └ OPTIONS (séparées par des virgules, SANS espace)
 │                            │       └ type de système de fichiers (xfs, ext4, swap)
 │                            └ point de montage (le dossier)
 └ périphérique (ou UUID=...)

 Options utiles : defaults (rw + réglages standard)   ro (lecture seule)   rw
                  usrquota (quotas utilisateurs)       noexec (interdit d'exécuter)""",
        """APPLIQUER SANS REDÉMARRER

  mount                          liste ce qui est monté et avec quelles options
  mount | grep home              seulement /home   →  ... on /home type ext4 (rw,relatime,usrquota)
  mount -o remount /home         remonte /home en relisant ses options dans /etc/fstab
  mount -o remount,ro /boot      remonte /boot en lecture seule (immédiat)
  mount -a                       monte tout ce qui est dans fstab → TESTE le fichier !

  ⚠️ DANGER : une erreur dans /etc/fstab (faute de frappe dans une option, colonne manquante,
  périphérique inexistant) = au prochain redémarrage la machine s'arrête en MODE URGENCE.
  À l'examen : toujours vérifier avec  mount -a  (ou mount -o remount)  AVANT tout reboot.
  Réparer en mode urgence :  mount -o remount,rw /  →  nano /etc/fstab  →  reboot""",
    ],
    "demo": [
        {"cmd": "cat /etc/fstab", "avant": "Le fichier fstab de la machine.", "apres": "Repère les 6 colonnes sur la ligne /home."},
        {"cmd": "mount | grep boot", "avant": "Comment /boot est monté MAINTENANT.", "apres": "(rw,...) = lecture-écriture."},
        {"cmd": "mount -o remount,ro /boot", "avant": "On remonte /boot en lecture seule (sans toucher à fstab).", "apres": ""},
        {"cmd": "touch /boot/test", "avant": "Essayons d'écrire dedans.", "apres": "Read-only file system : c'est bien en lecture seule."},
        {"cmd": "mount -o remount,rw /boot", "avant": "On remet en lecture-écriture (sans fstab, ce n'était pas permanent).", "apres": ""},
    ],
    "exercices": [
        {"consigne": "Affiche uniquement la ligne de montage ACTUELLE de /home (avec ses options).",
         "indices": ["mount liste tout ; filtre avec grep.", "mount | grep home"], "solution": ["mount | grep home"],
         "check": lambda m, ex: ok_si(vu(ex, "on /home type"), "utilise mount | grep home"),
         "explication": "mount montre l'état réel ; /etc/fstab ne montre que ce qui est prévu au démarrage."},
        {"consigne": "Remonte /home en lecture seule, immédiatement, sans modifier /etc/fstab.",
         "indices": ["mount avec l'option remount.", "mount -o remount,ro /home"], "solution": ["mount -o remount,ro /home"],
         "check": _ex_remount_home_ro, "explication": "remount applique des options sans démonter."},
        {"consigne": "Ajoute à /etc/fstab la ligne :  /dev/sda1 /mnt/data xfs defaults,noexec 0 0  — PUIS VÉRIFIE avec mount -a. Que se passe-t-il ? Corrige le problème (indice : le dossier).",
         "indices": ["mount -a teste fstab : lis l'erreur.", "Le point de montage n'existe pas : mkdir /mnt/data, puis mount -a"],
         "solution": ["echo '/dev/sda1 /mnt/data xfs defaults,noexec 0 0' >> /etc/fstab", "mkdir /mnt/data", "mount -a"],
         "check": lambda m, ex: ok_si(_fstab_line(m, "/mnt/data") and dossier(m, "/mnt/data") and tape(ex, r"mount\s+-a"),
                                      "la ligne doit être dans fstab, /mnt/data doit exister, et mount -a doit avoir été lancé"),
         "explication": "mount -a détecte les erreurs AVANT le redémarrage : c'est le réflexe de sécurité."},
    ],
    "libre": {"missions": [13]},
    "quiz": [
        {"q": "Combien de colonnes a une ligne de /etc/fstab ?", "ok": [[r"\b6\b|six"]], "reponse": "6", "explication": "périphérique, point de montage, type, options, dump, pass"},
        {"q": "Quelle option rend un montage en lecture seule ?", "ok": [[r"^ro$|\bro\b"]], "reponse": "ro", "explication": ""},
        {"q": "Quelle commande applique les nouvelles options de /home sans redémarrer ?", "ok": [[r"mount\s+-o\s+remount"]], "reponse": "mount -o remount /home", "explication": ""},
        {"q": "Que risque-t-on avec une erreur dans /etc/fstab ?", "ok": [[r"urgence|emergency|d[ée]marr|boot|plant"]],
         "reponse": "la machine ne démarre plus normalement (mode urgence)", "explication": "Toujours tester avec mount -a."},
        {"q": "Comment prouves-tu que /boot est en lecture seule ?", "ok": [[r"\bmount\b|findmnt"]], "reponse": "mount | grep boot (on voit ro)", "explication": ""},
    ],
    "revoir": "les 6 colonnes de fstab, mount -o remount et le réflexe mount -a avant tout reboot.",
}
