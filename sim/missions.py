"""Les 13 missions d'examen : énoncé, correction, indices, solution, preuves orales."""
import datetime
import random
import re

from . import checks as C
from .checks import Result
from .machine import Machine, IFACE

NMFILE = "/etc/NetworkManager/system-connections/%s.nmconnection" % IFACE


# ====================================================================== paramètres
def generate_params(variant="GR1", rng=None, today=None):
    """variant : GR1, GR2 ou ALEA. Retourne le dict de paramètres d'un examen."""
    rng = rng or random.Random()
    today = today or datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)
    v = {}
    if variant in ("GR1", "GR2"):
        for i in range(1, 14):
            v[i] = variant
    else:
        for i in range(1, 14):
            v[i] = rng.choice(["GR1", "GR2"])
    p = {"variant": variant, "v": {str(k): x for k, x in v.items()}, "today": today.isoformat(),
         "tomorrow": tomorrow.isoformat(), "password": "Exam2026!"}
    if variant == "ALEA":
        pool = ["alice", "bob", "carla", "dylan", "emma", "felix", "gina", "hugo", "ines", "jules", "karim", "lea"]
        rng.shuffle(pool)
        p["users"] = {"u1": pool[0], "u2": pool[1], "exam": rng.choice(["examuser", "quotauser", "etu01", "testeur"]),
                      "last": rng.choice(["lastuser", "tempuser", "stagiaire", "invite"])}
        p["dir_users"] = rng.choice(["/users", "/equipe", "/projet", "/direction", "/compta"])
        p["skel_file"] = rng.choice(["roi.txt", "bienvenue.txt", "charte.txt", "regles.txt"])
        p["dir_exam"] = rng.choice(["/exam", "/depot", "/commun", "/drop"])
        x = rng.randint(0, 9)
        y = rng.randint(1, 20)
        p["net"] = {"ip": "192.168.%d.%d/24" % (x, y), "gw": "192.168.%d.254" % x,
                    "dns": ["192.168.%d.%d" % (x, rng.choice([2, 53, 250]))]}
        if v[5] == "GR2":
            p["net"]["gw"] = ""
            p["net"]["dns"] = ["192.168.%d.%d" % (x, y), rng.choice(["8.8.8.8", "1.1.1.1", "9.9.9.9"])]
        p["nfs"] = {"path": rng.choice(["/partage", "/share", "/nfsdata", "/export"]),
                    "clients": rng.choice([["toto", "ivan"], ["pc1", "pc2"], ["web", "db"]]) if v[6] == "GR1"
                    else ["192.168.%d.0/24" % x],
                    "user": "u1" if v[6] == "GR1" else "u2"}
        if v[7] == "GR1":
            p["alias"] = {"name": rng.choice(["hello", "voirfstab", "montages", "fs"]), "target": "fstab"}
        else:
            p["alias"] = {"name": rng.choice(["toto", "reseau", "netconf", "voirip"]), "target": "nm"}
        h1 = rng.choice([7, 8, 9, 13, 14])
        p["cron"] = {"every": rng.choice([5, 7, 10, 12, 15, 20]), "h1": h1, "h2": h1 + rng.choice([3, 4]),
                     "what": "mem" if v[8] == "GR1" else "cpu"}
        p["cron"]["file"] = "/tmp/" + p["cron"]["what"]
        if v[9] == "GR1":
            p["quota"] = {"kind": "inodes", "value": rng.choice([30, 50, 80, 100])}
        else:
            mb = rng.choice([100, 150, 200, 300])
            p["quota"] = {"kind": "blocks", "mb": mb, "value": mb * 1024}
        p["ipt"] = {"ports": rng.choice([[21, 22], [22, 80], [22, 443], [21, 22, 80]]),
                    "target": "multi-user.target" if v[11] == "GR1" else "graphical.target"}
        p["missions"] = list(range(1, 12)) + [n for n in (12, 13) if rng.random() < 0.6]
    else:
        gr1 = variant == "GR1"
        p["users"] = {"u1": "user1", "u2": "user2", "exam": "examuser", "last": "lastuser"}
        p["dir_users"] = "/users"
        p["skel_file"] = "roi.txt"
        p["dir_exam"] = "/exam"
        p["net"] = {"ip": "192.168.0.1/24", "gw": "192.168.0.2", "dns": ["192.168.0.2"]} if gr1 else \
            {"ip": "192.168.0.1/24", "gw": "", "dns": ["192.168.0.1", "8.8.8.8"]}
        p["nfs"] = {"path": "/partage", "clients": ["toto", "ivan"] if gr1 else ["192.168.0.0/24"],
                    "user": "u1" if gr1 else "u2"}
        p["alias"] = {"name": "hello", "target": "fstab"} if gr1 else {"name": "toto", "target": "nm"}
        p["cron"] = {"every": 7 if gr1 else 12, "h1": 8, "h2": 12, "what": "mem" if gr1 else "cpu"}
        p["cron"]["file"] = "/tmp/" + p["cron"]["what"]
        p["quota"] = {"kind": "inodes", "value": 50} if gr1 else {"kind": "blocks", "mb": 200, "value": 204800}
        p["ipt"] = {"ports": [21, 22], "target": "multi-user.target" if gr1 else "graphical.target"}
        p["missions"] = list(range(1, 12)) if gr1 else list(range(1, 14))
    p["suid_file"] = "/tmp/exam.txt"
    return p


def V(p, n):
    return p["v"][str(n)]


def U(p, key):
    return p["users"][key]


def fr_date(iso):
    d = datetime.date.fromisoformat(iso)
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"]
    return "%d %s %d" % (d.day, mois[d.month - 1], d.year)


def days(iso):
    return (datetime.date.fromisoformat(iso) - datetime.date(1970, 1, 1)).days


def alias_cmd(p):
    return "cat /etc/fstab" if p["alias"]["target"] == "fstab" else "cat " + NMFILE


def nfs_user(p):
    return U(p, p["nfs"]["user"])


def ports_txt(p):
    ps = p["ipt"]["ports"]
    return ", ".join(str(x) for x in ps[:-1]) + " et " + str(ps[-1])


# ====================================================================== base
class Mission(object):
    num = 0
    titre = ""
    etape = 0

    def enonce(self, p):
        raise NotImplementedError

    def setup(self, sh, p):
        """Prérequis pour un entraînement isolé."""

    def check(self, m, p, sh=None):
        raise NotImplementedError

    def hints(self, p):
        return ["", "", ""]

    def pourquoi(self, p):
        return ""

    def solution(self, m, p):
        """Liste de (commande, [entrées interactives], commentaire)."""
        return []

    def preuves(self, p):
        """Questions orales : (question, [regex acceptées], exemple)."""
        return []

    def related(self, line, p):
        """Vrai si la commande tapée concerne cette mission (pour le temps passé)."""
        return False

    def trap(self, sh, p, line):
        """Messages d'aide automatiques (examen avec assistance)."""
        return []


def ensure_users(sh, p, keys=("u1", "u2", "exam", "last")):
    for k in keys:
        name = U(p, k)
        if not sh.m.user(name):
            sh.run_line("useradd %s" % name, record=False)
            sh.run_line("echo '%s' | passwd --stdin %s >/dev/null" % (p["password"], name), record=False)


