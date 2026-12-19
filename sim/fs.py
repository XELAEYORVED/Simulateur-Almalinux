"""Faux système de fichiers en mémoire, avec droits Unix.

Un noeud est un dict sérialisable en JSON :
    t  : 'd' (dossier), 'f' (fichier), 'l' (lien symbolique), 'b' (bloc)
    m  : mode (droits + bits spéciaux, ex. 0o1777)
    u  : uid propriétaire
    g  : gid groupe
    c  : contenu (fichier) ou cible (lien)
    k  : enfants (dossier) {nom: noeud}
    mt : date de modification (timestamp)
"""
import time

S_ISUID = 0o4000
S_ISGID = 0o2000
S_ISVTX = 0o1000


class FSError(Exception):
    def __init__(self, msg):
        Exception.__init__(self, msg)
        self.msg = msg


def new_node(t, mode, uid=0, gid=0, content=""):
    n = {"t": t, "m": mode, "u": uid, "g": gid, "mt": time.time()}
    if t == "d":
        n["k"] = {}
    else:
        n["c"] = content
    return n


class Cred(object):
    """Identité d'un processus : uid et liste des gid."""

    def __init__(self, uid=0, gids=(0,)):
        self.uid = uid
        self.gids = list(gids)

    @property
    def root(self):
        return self.uid == 0


ROOT = Cred(0, [0])


def norm(path, cwd="/"):
    if not path:
        return cwd
    if not path.startswith("/"):
        path = cwd.rstrip("/") + "/" + path
    parts = []
    for p in path.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            if parts:
                parts.pop()
        else:
            parts.append(p)
    return "/" + "/".join(parts)


def split(path):
    path = norm(path)
    if path == "/":
        return "/", ""
    i = path.rfind("/")
    return (path[:i] or "/"), path[i + 1:]


def can(node, cred, want):
    """want parmi 'r', 'w', 'x'."""
    if cred is None or cred.root:
        if want == "x" and node["t"] == "f":
            return bool(node["m"] & 0o111)
        return True
    bit = {"r": 4, "w": 2, "x": 1}[want]
    m = node["m"]
    if cred.uid == node["u"]:
        return bool((m >> 6) & bit)
    if node["g"] in cred.gids:
        return bool((m >> 3) & bit)
    return bool(m & bit)


def size_of(node):
    if node["t"] == "d":
        return 4096
    if node["t"] == "l":
        return len(node["c"])
    if node["t"] == "b":
        return 0
    return len(node["c"].encode("utf-8"))


