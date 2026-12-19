from ._aide import tape, vu, existe, ok_si

QUOTA_READY = ["useradd paul", "sed -i 's|/home                   ext4    defaults|/home                   ext4    defaults,usrquota|' /etc/fstab"]


def _fstab_ok(m, ex):
    from ..commands.stockage import fstab_for
    e = fstab_for(m, "/home")
    return ok_si(e and "usrquota" in e["opts"], "la ligne /home de /etc/fstab doit contenir defaults,usrquota")


def _remount_ok(m, ex):
    info = m.mounts.get("/home")
    return ok_si(info and "usrquota" in info["opts"], "/home n'est pas remonté avec usrquota (mount -o remount /home)")


def _qon(m, ex):
    if not existe(m, "/home/aquota.user"):
        return "pas de /home/aquota.user : quotacheck -cum /home"
    return ok_si(m.quota.get("/home", {}).get("on"), "quotas pas activés : quotaon /home")


def _lim(m, ex):
    u = m.user("paul")
    lim = m.quota.get("/home", {}).get("limits", {}).get(str(u["uid"])) if u else None
    return ok_si(lim and lim[1] == 102400, "la limite HARD de blocs de paul doit être 102400 (100 Mo × 1024) ; trouvé : %s" % (lim,))


def _lim_inodes(m, ex):
    u = m.user("paul")
    lim = m.quota.get("/home", {}).get("limits", {}).get(str(u["uid"])) if u else None
    return ok_si(lim and lim[3] == 20, "la limite HARD d'inodes (fichiers) de paul doit être 20 ; trouvé : %s" % (lim,))