# ====================================================================== M1
class M1(Mission):
    num, titre, etape = 1, "Utilisateurs et expiration", 1

    def enonce(self, p):
        u = p["users"]
        quoi = "le COMPTE de %s doit expirer demain" % u["last"] if V(p, 1) == "GR1" else \
            "le MOT DE PASSE de %s doit expirer demain" % u["last"]
        return ("Créez les utilisateurs %s, %s, %s et %s, chacun avec un mot de passe (par ex. %s).\n"
                "De plus, %s (demain = %s)." % (u["u1"], u["u2"], u["exam"], u["last"], p["password"], quoi,
                                                 fr_date(p["tomorrow"])))

    def check(self, m, p, sh=None):
        r = Result()
        names = [U(p, k) for k in ("u1", "u2", "exam", "last")]
        missing = [n for n in names if not m.user(n)]
        r.add(0.4, not missing, "les 4 utilisateurs existent", "utilisateur(s) manquant(s) : %s" % ", ".join(missing))
        nopw = [n for n in names if m.user(n) and not C.has_password(m, n)]
        r.add(0.3, not missing and not nopw, "tous ont un mot de passe",
              "pas de mot de passe pour : %s (passwd <user>)" % ", ".join(nopw or missing))
        row = C.shadow_row(m, U(p, "last"))
        tom = days(p["tomorrow"])
        acc_ok = bool(row and row[7] not in ("", "-1") and int(row[7]) == tom)
        pw_ok = bool(row and row[2] and row[4] and row[4] not in ("99999",) and int(row[2]) + int(row[4]) == tom)
        if V(p, 1) == "GR1":
            ok = r.add(0.3, acc_ok, "le compte de %s expire bien demain" % U(p, "last"),
                       "le COMPTE de %s n'expire pas demain (chage -E %s %s)" % (U(p, "last"), p["tomorrow"], U(p, "last")))
            if not ok and pw_ok:
                r.note("Confusion -E / -M : tu as fait expirer le MOT DE PASSE (chage -M) alors qu'on demandait le COMPTE (chage -E).")
        else:
            ok = r.add(0.3, pw_ok, "le mot de passe de %s expire bien demain" % U(p, "last"),
                       "le MOT DE PASSE de %s n'expire pas demain (chage -M 1 %s)" % (U(p, "last"), U(p, "last")))
            if not ok and acc_ok:
                r.note("Confusion -E / -M : tu as fait expirer le COMPTE (chage -E) alors qu'on demandait le MOT DE PASSE (chage -M 1).")
        return r

    def hints(self, p):
        if V(p, 1) == "GR1":
            return ["Notion : création d'utilisateurs (étape 1) et date d'expiration du COMPTE.",
                    "Commandes : useradd, passwd, puis chage avec l'option -E.",
                    "useradd %s ; passwd %s ; ... ; chage -E %s %s" % (U(p, "u1"), U(p, "u1"), p["tomorrow"], U(p, "last"))]
        return ["Notion : création d'utilisateurs (étape 1) et durée de vie du MOT DE PASSE.",
                "Commandes : useradd, passwd, puis chage avec l'option -M (nombre de jours max).",
                "useradd %s ; passwd %s ; ... ; chage -M 1 %s" % (U(p, "u1"), U(p, "u1"), U(p, "last"))]

    def pourquoi(self, p):
        return ("Dans une entreprise, on crée un compte par personne (traçabilité). Un stagiaire ou un prestataire "
                "reçoit un compte qui EXPIRE automatiquement (chage -E) : plus besoin de penser à le supprimer. "
                "chage -M force au contraire à CHANGER le mot de passe régulièrement : le compte reste valide, "
                "mais à la prochaine connexion il faudra choisir un nouveau mot de passe.")

    def solution(self, m, p):
        s = []
        for k in ("u1", "u2", "exam", "last"):
            n = U(p, k)
            s.append(("useradd %s" % n, [], "crée l'utilisateur (home copié depuis /etc/skel)"))
            s.append(("passwd %s" % n, [p["password"], p["password"]], "définit son mot de passe (tapé 2 fois)"))
        if V(p, 1) == "GR1":
            s.append(("chage -E %s %s" % (p["tomorrow"], U(p, "last")), [], "-E = date d'expiration du COMPTE"))
        else:
            s.append(("chage -M 1 %s" % U(p, "last"), [], "-M 1 = le mot de passe n'est valable qu'1 jour → expire demain"))
        s.append(("chage -l %s" % U(p, "last"), [], "vérification"))
        return s

    def preuves(self, p):
        u = U(p, "last")
        return [("Prouve-moi que %s %s expire demain." % ("le compte de" if V(p, 1) == "GR1" else "le mot de passe de", u),
                 [r"chage\s+-l\s+%s" % u, r"(cat|grep).*(/etc/shadow)"], "chage -l %s" % u),
                ("Montre-moi que %s existe et ses groupes." % U(p, "u1"),
                 [r"\bid\s+%s" % U(p, "u1"), r"grep.*/etc/passwd", r"getent\s+passwd", r"cat\s+/etc/passwd"], "id %s" % U(p, "u1"))]

    def related(self, line, p):
        return bool(re.search(r"\b(useradd|passwd|chage|userdel|usermod)\b", line))

    def trap(self, sh, p, line):
        last = U(p, "last")
        if re.search(r"\bchage\b.*-M\b", line) and last in line and V(p, 1) == "GR1":
            return ["attention : -M concerne le MOT DE PASSE. La consigne parle du COMPTE → chage -E AAAA-MM-JJ."]
        if re.search(r"\bchage\b.*-E\b", line) and last in line and V(p, 1) == "GR2":
            return ["attention : -E concerne le COMPTE. La consigne parle du MOT DE PASSE → chage -M 1."]
        return []


# ====================================================================== M2
class M2(Mission):
    num, titre, etape = 2, "Dossier partagé par deux utilisateurs", 2

    def enonce(self, p):
        droits = "lire, écrire et entrer (rwx)" if V(p, 2) == "GR1" else "lire et entrer, mais PAS écrire (r-x)"
        return ("Créez le dossier %s, accessible UNIQUEMENT à %s et %s (et root). Ces deux utilisateurs doivent "
                "pouvoir y %s. Les autres utilisateurs n'ont aucun droit." % (p["dir_users"], U(p, "u1"), U(p, "u2"), droits))

    def group_perm(self, p):
        return 7 if V(p, 2) == "GR1" else 5

    def setup(self, sh, p):
        ensure_users(sh, p, ("u1", "u2"))

    def check(self, m, p, sh=None):
        r = Result()
        d = p["dir_users"]
        n = m.fs.get(d)
        r.add(0.2, n is not None and n["t"] == "d", "%s existe" % d, "le dossier %s n'existe pas" % d)
        if n is None:
            r.add(0.8, False, "", "groupe et droits impossibles à vérifier")
            return r
        g = m.gname(n["g"])
        members = C.effective_members(m, g)
        want = {U(p, "u1"), U(p, "u2")}
        r.add(0.4, members == want, "groupe propriétaire « %s » = exactement %s et %s" % (g, U(p, "u1"), U(p, "u2")),
              "le groupe propriétaire « %s » contient %s au lieu de %s" % (g, ", ".join(sorted(members)) or "personne",
                                                                          " et ".join(sorted(want))))
        gp = (n["m"] >> 3) & 7
        exp = self.group_perm(p)
        r.add(0.2, gp == exp, "droits du groupe = %s" % rwx(exp), "droits du groupe = %s au lieu de %s" % (rwx(gp), rwx(exp)))
        r.add(0.2, n["m"] & 7 == 0, "les autres n'ont aucun droit", "les « autres » ont encore %s : il faut 0" % rwx(n["m"] & 7))
        if (n["m"] >> 6) & 7 < exp:
            r.note("Le propriétaire (%s) a moins de droits que le groupe : inhabituel." % m.uname(n["u"]))
        return r

    def hints(self, p):
        return ["Notion : groupes et droits (étape 2). Il faut un GROUPE qui contient les deux utilisateurs.",
                "Commandes : groupadd, gpasswd -M (ou usermod -aG), chgrp, chmod.",
                "mkdir %s ; groupadd equipe ; gpasswd -M %s,%s equipe ; chgrp equipe %s ; chmod %s %s"
                % (p["dir_users"], U(p, "u1"), U(p, "u2"), p["dir_users"], "770" if V(p, 2) == "GR1" else "750", p["dir_users"])]

    def pourquoi(self, p):
        return ("C'est le cas typique d'un dossier de service (compta, RH...) : on ne donne pas les droits personne par "
                "personne, on crée un GROUPE, on met les gens dedans, et on donne les droits au groupe. Le « 0 » final "
                "empêche tous les autres d'entrer.")

    def solution(self, m, p):
        d = p["dir_users"]
        octal = "770" if V(p, 2) == "GR1" else "750"
        return [("mkdir %s" % d, [], "crée le dossier"),
                ("groupadd equipe%s" % d.replace("/", "_"), [], "crée un groupe dédié"),
                ("gpasswd -M %s,%s equipe%s" % (U(p, "u1"), U(p, "u2"), d.replace("/", "_")), [], "-M fixe la liste EXACTE des membres"),
                ("chgrp equipe%s %s" % (d.replace("/", "_"), d), [], "le dossier appartient au groupe"),
                ("chmod %s %s" % (octal, d), [], "%s = propriétaire rwx, groupe %s, autres rien" % (octal, rwx(int(octal[1])))),
                ("ls -ld %s" % d, [], "vérification")]

    def preuves(self, p):
        d = p["dir_users"]
        return [("Montre-moi les droits de %s." % d, [r"ls\s+-[a-z]*l[a-z]*d|ls\s+-[a-z]*d[a-z]*l|ls\s+-l\s+-d|ls\s+-d\s+-l", r"\bstat\b"], "ls -ld %s" % d),
                ("Prouve-moi que seuls %s et %s sont dans le groupe." % (U(p, "u1"), U(p, "u2")),
                 [r"grep.*/etc/group", r"getent\s+group", r"cat\s+/etc/group", r"\bid\b", r"\bgroups\b"], "getent group equipe")]

    def related(self, line, p):
        return p["dir_users"] in line or bool(re.search(r"\b(groupadd|gpasswd|chgrp)\b", line))

    def trap(self, sh, p, line):
        n = sh.m.fs.get(p["dir_users"])
        if n and "chmod" in line and p["dir_users"] in line and n["m"] & 7:
            return ["les « autres » ont encore des droits sur %s (dernier chiffre ≠ 0)." % p["dir_users"]]
        return []


