"""Fonctions d'inspection de l'état de la machine, utilisées par la correction."""
import re
import shlex

from .fs import FSError
from .machine import parse_unit


class Result(object):
    """Résultat de correction d'une question."""

    def __init__(self):
        self.parts = []          # (poids, ok, message)
        self.notes = []          # remarques sans impact sur la note
        self.override = None

    def add(self, weight, ok, msg_ok, msg_ko=None):
        self.parts.append((weight, bool(ok), msg_ok if ok else (msg_ko or msg_ok)))
        return ok

    def note(self, msg):
        self.notes.append(msg)

    @property
    def score(self):
        if self.override is not None:
            return self.override
        total = sum(w for w, ok, msg in self.parts)
        if not total:
            return 0.0
        return sum(w for w, ok, msg in self.parts if ok) / float(total)

    @property
    def status(self):
        s = self.score
        if s >= 0.999:
            return "ok"
        if s <= 0.001:
            return "ko"
        return "partiel"

    def manquants(self):
        return [msg for w, ok, msg in self.parts if not ok]

    def reussis(self):
        return [msg for w, ok, msg in self.parts if ok]


# ------------------------------------------------------------------ fichiers
def node(m, path):
    return m.fs.get(path)


def read(m, path):
    try:
        return m.fs.read(path)
    except FSError:
        return None


def lines(m, path):
    c = read(m, path)
    if c is None:
        return []
    return [l for l in c.split("\n")]


def perm(m, path):
    n = m.fs.get(path)
    return None if n is None else n["m"] & 0o7777


# ------------------------------------------------------------------ utilisateurs
def shadow_row(m, user):
    return m.shadow().get(user)


def has_password(m, user):
    r = shadow_row(m, user)
    return bool(r and r[1].startswith("$6$"))


def effective_members(m, gname):
    g = m.group(gname)
    if not g:
        return set()
    res = set(g["members"])
    for u in m.users():
        if u["gid"] == g["gid"]:
            res.add(u["name"])
    return res


# ------------------------------------------------------------------ alias
def aliases_in_text(text):
    """Retourne {nom: commande} pour les lignes « alias nom='cmd' »."""
    res = {}
    for raw in (text or "").split("\n"):
        line = raw.strip()
        if not line.startswith("alias "):
            continue
        try:
            toks = shlex.split(line[6:])
        except ValueError:
            continue
        for t in toks:
            if "=" in t:
                k, v = t.split("=", 1)
                res[k] = v
    return res


def norm_cmd(c):
    return re.sub(r"\s+", " ", (c or "").strip())


# ------------------------------------------------------------------ cron
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DAYS = "sun mon tue wed thu fri sat".split()


def field_values(expr, lo, hi, names=None):
    """Ensemble des valeurs décrites par un champ cron ; None si invalide."""
    vals = set()
    try:
        for item in expr.split(","):
            step = 1
            has_step = False
            if "/" in item:
                item, s = item.split("/", 1)
                step = int(s)
                has_step = True
            if item == "*":
                a, b = lo, hi
            elif "-" in item:
                x, y = item.split("-", 1)
                a, b = _num(x, names, lo), _num(y, names, lo)
            else:
                a = _num(item, names, lo)
                b = hi if has_step else a
            vals.update(range(a, b + 1, step))
    except (ValueError, IndexError):
        return None
    return vals


def _num(x, names, lo):
    x = x.lower()
    if names and x in names:
        return names.index(x) + lo
    return int(x)


def cron_entries(m):
    """Liste de (source, minute, heure, jdm, mois, jds, commande) pour root."""
    res = []
    for src, system in (("/var/spool/cron/root", False), ("/etc/crontab", True)):
        for l in lines(m, src):
            s = l.strip()
            if not s or s.startswith("#") or re.match(r"^[A-Za-z_]+\s*=", s) or s.startswith("@"):
                continue
            parts = s.split(None, 6 if system else 5)
            if len(parts) < (7 if system else 6):
                continue
            if system:
                cmd = parts[6]
            else:
                cmd = parts[5]
            res.append((src, parts[0], parts[1], parts[2], parts[3], parts[4], cmd))
    d = m.fs.get("/etc/cron.d")
    for name in (d["k"] if d else {}):
        for l in lines(m, "/etc/cron.d/" + name):
            parts = l.split(None, 6)
            if len(parts) == 7 and not l.strip().startswith("#"):
                res.append(("/etc/cron.d/" + name,) + tuple(parts[:5]) + (parts[6],))
    return res


# ------------------------------------------------------------------ systemd
def custom_services(m):
    d = m.fs.get("/etc/systemd/system")
    res = []
    for name, n in (d["k"].items() if d else []):
        if name.endswith(".service") and n["t"] == "f":
            res.append(name)
    return sorted(res)


def service_info(m, name):
    c = read(m, "/etc/systemd/system/" + name) or ""
    u = parse_unit(c)
    execs = u.get("Service", {}).get("ExecStart", [])
    wanted = []
    for v in u.get("Install", {}).get("WantedBy", []):
        wanted.extend(v.split())
    script = None
    if execs:
        parts = shlex.split(execs[-1].lstrip("-@+!"))
        if parts and parts[0].rsplit("/", 1)[-1] in ("bash", "sh") and len(parts) > 1:
            script = parts[1]
        elif parts:
            script = parts[0]
    return {"content": c, "exec": execs, "wanted": wanted, "script": script}