ETAPE = {
    "num": 7,
    "titre": "Quotas",
    "missions": [9],
    "lecon": [
        """QUOTAS : LIMITER L'ESPACE OU LE NOMBRE DE FICHIERS PAR UTILISATEUR

  Deux choses limitables :
    BLOCS  = l'espace disque   (ici 1 bloc = 1 Ko → 200 Mo = 200 × 1024 = 204800 blocs)
    INODES = le nombre de fichiers (1 fichier ou dossier = 1 inode)
  Deux niveaux :
    SOFT = limite douce : dépassable pendant 7 jours (avertissement)
    HARD = limite STRICTE : impossible de la dépasser (c'est celle que l'examen demande)

  L'ENCHAÎNEMENT — L'ORDRE EST OBLIGATOIRE :
   1. /etc/fstab   : ajouter usrquota aux options de /home  (defaults,usrquota)
   2. mount -o remount /home     → /home est remonté avec usrquota (vérifier : mount | grep home)
   3. quotacheck -cum /home      → crée le fichier /home/aquota.user
         c = créer   u = utilisateurs   m = ne pas remonter en lecture seule
   4. quotaon /home              → active les quotas
   5. setquota ...               → fixe la limite
   6. repquota /home             → vérifie (preuve pour l'oral)""",
        """FIXER UNE LIMITE

  setquota -u examuser   0     204800    0     0      /home
           │  │          │     │         │     │      └ système de fichiers
           │  │          │     │         │     └ inodes HARD (0 = illimité)
           │  │          │     │         └ inodes SOFT
           │  │          │     └ blocs HARD
           │  │          └ blocs SOFT
           │  └ utilisateur
           └ -u = quota utilisateur

   50 fichiers max   →  setquota -u examuser 0 0 0 50 /home
   200 Mo max        →  setquota -u examuser 0 204800 0 0 /home

  Autre méthode : edquota -u examuser  (ouvre l'éditeur ; modifier les colonnes soft/hard)

  ERREURS TYPIQUES :
   quotacheck AVANT le remount → « Cannot find filesystem to check... »
   200 au lieu de 204800 → limite de 200 Ko !""",
    ],
    "demo": [
        {"cmd": "mount | grep home", "avant": "Avant : pas d'option de quota.", "apres": "(rw,relatime) : pas de usrquota."},
        {"cmd": "quotacheck -cum /home", "avant": "Essayons quotacheck trop tôt...", "apres": "Erreur : /home n'est pas monté avec usrquota. L'ordre compte !"},
        {"cmd": "grep home /etc/fstab", "avant": "Voici la ligne à modifier (on ajoutera ,usrquota après defaults).", "apres": ""},
    ],
    "exercices": [
        {"consigne": "Ajoute l'option usrquota à la ligne /home de /etc/fstab.",
         "indices": ["nano /etc/fstab, puis r <numéro> <ligne complète> pour remplacer la ligne /home.",
                     "La ligne devient : /dev/mapper/almalinux-home /home ext4 defaults,usrquota 1 2"],
         "solution": [("nano /etc/fstab", ["r 14 /dev/mapper/almalinux-home /home ext4 defaults,usrquota 1 2", "wq"])],
         "check": _fstab_ok, "explication": "Les options sont séparées par une virgule, sans espace."},
        {"consigne": "Applique cette option à /home SANS redémarrer, puis vérifie.",
         "indices": ["mount -o remount", "mount -o remount /home ; mount | grep home"], "setup": QUOTA_READY,
         "solution": ["mount -o remount /home", "mount | grep home"], "check": _remount_ok, "explication": ""},
        {"consigne": "Crée le fichier de quotas et active les quotas sur /home.",
         "indices": ["quotacheck puis quotaon.", "quotacheck -cum /home ; quotaon /home"],
         "setup": QUOTA_READY + ["mount -o remount /home"], "solution": ["quotacheck -cum /home", "quotaon /home"], "check": _qon,
         "explication": "quotacheck crée aquota.user ; quotaon l'active."},
        {"consigne": "Limite paul à 100 Mo (limite stricte, 1 bloc = 1 Ko).",
         "indices": ["100 Mo × 1024 = ? blocs, dans la colonne blocs HARD.", "setquota -u paul 0 102400 0 0 /home"],
         "setup": QUOTA_READY + ["mount -o remount /home", "quotacheck -cum /home", "quotaon /home"],
         "solution": ["setquota -u paul 0 102400 0 0 /home"], "check": _lim, "explication": "100 × 1024 = 102400."},
        {"consigne": "Limite maintenant paul à 20 fichiers maximum (limite stricte), sans limite d'espace, puis affiche le rapport.",
         "indices": ["Les fichiers = inodes = 4e nombre.", "setquota -u paul 0 0 0 20 /home ; repquota /home"],
         "setup": QUOTA_READY + ["mount -o remount /home", "quotacheck -cum /home", "quotaon /home"],
         "solution": ["setquota -u paul 0 0 0 20 /home", "repquota /home"], "check": _lim_inodes, "explication": ""},
    ],
    "libre": {"missions": [9]},
    "quiz": [
        {"q": "Quelle option ajoute-t-on dans /etc/fstab pour les quotas utilisateurs ?", "ok": [[r"usrquota"]], "reponse": "usrquota", "explication": ""},
        {"q": "Combien de blocs de 1 Ko pour 200 Mo ?", "ok": [[r"204\s?800"]], "reponse": "204800", "explication": "200 × 1024"},
        {"q": "Différence entre limite soft et hard ?", "ok": [[r"hard|dure|strict"], [r"soft|douce|grace|gr[aâ]ce|temporaire|avert|d[ée]pass"]],
         "reponse": "soft : dépassable temporairement (grâce) ; hard : infranchissable", "explication": ""},
        {"q": "Que fait quotacheck -cum /home ?", "ok": [[r"cr[ée]|fichier|aquota|compt|analys"]], "reponse": "crée le fichier aquota.user (c=créer, u=users, m=sans remonter)", "explication": ""},
        {"q": "Comment prouves-tu que le quota est actif ?", "ok": [[r"repquota|quotaon\s+-p|quota\s"]], "reponse": "repquota /home", "explication": ""},
    ],
    "revoir": "l'ordre fstab → remount → quotacheck -cum → quotaon → setquota, et la conversion Mo → blocs (× 1024).",
}