def rwx(b):
    return ("r" if b & 4 else "-") + ("w" if b & 2 else "-") + ("x" if b & 1 else "-")


# ====================================================================== M3
class M3(Mission):
    num, titre, etape = 3, "Fichier automatique dans les nouveaux homes", 3

    def enonce(self, p):
        return "Faites en sorte que le fichier %s soit automatiquement présent dans le dossier personnel de tout NOUVEL utilisateur." % p["skel_file"]

    def check(self, m, p, sh=None):
        r = Result()
        path = "/etc/skel/" + p["skel_file"]
        n = m.fs.get(path)
        r.add(1, n is not None and n["t"] == "f", "%s est dans /etc/skel" % p["skel_file"],
              "/etc/skel/%s n'existe pas (c'est /etc/skel qui est copié dans chaque nouveau home)" % p["skel_file"])
        return r

    def hints(self, p):
        return ["Notion : le dossier modèle des homes (étape 3).",
                "Tout ce qui est dans /etc/skel est copié par useradd dans le nouveau home.",
                "touch /etc/skel/%s" % p["skel_file"]]

    def pourquoi(self, p):
        return ("/etc/skel (« squelette ») sert à donner à chaque nouvel employé les mêmes fichiers de départ : "
                "charte informatique, .bashrc d'entreprise... Les utilisateurs DÉJÀ créés ne sont pas concernés.")

    def solution(self, m, p):
        return [("touch /etc/skel/%s" % p["skel_file"], [], "le fichier modèle"),
                ("useradd testskel", [], "test : un nouvel utilisateur..."),
                ("ls /home/testskel", [], "...reçoit bien le fichier")]

    def preuves(self, p):
        return [("Prouve-moi que %s arrivera chez les nouveaux utilisateurs." % p["skel_file"],
                 [r"ls.*/etc/skel", r"useradd", r"ls.*/home/"], "ls -la /etc/skel  (ou créer un user de test)")]

    def related(self, line, p):
        return "skel" in line or p["skel_file"] in line


# ====================================================================== M4
class M4(Mission):
    num, titre, etape = 4, "Dossier où tout le monde écrit (sticky bit)", 3

    def enonce(self, p):
        return ("Créez le dossier %s dans lequel TOUT LE MONDE peut créer des fichiers, mais où personne ne peut "
                "effacer les fichiers des autres." % p["dir_exam"])

    def check(self, m, p, sh=None):
        r = Result()
        n = m.fs.get(p["dir_exam"])
        r.add(0.2, n is not None and n["t"] == "d", "%s existe" % p["dir_exam"], "le dossier %s n'existe pas" % p["dir_exam"])
        if n is None:
            r.add(0.8, False, "", "droits impossibles à vérifier")
            return r
        r.add(0.4, bool(n["m"] & 0o1000), "sticky bit présent (le t de drwxrwxrwt)",
              "pas de sticky bit : chacun peut effacer les fichiers des autres (chmod +t ou 1777)")
        r.add(0.4, n["m"] & 0o777 == 0o777, "tout le monde peut écrire (rwx pour tous)",
              "tout le monde ne peut pas écrire : droits %s au lieu de rwxrwxrwx" % (rwx(n["m"] >> 6 & 7) + rwx(n["m"] >> 3 & 7) + rwx(n["m"] & 7)))
        return r

    def hints(self, p):
        return ["Notion : droits spéciaux, le sticky bit (étape 3).",
                "chmod avec un 4e chiffre devant : 1 = sticky bit.",
                "mkdir %s ; chmod 1777 %s" % (p["dir_exam"], p["dir_exam"])]

    def pourquoi(self, p):
        return ("C'est exactement le fonctionnement de /tmp : tout le monde y dépose des fichiers temporaires, mais "
                "personne ne peut supprimer ceux des autres. Sans le sticky bit, le droit w sur un dossier permet "
                "d'effacer N'IMPORTE QUEL fichier dedans.")

    def solution(self, m, p):
        return [("mkdir %s" % p["dir_exam"], [], ""), ("chmod 1777 %s" % p["dir_exam"], [], "1 = sticky bit, 777 = rwx pour tous"),
                ("ls -ld %s" % p["dir_exam"], [], "on doit voir drwxrwxrwt (le t final)")]

    def preuves(self, p):
        return [("Montre-moi le sticky bit sur %s." % p["dir_exam"], [r"ls\s+-[a-z]*l[a-z]*d|ls\s+-[a-z]*d[a-z]*l|ls\s+-l\s+-d", r"\bstat\b"],
                 "ls -ld %s" % p["dir_exam"])]

    def related(self, line, p):
        return p["dir_exam"] in line