class FS(object):
    def __init__(self, root=None):
        self.root = root if root is not None else new_node("d", 0o555)
        # crochets installés par la machine
        self.readonly_hook = None   # f(path) -> bool
        self.quota_hook = None      # f(path, uid, new_inode) -> None ou lève FSError

    # ------------------------------------------------------------ recherche
    def _walk_to(self, path, cred=None, follow_last=True, depth=0):
        """Retourne le noeud ou None. Vérifie le droit de traverser (x)."""
        if depth > 20:
            raise FSError("Too many levels of symbolic links")
        path = norm(path)
        node = self.root
        if path == "/":
            return node
        parts = path.strip("/").split("/")
        cur = ""
        for i, p in enumerate(parts):
            if node["t"] != "d":
                raise FSError("Not a directory")
            if not can(node, cred, "x"):
                raise FSError("Permission denied")
            child = node["k"].get(p)
            if child is None:
                return None
            cur = cur + "/" + p
            last = i == len(parts) - 1
            if child["t"] == "l" and (follow_last or not last):
                target = norm(child["c"], split(cur)[0])
                rest = "/".join(parts[i + 1:])
                full = target + ("/" + rest if rest else "")
                return self._walk_to(full, cred, follow_last, depth + 1)
            node = child
        return node

    def get(self, path, cred=None, follow=True):
        try:
            return self._walk_to(path, cred, follow)
        except FSError:
            return None

    def stat(self, path, cred=None, follow=True):
        n = self._walk_to(path, cred, follow)
        if n is None:
            raise FSError("No such file or directory")
        return n

    def exists(self, path):
        return self.get(path) is not None

    def isdir(self, path):
        n = self.get(path)
        return n is not None and n["t"] == "d"

    def isfile(self, path):
        n = self.get(path)
        return n is not None and n["t"] == "f"

    def realpath(self, path, depth=0):
        """Résout les liens symboliques du chemin."""
        path = norm(path)
        if depth > 20 or path == "/":
            return path
        parts = path.strip("/").split("/")
        cur = "/"
        for i, p in enumerate(parts):
            nxt = norm(p, cur)
            n = self.get(nxt, follow=False)
            if n is not None and n["t"] == "l":
                nxt = self.realpath(norm(n["c"], cur), depth + 1)
            cur = nxt
        return cur

    # ------------------------------------------------------------ lecture
    def read(self, path, cred=None):
        n = self.stat(path, cred)
        if n["t"] == "d":
            raise FSError("Is a directory")
        if not can(n, cred, "r"):
            raise FSError("Permission denied")
        return n.get("c", "")

    def listdir(self, path, cred=None):
        n = self.stat(path, cred)
        if n["t"] != "d":
            raise FSError("Not a directory")
        if not can(n, cred, "r"):
            raise FSError("Permission denied")
        return sorted(n["k"].keys())

    # ------------------------------------------------------------ écriture
    def _check_ro(self, path):
        if self.readonly_hook and self.readonly_hook(norm(path)):
            raise FSError("Read-only file system")

    def _parent(self, path, cred):
        d, name = split(path)
        parent = self._walk_to(d, cred)
        if parent is None:
            raise FSError("No such file or directory")
        if parent["t"] != "d":
            raise FSError("Not a directory")
        return parent, name

    def write(self, path, content, cred=None, append=False, mode=0o644, uid=None, gid=None):
        path = self.realpath(path)
        n = self._walk_to(path, cred)
        if n is not None:
            if n["t"] == "d":
                raise FSError("Is a directory")
            if not can(n, cred, "w"):
                raise FSError("Permission denied")
            self._check_ro(path)
            n["c"] = (n["c"] + content) if append else content
            n["mt"] = time.time()
            return n
        parent, name = self._parent(path, cred)
        if not can(parent, cred, "w") or not can(parent, cred, "x"):
            raise FSError("Permission denied")
        self._check_ro(path)
        u = uid if uid is not None else (cred.uid if cred else 0)
        g = gid if gid is not None else (cred.gids[0] if cred else 0)
        if self.quota_hook:
            self.quota_hook(path, u, True)
        if parent["m"] & S_ISGID:
            g = parent["g"]
        n = new_node("f", mode, u, g, content)
        parent["k"][name] = n
        parent["mt"] = time.time()
        return n

    def mkdir(self, path, cred=None, mode=0o755, uid=None, gid=None, parents=False):
        path = norm(path)
        if parents:
            cur = ""
            created = None
            for p in path.strip("/").split("/"):
                cur = cur + "/" + p
                n = self._walk_to(cur, cred)
                if n is None:
                    created = self.mkdir(cur, cred, mode, uid, gid, False)
                elif n["t"] != "d":
                    raise FSError("Not a directory")
            return created
        if self._walk_to(path, cred, follow_last=False) is not None:
            raise FSError("File exists")
        parent, name = self._parent(path, cred)
        if not can(parent, cred, "w") or not can(parent, cred, "x"):
            raise FSError("Permission denied")
        self._check_ro(path)
        u = uid if uid is not None else (cred.uid if cred else 0)
        g = gid if gid is not None else (cred.gids[0] if cred else 0)
        if self.quota_hook:
            self.quota_hook(path, u, True)
        if parent["m"] & S_ISGID:
            g = parent["g"]
            mode |= S_ISGID
        n = new_node("d", mode, u, g)
        parent["k"][name] = n
        return n

    def symlink(self, target, path, uid=0, gid=0):
        parent, name = self._parent(path, None)
        if name in parent["k"]:
            raise FSError("File exists")
        n = new_node("l", 0o777, uid, gid, target)
        parent["k"][name] = n
        return n

    def _can_delete(self, parent, child, cred):
        if cred is None or cred.root:
            return True
        if not (can(parent, cred, "w") and can(parent, cred, "x")):
            return False
        if parent["m"] & S_ISVTX:
            return cred.uid in (child["u"], parent["u"])
        return True

    def remove(self, path, cred=None, recursive=False):
        path = norm(path)
        if path == "/":
            raise FSError("Device or resource busy")
        parent, name = self._parent(path, cred)
        child = parent["k"].get(name)
        if child is None:
            raise FSError("No such file or directory")
        if child["t"] == "d" and not recursive:
            raise FSError("Is a directory")
        if not self._can_delete(parent, child, cred):
            raise FSError("Operation not permitted" if parent["m"] & S_ISVTX and can(parent, cred, "w") else "Permission denied")
        self._check_ro(path)
        if child["t"] == "d" and recursive and cred is not None and not cred.root:
            for sub in list(child["k"].keys()):
                self.remove(path + "/" + sub, cred, True)
        del parent["k"][name]

    def rmdir(self, path, cred=None):
        n = self.stat(path, cred, follow=False)
        if n["t"] != "d":
            raise FSError("Not a directory")
        if n["k"]:
            raise FSError("Directory not empty")
        self.remove(path, cred, recursive=True)

    def rename(self, src, dst, cred=None):
        src = norm(src)
        dst = norm(dst)
        sp, sname = self._parent(src, cred)
        node = sp["k"].get(sname)
        if node is None:
            raise FSError("No such file or directory")
        if not self._can_delete(sp, node, cred):
            raise FSError("Permission denied")
        d = self.get(dst)
        if d is not None and d["t"] == "d":
            dst = dst.rstrip("/") + "/" + sname
        if (dst + "/").startswith(src + "/"):
            raise FSError("Invalid argument")
        dp, dname = self._parent(dst, cred)
        if not can(dp, cred, "w"):
            raise FSError("Permission denied")
        self._check_ro(dst)
        del sp["k"][sname]
        dp["k"][dname] = node
        return dst

    # ------------------------------------------------------------ parcours
    def walk(self, path="/", cred=None, errors=None):
        """Génère (chemin, noeud) en profondeur ; les dossiers illisibles vont dans errors."""
        start = self.get(path, follow=True)
        if start is None:
            return
        stack = [(norm(path), start)]
        while stack:
            p, n = stack.pop()
            yield p, n
            if n["t"] == "d":
                if not can(n, cred, "r") or not can(n, cred, "x"):
                    if errors is not None:
                        errors.append(p)
                    continue
                for name in sorted(n["k"].keys(), reverse=True):
                    child = n["k"][name]
                    stack.append(((p.rstrip("/") + "/" + name), child))