# ====================================================================== M5
class M5(Mission):
    num, titre, etape = 5, "Configuration réseau (nmcli)", 9

    def enonce(self, p):
        n = p["net"]
        txt = "Configurez l'interface %s en IP fixe : adresse %s" % (IFACE, n["ip"])
        if n["gw"]:
            txt += ", passerelle %s" % n["gw"]
        txt += ", DNS %s." % " et ".join(n["dns"])
        return txt + " La configuration doit être active."

    def check(self, m, p, sh=None):
        r = Result()
        n = p["net"]
        cfg = m.nm_config()
        r.add(0.2, cfg["method"] == "manual", "méthode manuelle (IP fixe)", "ipv4.method n'est pas « manual » (encore en DHCP)")
        addr_ok = n["ip"] in cfg["addresses"]
        msg = "adresse %s configurée" % n["ip"]
        bad = "adresse %s absente (trouvé : %s)" % (n["ip"], ", ".join(cfg["addresses"]) or "aucune")
        if not addr_ok and n["ip"].split("/")[0] + "/32" in cfg["addresses"]:
            bad += " → tu as oublié le /24 !"
        r.add(0.3, addr_ok, msg, bad)
        if n["gw"]:
            r.add(0.15, cfg["gateway"] == n["gw"], "passerelle %s" % n["gw"], "passerelle incorrecte (%s au lieu de %s)" % (cfg["gateway"] or "aucune", n["gw"]))
        r.add(0.15 if n["gw"] else 0.3, set(cfg["dns"]) == set(n["dns"]), "DNS %s" % " ".join(n["dns"]),
              "DNS incorrects (%s au lieu de %s)" % (" ".join(cfg["dns"]) or "aucun", " ".join(n["dns"])))
        a = m.net["active"]
        active = m.net["up"] and a.get("addresses") == cfg["addresses"] and set(a.get("dns", [])) == set(cfg["dns"]) \
            and a.get("gateway", "") == cfg["gateway"] and cfg["method"] == "manual"
        r.add(0.2, active, "configuration active (ip a la montre)", "configuration enregistrée mais PAS appliquée : nmcli con up %s" % IFACE)
        return r

    def hints(self, p):
        n = p["net"]
        cmd = "nmcli con mod %s ipv4.method manual ipv4.addresses %s" % (IFACE, n["ip"])
        if n["gw"]:
            cmd += " ipv4.gateway %s" % n["gw"]
        cmd += ' ipv4.dns "%s"' % " ".join(n["dns"])
        return ["Notion : réseau avec NetworkManager (étape 9).",
                "Commandes : nmcli con mod (modifier le profil) puis nmcli con up (appliquer).",
                cmd + " ; nmcli con up %s" % IFACE]

    def pourquoi(self, p):
        return ("Un serveur doit avoir une adresse FIXE : si son IP changeait (DHCP), plus personne ne le trouverait. "
                "La passerelle sert à sortir du réseau local, le DNS à traduire les noms (google.com) en adresses IP.")

    def solution(self, m, p):
        h = self.hints(p)[2].split(" ; ")
        return [("nmcli con show", [], "nom de la connexion"), (h[0], [], "modifie le profil (fichier .nmconnection)"),
                (h[1], [], "applique la configuration"), ("ip a", [], "vérification de l'adresse"),
                ("cat /etc/resolv.conf", [], "vérification des DNS")]

    def preuves(self, p):
        return [("Prouve-moi que l'adresse IP est bien appliquée.", [r"\bip\s+(a|addr|address)\b", r"nmcli\s+(dev|device)\s+show", r"\bifconfig\b", r"nmcli\s+con\w*\s+show\s+%s" % IFACE], "ip a"),
                ("Montre-moi les serveurs DNS utilisés.", [r"/etc/resolv\.conf", r"nmcli.*show", r"nmcli\s*$"], "cat /etc/resolv.conf")]

    def related(self, line, p):
        return bool(re.search(r"\b(nmcli|ip|ping)\b|resolv|nmconnection", line))


# ====================================================================== M6
class M6(Mission):
    num, titre, etape = 6, "Partage NFS", 12

    def enonce(self, p):
        cl = p["nfs"]["clients"]
        qui = "aux hôtes %s" % " et ".join(cl) if V(p, 6) == "GR1" and not cl[0][0].isdigit() else "au réseau %s" % cl[0]
        return ("Partagez en NFS le dossier %s %s, en lecture/écriture. Tous les fichiers créés à distance doivent "
                "appartenir à l'utilisateur %s. Le service doit démarrer automatiquement." % (p["nfs"]["path"], qui, nfs_user(p)))

    def setup(self, sh, p):
        ensure_users(sh, p, ("u1", "u2"))

    def check(self, m, p, sh=None):
        from .commands.systeme import parse_exports
        r = Result()
        user = m.user(nfs_user(p))
        r.add(0.15, "nfs-utils" in m.packages, "paquet nfs-utils installé", "nfs-utils n'est pas installé (dnf install nfs-utils)")
        path = p["nfs"]["path"]
        entries, errors, warns = parse_exports(m)
        mine = [e for e in entries if e["path"].rstrip("/") == path]
        problems = []
        if not m.fs.isdir(path):
            problems.append("le dossier %s n'existe pas" % path)
        for c in p["nfs"]["clients"]:
            alts = [c]
            if "/" in c:
                net = c.split("/")[0]
                alts.append(net + "/255.255.255.0")
            e = [x for x in mine if x["client"] in alts]
            if not e:
                problems.append("pas de ligne d'export pour %s" % c)
                continue
            o = e[0]["opts"]
            miss = []
            if "rw" not in o:
                miss.append("rw")
            if "all_squash" not in o:
                miss.append("all_squash")
            if user:
                if "anonuid=%d" % user["uid"] not in o:
                    miss.append("anonuid=%d (UID de %s)" % (user["uid"], user["name"]))
                if "anongid=%d" % user["gid"] not in o:
                    miss.append("anongid=%d (GID de %s)" % (user["gid"], user["name"]))
            if miss:
                problems.append("%s : il manque %s" % (c, ", ".join(miss)))
        if any(x["client"] == "*" for x in mine):
            problems.append("le partage est ouvert à TOUT LE MONDE (*) : espace avant la parenthèse ?")
        r.add(0.4, not problems, "ligne(s) /etc/exports correcte(s)", "/etc/exports : " + " ; ".join(problems))
        exp = m.nfs["exported"]
        applied = sorted((e["path"], e["client"], tuple(e["opts"])) for e in exp) == \
            sorted((e["path"], e["client"], tuple(e["opts"])) for e in entries if m.fs.isdir(e["path"])) and bool(mine)
        r.add(0.2, applied, "exports appliqués (exportfs -ra)", "/etc/exports n'est pas appliqué : exportfs -ra")
        en = "nfs-server.service" in [n for t in ("multi-user.target", "graphical.target") for n in
                                      (m.fs.get("/etc/systemd/system/%s.wants" % t) or {"k": {}})["k"]]
        r.add(0.15, en, "nfs-server activé au démarrage", "nfs-server n'est pas activé (systemctl enable nfs-server)")
        r.add(0.1, m.systemd["active"].get("nfs-server.service") == "active", "nfs-server démarré",
              "nfs-server n'est pas démarré (systemctl start nfs-server)")
        n = m.fs.get(path)
        if n and user and n["u"] != user["uid"] and not n["m"] & 0o002:
            r.note("Conseil : pour que les clients puissent vraiment écrire, %s doit appartenir à %s (chown %s %s)."
                   % (path, user["name"], user["name"], path))
        return r

    def line(self, m, p):
        user = m.user(nfs_user(p))
        uid = user["uid"] if user else 1001
        gid = user["gid"] if user else 1001
        opts = "rw,all_squash,anonuid=%d,anongid=%d" % (uid, gid)
        return "%s %s" % (p["nfs"]["path"], " ".join("%s(%s)" % (c, opts) for c in p["nfs"]["clients"]))

    def hints(self, p):
        return ["Notion : NFS (étape 12) : paquet, /etc/exports, exportfs, service.",
                "Il faut l'UID/GID de %s (commande id) pour anonuid/anongid ; puis exportfs -ra et systemctl enable --now nfs-server." % nfs_user(p),
                "dnf install nfs-utils ; mkdir %s ; echo '%s' >> /etc/exports ; exportfs -ra ; systemctl enable --now nfs-server"
                % (p["nfs"]["path"], "%s %s" % (p["nfs"]["path"], " ".join("%s(rw,all_squash,anonuid=<UID>,anongid=<GID>)" % c for c in p["nfs"]["clients"])))]

    def pourquoi(self, p):
        return ("NFS permet à d'autres machines de monter un dossier du serveur comme s'il était local. all_squash + "
                "anonuid/anongid « écrase » l'identité de tous les clients : quel que soit l'utilisateur distant, "
                "les fichiers appartiendront à %s. Pratique et plus sûr qu'accepter n'importe quel UID." % nfs_user(p))

    def solution(self, m, p):
        u = nfs_user(p)
        return [("dnf install -y nfs-utils", [], "installe le serveur NFS"),
                ("mkdir -p %s" % p["nfs"]["path"], [], "le dossier à partager"),
                ("chown %s:%s %s" % (u, u, p["nfs"]["path"]), [], "pour que l'utilisateur écrasé puisse écrire"),
                ("id %s" % u, [], "récupère UID et GID pour anonuid / anongid"),
                ("echo '%s' >> /etc/exports" % self.line(m, p), [], "PAS d'espace entre l'hôte et la parenthèse"),
                ("exportfs -ra", [], "applique /etc/exports"),
                ("systemctl enable --now nfs-server", [], "démarre le service + au démarrage"),
                ("exportfs -v", [], "vérification")]

    def preuves(self, p):
        return [("Prouve-moi que le partage est actif.", [r"exportfs\s+-[a-z]*v", r"showmount\s+-e", r"exportfs\s*$"], "exportfs -v"),
                ("Montre-moi que le service NFS démarrera au boot.", [r"systemctl\s+(is-enabled|status)\s+nfs"], "systemctl is-enabled nfs-server")]

    def related(self, line, p):
        return bool(re.search(r"nfs|exportfs|exports|showmount", line)) or p["nfs"]["path"] in line


# ====================================================================== M7
class M7(Mission):
    num, titre, etape = 7, "Créer une commande (alias)", 4

    def enonce(self, p):
        quoi = "affiche le contenu de /etc/fstab" if p["alias"]["target"] == "fstab" else \
            "affiche le fichier de configuration réseau de l'interface %s" % IFACE
        return "Créez pour root une commande « %s » qui %s. Elle doit fonctionner aussi après une reconnexion." % (p["alias"]["name"], quoi)

    def check(self, m, p, sh=None):
        r = Result()
        name = p["alias"]["name"]
        found = None
        for f in ("/root/.bashrc", "/root/.bash_profile", "/etc/bashrc"):
            al = C.aliases_in_text(C.read(m, f))
            if name in al:
                found = (f, al[name])
        r.add(0.3, found is not None, "alias %s défini dans %s" % (name, found[0] if found else ""),
              "aucun alias « %s » dans ~/.bashrc (il serait perdu à la déconnexion)" % name)
        target = "/etc/fstab" if p["alias"]["target"] == "fstab" else NMFILE
        good = False
        if found:
            cmd = C.norm_cmd(found[1])
            good = bool(re.match(r"^(sudo\s+)?(cat|less|more|nl|head -n ?\d{3,}|bat)\s+%s$" % re.escape(target), cmd))
            if not good and target == NMFILE and re.match(r"^(cat|less|more)\s+/etc/NetworkManager/system-connections/\S*%s\S*$" % IFACE, cmd):
                good = True
        r.add(0.4, good, "la commande affiche bien %s" % target,
              "l'alias doit afficher %s (trouvé : %s)" % (target, found[1] if found else "rien"))
        active = None
        if sh is not None:
            root_sess = sh.sessions[0] if sh.sessions else None
            active = root_sess is not None and name in root_sess.aliases
        r.add(0.3, active is not False, "alias chargé dans le shell (source fait)",
              "alias écrit mais pas chargé dans le shell actuel : source ~/.bashrc")
        return r

    def hints(self, p):
        return ["Notion : alias et fichiers du shell (étape 4).",
                "Écris la ligne alias dans ~/.bashrc puis recharge le fichier avec source.",
                "echo \"alias %s='%s'\" >> ~/.bashrc ; source ~/.bashrc" % (p["alias"]["name"], alias_cmd(p))]

    def pourquoi(self, p):
        return ("Un alias est un raccourci : l'admin tape un mot court au lieu d'une longue commande. Tapé directement "
                "dans le terminal, il disparaît à la déconnexion ; écrit dans ~/.bashrc, il est rechargé à chaque "
                "connexion. « source » relit le fichier tout de suite, sans se reconnecter.")

    def solution(self, m, p):
        return [("echo \"alias %s='%s'\" >> ~/.bashrc" % (p["alias"]["name"], alias_cmd(p)), [], ">> AJOUTE à la fin (> écraserait tout)"),
                ("source ~/.bashrc", [], "recharge le fichier dans le shell actuel"),
                (p["alias"]["name"], [], "test")]

    def preuves(self, p):
        n = p["alias"]["name"]
        return [("Prouve-moi que la commande %s existe et ce qu'elle fait." % n,
                 [r"^\s*%s\s*$" % n, r"\btype\s+%s" % n, r"\balias\b", r"grep.*bashrc", r"cat.*bashrc", r"\bwhich\s+%s" % n], "type %s  (ou alias)" % n)]

    def related(self, line, p):
        return "bashrc" in line or "alias" in line or line.strip() == p["alias"]["name"]

    def trap(self, sh, p, line):
        name = p["alias"]["name"]
        if "bashrc" in line and not line.strip().startswith(("source", ".")):
            al = C.aliases_in_text(C.read(sh.m, "/root/.bashrc"))
            if name in al and name not in sh.session.aliases:
                return ["l'alias est dans ~/.bashrc mais pas encore actif : tape « source ~/.bashrc »."]
        return []


# ====================================================================== M8
class M8(Mission):
    num, titre, etape = 8, "Tâche planifiée (cron) et affichage à la connexion", 5

    def enonce(self, p):
        c = p["cron"]
        quoi = "la mémoire libre" if c["what"] == "mem" else "l'utilisation du processeur"
        return ("Aujourd'hui (%s) uniquement, entre %dh et %dh, toutes les %d minutes, enregistrez %s à la suite "
                "du fichier %s. De plus, à chaque connexion, root doit voir les 10 dernières lignes de ce fichier."
                % (fr_date(p["today"]), c["h1"], c["h2"], c["every"], quoi, c["file"]))

    def expected(self, p):
        d = datetime.date.fromisoformat(p["today"])
        c = p["cron"]
        return (set(range(0, 60, c["every"])), set(range(c["h1"], c["h2"])), {d.day}, {d.month})

    def cron_line(self, p):
        d = datetime.date.fromisoformat(p["today"])
        c = p["cron"]
        cmd = "free -m" if c["what"] == "mem" else "top -bn1 | head -5"
        return "*/%d %d-%d %d %d * %s >> %s" % (c["every"], c["h1"], c["h2"] - 1, d.day, d.month, cmd, c["file"])

    def check(self, m, p, sh=None):
        r = Result()
        c = p["cron"]
        mins, hours, dom, mon = self.expected(p)
        best = None
        best_score = -1
        for src, mi, ho, dm, mo, dw, cmd in C.cron_entries(m):
            s = 0
            det = {}
            det["min"] = C.field_values(mi, 0, 59) == mins
            det["hour"] = C.field_values(ho, 0, 23) == hours
            det["hour12"] = C.field_values(ho, 0, 23) == set(range(c["h1"], c["h2"] + 1))
            det["dom"] = C.field_values(dm, 1, 31) == dom
            det["mon"] = C.field_values(mo, 1, 12, C.MONTHS) == mon
            det["dow"] = dw == "*"
            if c["what"] == "mem":
                det["cmd"] = bool(re.search(r"\bfree\b|/proc/meminfo|\bvmstat\b", cmd))
            else:
                det["cmd"] = bool(re.search(r"\btop\b.*-b|\bmpstat\b|\bvmstat\b|/proc/stat|\bsar\b|\biostat\b|\buptime\b|\bps\b", cmd))
            det["append"] = bool(re.search(r">>\s*%s\b" % re.escape(c["file"]), cmd))
            det["overwrite"] = bool(re.search(r"(?<!>)>\s*%s\b" % re.escape(c["file"]), cmd))
            s = sum(1 for k in ("min", "hour", "dom", "mon", "dow", "cmd", "append") if det[k])
            if s > best_score:
                best, best_score = (mi, ho, dm, mo, dw, cmd, det), s
        if best is None:
            r.add(0.6, False, "", "aucune tâche cron pour root (crontab -e)")
        else:
            det = best[6]
            timing = det["min"] and det["hour"] and det["dom"] and det["mon"] and det["dow"]
            pb = []
            if not det["min"]:
                pb.append("minutes « %s » au lieu de */%d" % (best[0], c["every"]))
            if not det["hour"]:
                pb.append("heures « %s » au lieu de %d-%d%s" % (best[1], c["h1"], c["h2"] - 1,
                                                               " (8-12 inclut 12h00→12h56 !)" if det["hour12"] else ""))
            if not det["dom"]:
                pb.append("jour du mois « %s » au lieu de %d" % (best[2], list(dom)[0]))
            if not det["mon"]:
                pb.append("mois « %s » au lieu de %d" % (best[3], list(mon)[0]))
            if not det["dow"]:
                pb.append("jour de semaine « %s » au lieu de *" % best[4])
            r.add(0.35, timing, "planification correcte (%s)" % " ".join(best[:5]), "planification : " + " ; ".join(pb))
            ok_cmd = det["cmd"] and det["append"]
            msg = []
            if not det["cmd"]:
                msg.append("la commande ne mesure pas %s" % ("la mémoire (free -m)" if c["what"] == "mem" else "le CPU (top -bn1)"))
            if not det["append"]:
                msg.append("il faut AJOUTER au fichier : >> %s%s" % (c["file"], " (> écrase à chaque fois)" if det["overwrite"] else ""))
            r.add(0.25, ok_cmd, "commande correcte, ajoutée à %s" % c["file"], "commande : " + " ; ".join(msg))
        tail_ok = False
        for f in ("/root/.bash_profile", "/root/.bashrc", "/etc/profile"):
            for l in C.lines(m, f):
                if re.search(r"^\s*tail\b(\s+-n\s*10|\s+-10|\s+--lines=10)?\s+%s\s*$" % re.escape(c["file"]), l):
                    tail_ok = True
        r.add(0.4, tail_ok, "tail -n 10 %s à la connexion de root" % c["file"],
              "root ne voit pas les 10 dernières lignes à la connexion : ajoute « tail -n 10 %s » dans /root/.bash_profile" % c["file"])
        return r

    def hints(self, p):
        return ["Notion : cron (étape 5) et fichiers de connexion du shell (étape 4).",
                "crontab -e : 5 champs (minute heure jour mois jour_semaine) + commande ; puis une ligne tail dans /root/.bash_profile.",
                "crontab -e → %s   ;   echo 'tail -n 10 %s' >> /root/.bash_profile" % (self.cron_line(p), p["cron"]["file"])]

    def pourquoi(self, p):
        return ("cron exécute des tâches automatiquement (sauvegardes, surveillance...). Ici on surveille la machine "
                "pendant une plage horaire précise, et l'admin voit le résultat dès qu'il se connecte grâce au "
                ".bash_profile (lu à chaque connexion).")

    def solution(self, m, p):
        return [("crontab -e", ["a " + self.cron_line(p), "wq"], "ajoute la ligne (*/N = toutes les N minutes ; %d-%d = de %dh00 à %dh59)"
                 % (p["cron"]["h1"], p["cron"]["h2"] - 1, p["cron"]["h1"], p["cron"]["h2"] - 1)),
                ("crontab -l", [], "vérification"),
                ("echo 'tail -n 10 %s' >> /root/.bash_profile" % p["cron"]["file"], [], ".bash_profile est lu à chaque connexion")]

    def preuves(self, p):
        return [("Montre-moi la tâche planifiée.", [r"crontab\s+-l", r"cat\s+/var/spool/cron"], "crontab -l"),
                ("Comment root voit-il les 10 dernières lignes à la connexion ?", [r"(cat|tail|grep|less).*bash_profile", r"su\s+-"], "cat /root/.bash_profile")]

    def related(self, line, p):
        return bool(re.search(r"crontab|cron|bash_profile|tail", line)) or p["cron"]["file"] in line


# ====================================================================== M9
class M9(Mission):
    num, titre, etape = 9, "Quotas disque", 7

    def enonce(self, p):
        q = p["quota"]
        if q["kind"] == "inodes":
            lim = "%d fichiers maximum" % q["value"]
        else:
            lim = "%d Mo maximum (1 bloc = 1 Ko)" % q["mb"]
        return "Mettez en place des quotas sur /home : l'utilisateur %s est limité à %s (limite stricte)." % (U(p, "exam"), lim)

    def setup(self, sh, p):
        ensure_users(sh, p, ("exam",))

    def check(self, m, p, sh=None):
        from .commands.stockage import fstab_for
        r = Result()
        e = fstab_for(m, "/home")
        r.add(0.2, bool(e and ("usrquota" in e["opts"] or "quota" in e["opts"])), "usrquota dans /etc/fstab pour /home",
              "usrquota absent de la ligne /home de /etc/fstab")
        info = m.mounts.get("/home")
        r.add(0.2, bool(info and ("usrquota" in info["opts"])), "/home remonté avec usrquota",
              "/home n'est pas remonté avec usrquota (mount -o remount /home)")
        r.add(0.15, m.fs.exists("/home/aquota.user"), "fichier aquota.user créé", "pas de /home/aquota.user (quotacheck -cum /home)")
        q = m.quota.get("/home", {})
        r.add(0.15, bool(q.get("on")), "quotas activés", "quotas non activés (quotaon /home)")
        u = m.user(U(p, "exam"))
        lim = q.get("limits", {}).get(str(u["uid"])) if u else None
        pq = p["quota"]
        if pq["kind"] == "inodes":
            ok = bool(lim and lim[3] == pq["value"])
            bad = "limite hard d'inodes ≠ %d" % pq["value"]
            if lim and lim[2] == pq["value"] and lim[3] != pq["value"]:
                bad += " (tu as mis la limite SOFT, c'est la HARD qui est stricte)"
            elif lim and lim[1] == pq["value"]:
                bad += " (tu as limité les BLOCS au lieu des FICHIERS/inodes)"
        else:
            ok = bool(lim and lim[1] == pq["value"])
            bad = "limite hard de blocs ≠ %d" % pq["value"]
            if lim and lim[1] in (pq["mb"], pq["mb"] * 1000):
                bad += " (conversion : %d Mo × 1024 = %d blocs de 1 Ko)" % (pq["mb"], pq["value"])
            elif lim and lim[0] == pq["value"] and lim[1] != pq["value"]:
                bad += " (tu as mis la limite SOFT, c'est la HARD qui est stricte)"
        r.add(0.3, ok, "limite stricte correcte pour %s" % U(p, "exam"), bad + (" — aucune limite trouvée" if not lim else ""))
        return r

    def setq(self, p):
        q = p["quota"]
        if q["kind"] == "inodes":
            return "setquota -u %s 0 0 0 %d /home" % (U(p, "exam"), q["value"])
        return "setquota -u %s 0 %d 0 0 /home" % (U(p, "exam"), q["value"])

    def hints(self, p):
        return ["Notion : quotas (étape 7) — l'ORDRE compte : fstab → remount → quotacheck → quotaon → limite.",
                "Commandes : nano /etc/fstab (ajouter usrquota), mount -o remount /home, quotacheck -cum /home, quotaon /home, setquota.",
                "…defaults,usrquota… dans fstab ; mount -o remount /home ; quotacheck -cum /home ; quotaon /home ; %s" % self.setq(p)]

    def pourquoi(self, p):
        return ("Sur un serveur partagé, un seul utilisateur pourrait remplir tout le disque et bloquer tout le monde. "
                "Les quotas limitent l'espace (blocs) ou le nombre de fichiers (inodes) par utilisateur. "
                "Soft = avertissement (période de grâce), hard = limite infranchissable.")

    def solution(self, m, p):
        lines_ = (C.read(m, "/etc/fstab") or "").split("\n")
        idx = None
        for i, l in enumerate(lines_, 1):
            f = l.split()
            if len(f) >= 4 and f[1] == "/home" and not l.strip().startswith("#"):
                idx = i
                f[3] = f[3] + ",usrquota" if "usrquota" not in f[3] else f[3]
                new = " ".join(f)
        s = []
        if idx:
            s.append(("nano /etc/fstab", ["r %d %s" % (idx, new), "wq"], "ajoute usrquota aux options de /home"))
        s += [("mount -o remount /home", [], "remonte /home avec les nouvelles options (sans redémarrer)"),
              ("mount | grep home", [], "vérifie : usrquota apparaît"),
              ("quotacheck -cum /home", [], "c = crée aquota.user, u = utilisateurs, m = sans remonter en lecture seule"),
              ("quotaon /home", [], "active les quotas"),
              (self.setq(p), [], "soft_blocs hard_blocs soft_inodes hard_inodes (0 = illimité)"),
              ("repquota /home", [], "vérification")]
        return s

    def preuves(self, p):
        return [("Prouve-moi que le quota de %s est actif." % U(p, "exam"),
                 [r"\brepquota\b", r"quota\s+(-u\s+)?%s" % U(p, "exam"), r"quotaon\s+-p"], "repquota /home"),
                ("Montre-moi que /home est monté avec les quotas.", [r"\bmount\b", r"findmnt", r"cat\s+/etc/fstab", r"grep.*fstab"], "mount | grep home")]

    def related(self, line, p):
        return bool(re.search(r"quota|fstab|remount", line))


# ====================================================================== M10
class M10(Mission):
    num, titre, etape = 10, "Agrandir /home de 1 Go (LVM)", 8

    def enonce(self, p):
        return ("Ajoutez 1 Go à /home en utilisant l'espace libre du disque /dev/sda (LVM). "
                "L'espace doit être réellement utilisable (visible avec df -h).")

    def check(self, m, p, sh=None):
        r = Result()
        new = [x for x in m.disk["sda"]["parts"] if x["n"] >= 3 and m.part_mb(x) >= 1000]
        part = new[0] if new else None
        dev = "/dev/sda%d" % part["n"] if part else None
        r.add(0.15, bool(part and part["type"] == "8e"), "nouvelle partition %s de type LVM (8e)" % dev,
              "pas de nouvelle partition de type 8e" + (" (%s est de type %s : fdisk → t → 8e)" % (dev, part["type"]) if part else ""))
        r.add(0.1, bool(part and part["n"] in m.disk["sda"]["kernel"]), "le noyau voit la partition (partprobe)",
              "le noyau ne voit pas la nouvelle partition (partprobe)")
        pv = m.lvm["pvs"].get(dev) if dev else None
        r.add(0.15, pv is not None, "volume physique créé", "pas de PV sur la nouvelle partition (pvcreate)")
        r.add(0.2, bool(pv and pv["vg"] == "almalinux"), "VG almalinux étendu", "le VG almalinux n'a pas été étendu (vgextend)")
        lv = m.lvm["lvs"]["almalinux/home"]
        r.add(0.2, lv["size"] >= 5112 + 1020, "LV home agrandi (%d Mo)" % lv["size"], "le LV home n'a pas grossi d'1 Go (lvextend)")
        r.add(0.2, lv["size"] >= 5112 + 1020 and lv["fs_size"] == lv["size"], "système de fichiers agrandi (df -h le voit)",
              "le système de fichiers n'est pas agrandi : df -h ne voit rien (lvextend -r ou resize2fs)")
        return r

    def hints(self, p):
        return ["Notion : disques et LVM (étape 8) : partition → PV → VG → LV → système de fichiers.",
                "fdisk /dev/sda (n, p, 3, Entrée, +1G, t, 8e, w) ; partprobe ; pvcreate ; vgextend ; lvextend -r.",
                "fdisk /dev/sda ; partprobe ; pvcreate /dev/sda3 ; vgextend almalinux /dev/sda3 ; lvextend -r -L +1G /dev/almalinux/home"]

    def pourquoi(self, p):
        return ("LVM permet d'agrandir un volume SANS réinstaller ni déplacer les données : on ajoute un disque ou une "
                "partition au « réservoir » (VG) puis on donne cet espace au volume (LV). L'option -r agrandit aussi le "
                "système de fichiers : sans elle, le volume est plus grand mais l'espace reste invisible.")

    def solution(self, m, p):
        used = [x["n"] for x in m.disk["sda"]["parts"]]
        n = [i for i in range(1, 5) if i not in used]
        n = n[0] if n else 3
        dev = "/dev/sda%d" % n
        return [("lsblk", [], "repérer le disque et l'espace libre"),
                ("fdisk /dev/sda", ["n", "p", str(n), "", "+1G", "t", str(n), "8e", "w"],
                 "n=nouvelle, p=primaire, %d, Entrée=1er secteur, +1G, t=type, 8e=LVM, w=écrire" % n),
                ("partprobe", [], "le noyau relit la table des partitions"),
                ("pvcreate %s" % dev, [], "transforme la partition en volume physique"),
                ("vgextend almalinux %s" % dev, [], "ajoute le PV au groupe de volumes"),
                ("lvextend -r -L +1G /dev/almalinux/home", [], "-L +1G = +1 Go ; -r = agrandit aussi le système de fichiers"),
                ("df -h /home", [], "vérification")]

    def preuves(self, p):
        return [("Prouve-moi que /home a bien 1 Go de plus.", [r"\bdf\b", r"\blsblk\b", r"\blvs\b", r"lvdisplay"], "df -h /home"),
                ("Montre-moi le groupe de volumes.", [r"\bvgs\b", r"vgdisplay", r"\bpvs\b"], "vgs")]

    def related(self, line, p):
        return bool(re.search(r"fdisk|partprobe|pvcreate|vgextend|lvextend|resize2fs|xfs_growfs|lsblk|\bdf\b|\b[pvl]vs\b", line))


# ====================================================================== M11
class M11(Mission):
    num, titre, etape = 11, "Pare-feu iptables lancé au démarrage", 11

    def enonce(self, p):
        return ("Écrivez un script qui configure iptables pour n'autoriser en entrée QUE les ports %s (tcp). "
                "Ce script doit être lancé automatiquement au démarrage par un service systemd (%s)."
                % (ports_txt(p), p["ipt"]["target"]))

    def candidates(self, m):
        res = []
        for name in C.custom_services(m):
            info = C.service_info(m, name)
            if info["script"]:
                res.append((name, info))
        return res

    def check(self, m, p, sh=None):
        from .commands.systeme import evaluate, changed_on_disk
        r = Result()
        cands = self.candidates(m)
        best = None
        best_s = -1
        for name, info in cands:
            s = (p["ipt"]["target"] in info["wanted"]) + bool(m.unit_enabled_targets(name)) + bool(m.fs.isfile(info["script"]))
            if s > best_s:
                best, best_s = (name, info), s
        if not best:
            r.add(1, False, "", "aucun service dans /etc/systemd/system/ ne lance un script (ExecStart=)")
            return r
        name, info = best
        script = info["script"]
        sn = m.fs.get(script)
        r.add(0.15, bool(sn and sn["t"] == "f" and sn["m"] & 0o111), "script %s exécutable" % script,
              "le script %s %s" % (script, "n'existe pas" if not sn else "n'est pas exécutable (chmod +x)"))
        # simulation du script sur une copie de la machine
        allowed_ok = False
        detail = "script absent"
        if sn and sn["t"] == "f":
            from .shell import Shell
            clone = m.clone()
            clone.iptables = clone.empty_iptables()
            tsh = Shell(clone, write=lambda s: None, ask=lambda pr="": "n", assist=False)
            tsh.reset_sessions(quiet=True)
            try:
                tsh.run_script(script)
            except Exception:
                pass
            ipt = clone.iptables
            want = set(p["ipt"]["ports"])
            bad = []
            for port in sorted(want | {21, 22, 23, 25, 80, 443, 2049, 3306, 8080}):
                res = evaluate(ipt, {"proto": "tcp", "dport": port, "state": "NEW", "iface": IFACE, "src": "192.168.0.50"})
                if (port in want) != (res == "ACCEPT"):
                    bad.append("port %d %s" % (port, "bloqué" if port in want else "autorisé"))
            udp = evaluate(ipt, {"proto": "udp", "dport": 53, "state": "NEW", "iface": IFACE, "src": "192.168.0.50"})
            if udp == "ACCEPT":
                bad.append("udp autorisé")
            allowed_ok = not bad
            detail = ", ".join(bad)
            if bad and ipt["policy"]["INPUT"] == "ACCEPT" and not any(x["target"] in ("DROP", "REJECT") for x in ipt["rules"]["INPUT"]):
                detail += " (politique INPUT encore ACCEPT : iptables -P INPUT DROP)"
        r.add(0.35, allowed_ok, "seuls les ports %s sont autorisés" % ports_txt(p), "règles iptables incorrectes : %s" % detail)
        r.add(0.15, p["ipt"]["target"] in info["wanted"], "WantedBy=%s" % p["ipt"]["target"],
              "WantedBy=%s attendu (trouvé : %s)" % (p["ipt"]["target"], " ".join(info["wanted"]) or "aucun [Install]"))
        en = m.unit_enabled_targets(name)
        r.add(0.2, p["ipt"]["target"] in en, "service %s activé (enable)" % name, "service %s non activé pour %s (systemctl enable %s)"
              % (name, p["ipt"]["target"], name))
        reloaded = not changed_on_disk(m, name) and name in m.systemd["loaded"]
        r.add(0.15, reloaded, "systemd a relu le fichier (daemon-reload)", "systemctl daemon-reload n'a pas été fait après la dernière modification")
        return r

    def script_lines(self, p):
        res = ["#!/bin/bash", "iptables -F", "iptables -P INPUT DROP", "iptables -A INPUT -i lo -j ACCEPT",
               "iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT"]
        for port in p["ipt"]["ports"]:
            res.append("iptables -A INPUT -p tcp --dport %d -j ACCEPT" % port)
        return res

    def unit_lines(self, p):
        return ["[Unit]", "Description=Pare-feu iptables de l'examen", "After=network.target", "", "[Service]",
                "Type=oneshot", "ExecStart=/root/firewall.sh", "RemainAfterExit=yes", "", "[Install]",
                "WantedBy=%s" % p["ipt"]["target"]]

    def hints(self, p):
        return ["Notion : scripts bash + iptables (étape 11) et services systemd (étape 10).",
                "Script : #!/bin/bash, iptables -F, -P INPUT DROP, -A INPUT ... -j ACCEPT ; chmod +x ; fichier .service avec ExecStart et WantedBy ; daemon-reload ; enable.",
                "nano /root/firewall.sh ; chmod +x /root/firewall.sh ; nano /etc/systemd/system/firewall.service "
                "(ExecStart=/root/firewall.sh, WantedBy=%s) ; systemctl daemon-reload ; systemctl enable firewall" % p["ipt"]["target"]]

    def pourquoi(self, p):
        return ("Les règles iptables tapées à la main disparaissent au redémarrage. On les met donc dans un script, "
                "lancé à chaque démarrage par un service systemd. Politique DROP = tout est interdit sauf ce qu'on "
                "autorise explicitement (ici FTP=21 et SSH=22).")

    def solution(self, m, p):
        return [("nano /root/firewall.sh", ["a " + l for l in self.script_lines(p)] + ["wq"], "le script : tout bloquer sauf les ports demandés"),
                ("chmod +x /root/firewall.sh", [], "le rend exécutable"),
                ("nano /etc/systemd/system/firewall.service", ["a " + l for l in self.unit_lines(p)] + ["wq"],
                 "le service : ExecStart = script, WantedBy = cible de démarrage"),
                ("systemctl daemon-reload", [], "systemd relit ses fichiers"),
                ("systemctl enable --now firewall", [], "activé au démarrage + lancé tout de suite"),
                ("iptables -L -n", [], "vérification")]

    def preuves(self, p):
        return [("Prouve-moi que le service se lancera au démarrage.", [r"systemctl\s+(is-enabled|status)", r"ls.*wants"], "systemctl is-enabled firewall"),
                ("Montre-moi les règles actives.", [r"iptables\s+-[a-zA-Z]*L", r"iptables\s+-S", r"iptables-save"], "iptables -L -n")]

    def related(self, line, p):
        return bool(re.search(r"iptables|systemctl|\.service|firewall|\.sh\b", line))


# ====================================================================== M12
class M12(Mission):
    num, titre, etape = 12, "Commande qui trouve les fichiers SUID", 3

    def enonce(self, p):
        return "Écrivez dans le fichier %s la commande qui permet de trouver tous les fichiers SUID du système." % p["suid_file"]

    def check(self, m, p, sh=None):
        r = Result()
        c = C.read(m, p["suid_file"])
        if c is None:
            r.add(1, False, "", "%s n'existe pas" % p["suid_file"])
            return r
        ok = bool(re.search(r"find\s+/\s.*-perm\s+(-4000|/4000|-u[=+]s|/u[=+]s|-04000)", c))
        msg = "la commande find / -perm -4000 n'est pas dans %s" % p["suid_file"]
        if re.search(r"-perm\s+4000", c):
            msg += " (sans tiret, -perm 4000 cherche EXACTEMENT 4000 : il faut -4000)"
        elif c.strip().startswith("/usr"):
            msg += " (tu as écrit le RÉSULTAT, pas la COMMANDE)"
        r.add(1, ok, "la commande est bien écrite dans %s" % p["suid_file"], msg)
        return r

    def hints(self, p):
        return ["Notion : bit SUID et commande find (étape 3).",
                "find avec -perm -4000 ; écris la COMMANDE (pas son résultat) dans le fichier avec echo.",
                "echo 'find / -perm -4000 2>/dev/null' > %s" % p["suid_file"]]

    def pourquoi(self, p):
        return ("Un programme SUID s'exécute avec les droits de son propriétaire (souvent root) : passwd par exemple. "
                "C'est nécessaire mais dangereux ; un admin vérifie régulièrement la liste pour détecter un SUID suspect.")

    def solution(self, m, p):
        return [("find / -perm -4000 2>/dev/null", [], "test : -4000 = au moins le bit SUID ; 2>/dev/null cache les erreurs"),
                ("echo 'find / -perm -4000 2>/dev/null' > %s" % p["suid_file"], [], "les apostrophes empêchent d'exécuter la commande"),
                ("cat %s" % p["suid_file"], [], "vérification")]

    def preuves(self, p):
        return [("Lance la commande et montre-moi un fichier SUID.", [r"find\s+/.*-perm"], "find / -perm -4000 2>/dev/null")]

    def related(self, line, p):
        return "find" in line or p["suid_file"] in line


# ====================================================================== M13
class M13(Mission):
    num, titre, etape = 13, "/boot en lecture seule", 6

    def enonce(self, p):
        return "Montez /boot en lecture seule, de manière permanente et immédiate (sans redémarrer)."

    def check(self, m, p, sh=None):
        from .commands.stockage import fstab_for
        r = Result()
        e = fstab_for(m, "/boot")
        r.add(0.5, bool(e and "ro" in e["opts"]), "option ro dans /etc/fstab pour /boot (permanent)",
              "pas de « ro » sur la ligne /boot de /etc/fstab")
        info = m.mounts.get("/boot")
        r.add(0.5, bool(info and "ro" in info["opts"]), "/boot actuellement monté en ro",
              "/boot n'est pas remonté en lecture seule (mount -o remount,ro /boot)")
        return r

    def hints(self, p):
        return ["Notion : /etc/fstab et options de montage (étape 6).",
                "Remplacer defaults par ro sur la ligne /boot, puis remonter sans redémarrer.",
                "nano /etc/fstab (… /boot xfs ro 0 0) ; mount -o remount,ro /boot"]

    def pourquoi(self, p):
        return ("/boot contient le noyau : le monter en lecture seule empêche un pirate (ou une erreur) de le "
                "modifier. fstab rend le réglage permanent ; remount l'applique tout de suite.")

    def solution(self, m, p):
        lines_ = (C.read(m, "/etc/fstab") or "").split("\n")
        s = []
        for i, l in enumerate(lines_, 1):
            f = l.split()
            if len(f) >= 4 and f[1] == "/boot" and not l.strip().startswith("#"):
                f[3] = "ro"
                s.append(("nano /etc/fstab", ["r %d %s" % (i, " ".join(f)), "wq"], "defaults → ro sur la ligne /boot"))
        s += [("mount -o remount,ro /boot", [], "applique immédiatement"),
              ("mount | grep boot", [], "vérification : (ro,...)")]
        return s

    def preuves(self, p):
        return [("Prouve-moi que /boot est en lecture seule.", [r"\bmount\b", r"findmnt", r"touch\s+/boot"], "mount | grep boot")]

    def related(self, line, p):
        return "/boot" in line or "fstab" in line


MISSIONS = {m.num: m for m in (M1(), M2(), M3(), M4(), M5(), M6(), M7(), M8(), M9(), M10(), M11(), M12(), M13())}


def classify(line, p, nums):
    """Devine la mission concernée par une commande (pour le temps passé par question)."""
    for n in nums:
        if MISSIONS[n].related(line, p):
            return n
    return None


def run_solution(sh, mission, p, quiet=True):
    """Rejoue la solution d'une mission dans le shell (tests, démonstration)."""
    for cmd, inputs, comment in mission.solution(sh.m, p):
        sh.feed(list(inputs))
        sh.run_line(cmd)
