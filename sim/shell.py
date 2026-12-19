"""Interpréteur de type bash : découpage, expansions, pipes, redirections, alias, scripts."""
import difflib
import fnmatch
import getpass
import re
import shlex
import sys
import time

from .fs import FSError, norm, can
from . import ui


class ParseError(Exception):
    pass


class ExitShell(Exception):
    def __init__(self, code=0):
        Exception.__init__(self)
        self.code = code


class Session(object):
    """Un niveau de shell (root, puis éventuellement su - user1...)."""

    def __init__(self, user, cwd, env=None, aliases=None):
        self.user = user
        self.cwd = cwd
        self.env = env or {}
        self.aliases = aliases if aliases is not None else {}
        self.oldpwd = cwd


OPS = ["2>&1", "2>>", "1>>", "&>>", "&&", "||", ">>", "2>", "1>", "&>", "|", ";", ">", "<", "&"]
REDIR_OPS = {">", ">>", "<", "2>", "2>>", "1>", "1>>", "&>", "&>>", "2>&1"}


class Ctx(object):
    """Contexte d'exécution passé à chaque commande."""

    def __init__(self, sh, argv, stdin):
        self.sh = sh
        self.m = sh.m
        self.argv = argv
        self.name = argv[0]
        self.args = argv[1:]
        self.stdin = stdin
        self._out = []

    # sortie
    def out(self, s="", end="\n"):
        self._out.append(s + end)

    def err(self, s):
        self.sh.emit_err(s.rstrip("\n") + "\n")

    def output(self):
        return "".join(self._out)

    # identité
    @property
    def user(self):
        return self.sh.session.user

    @property
    def cred(self):
        return self.sh.cred()

    @property
    def is_root(self):
        return self.sh.cred().uid == 0

    @property
    def cwd(self):
        return self.sh.session.cwd

    def path(self, p):
        return norm(self.sh.expand_tilde(p), self.sh.session.cwd)

    # interaction
    def ask(self, prompt=""):
        return self.sh.ask(prompt)

    def ask_secret(self, prompt=""):
        return self.sh.ask_secret(prompt)

    def say(self, s, end="\n"):
        """Écrit directement sur le terminal (prompts interactifs)."""
        self.sh.write(s + end)

    def auto_help(self, msg):
        """Message d'aide pédagogique (seulement si l'assistance est active)."""
        self.sh.help_msg(msg)


class Shell(object):
    def __init__(self, machine, write=None, ask=None, ask_secret=None, assist=True):
        self.m = machine
        self.write = write or self._stdout_write
        self._ask = ask
        self._ask_secret = ask_secret
        self.assist = assist          # messages d'aide pédagogiques
        self.sessions = [Session("root", "/root")]
        self.history = []
        self.status = 0
        self.err_stack = []           # redirections de stderr en cours
        self.alias_depth = 0
        self.help_messages = []       # messages d'aide émis (pour les tests)
        self.listeners = []           # fonctions appelées après chaque commande
        self.clear_requested = False
        self.queue = []               # réponses pré-enregistrées (solutions, tests)
        self.login_output = ""
        from . import commands        # enregistre toutes les commandes
        self.commands = commands.REGISTRY

    # ------------------------------------------------------------ E/S
    @staticmethod
    def _stdout_write(s):
        sys.stdout.write(s)
        sys.stdout.flush()

    def feed(self, answers):
        self.queue.extend(answers)

    def ask(self, prompt=""):
        if self.queue:
            v = self.queue.pop(0)
            self.write(prompt + v + "\n")
            return v
        if self._ask:
            return self._ask(prompt)
        return input(prompt)

    def ask_secret(self, prompt=""):
        if self.queue:
            v = self.queue.pop(0)
            self.write(prompt + "\n")
            return v
        if self._ask_secret:
            return self._ask_secret(prompt)
        if self._ask:
            return self._ask(prompt)
        try:
            return getpass.getpass(prompt)
        except Exception:
            return input(prompt)

    def emit_err(self, s):
        target = self.err_stack[-1] if self.err_stack else TTY
        if target is DEVNULL:
            return
        if target is TTY:
            self.write(s)
            return
        target.append(s)

    def help_msg(self, msg):
        self.help_messages.append(msg)
        if self.assist:
            self.write(ui.yellow("💡 Aide : " + msg) + "\n")

    # ------------------------------------------------------------ sessions
    @property
    def session(self):
        return self.sessions[-1]

    def cred(self):
        return self.m.cred(self.session.user)

    def home_of(self, user):
        u = self.m.user(user)
        return u["home"] if u else "/"

    def prompt(self):
        s = self.session
        home = self.home_of(s.user)
        if s.cwd == home:
            w = "~"
        elif s.cwd == "/":
            w = "/"
        else:
            w = s.cwd.rstrip("/").split("/")[-1]
        sign = "#" if self.cred().uid == 0 else "$"
        if self.m.boot.get("emergency"):
            return "[root@%s %s]# " % ("alma", w) if sign == "#" else "$ "
        return "[%s@alma %s]%s " % (s.user, w, sign)

    def login(self, user, quiet=False):
        """Ouvre un shell de connexion (comme su - user) et lit ~/.bash_profile."""
        home = self.home_of(user)
        cwd = home if self.m.fs.isdir(home) else "/"
        sess = Session(user, cwd, {"HOME": home, "USER": user, "LOGNAME": user, "SHELL": "/bin/bash",
                                   "PATH": "/usr/local/bin:/usr/bin:/usr/local/sbin:/usr/sbin",
                                   "HOSTNAME": "alma"})
        self.sessions.append(sess)
        for f in (home + "/.bash_profile", home + "/.bashrc"):
            if self.m.fs.isfile(f):
                try:
                    self.source(f, quiet=quiet)
                except ExitShell:
                    pass
                break

    def reset_sessions(self, quiet=True):
        self.sessions = []
        self.login("root", quiet=quiet)

    # ------------------------------------------------------------ expansions
    def expand_tilde(self, w):
        if not w.startswith("~"):
            return w
        rest = w[1:]
        if rest == "" or rest.startswith("/"):
            return self.home_of(self.session.user) + rest
        name = rest.split("/", 1)[0]
        u = self.m.user(name)
        if u:
            return u["home"] + rest[len(name):]
        return w

    def getvar(self, name):
        s = self.session
        if name == "?":
            return str(self.status)
        if name == "$":
            return "4242"
        if name in s.env:
            return s.env[name]
        if name == "PWD":
            return s.cwd
        if name == "UID":
            return str(self.cred().uid)
        if name == "RANDOM":
            return "12345"
        return ""

    def cmd_subst(self, inner):
        out = self.capture(inner)
        return out.rstrip("\n")

    def _expand_dollar(self, line, i):
        """line[i] == '$'. Retourne (texte, nouvel_index)."""
        n = len(line)
        if i + 1 < n and line[i + 1] == "(":
            depth = 0
            j = i + 1
            while j < n:
                if line[j] == "(":
                    depth += 1
                elif line[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if j >= n:
                raise ParseError("unexpected EOF while looking for matching `)'")
            return self.cmd_subst(line[i + 2:j]), j + 1
        if i + 1 < n and line[i + 1] == "{":
            j = line.find("}", i + 2)
            if j < 0:
                raise ParseError("bad substitution")
            return self.getvar(line[i + 2:j]), j + 1
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*|[0-9?$#@*]", line[i + 1:])
        if not m:
            return "$", i + 1
        return self.getvar(m.group(0)), i + 1 + len(m.group(0))

    def tokenize(self, line):
        tokens = []
        buf = []
        meta = {"in": False, "quoted": False, "glob": False, "tilde": False, "brace": False}
        i = 0
        n = len(line)

        def flush():
            if meta["in"]:
                tokens.append(("w", "".join(buf), dict(meta)))
            del buf[:]
            meta.update({"in": False, "quoted": False, "glob": False, "tilde": False, "brace": False})

        while i < n:
            c = line[i]
            if c in " \t\n":
                flush()
                i += 1
                continue
            if c == "#" and not meta["in"]:
                break
            if c == "'":
                j = line.find("'", i + 1)
                if j < 0:
                    raise ParseError("unexpected EOF while looking for matching `''")
                buf.append(line[i + 1:j])
                meta["in"] = meta["quoted"] = True
                i = j + 1
                continue
            if c == '"':
                j = i + 1
                part = []
                while True:
                    if j >= n:
                        raise ParseError("unexpected EOF while looking for matching `\"'")
                    d = line[j]
                    if d == '"':
                        break
                    if d == "\\" and j + 1 < n and line[j + 1] in '"\\$`':
                        part.append(line[j + 1])
                        j += 2
                        continue
                    if d == "$":
                        txt, j = self._expand_dollar(line, j)
                        part.append(txt)
                        continue
                    if d == "`":
                        k = line.find("`", j + 1)
                        if k < 0:
                            raise ParseError("unexpected EOF while looking for matching ``'")
                        part.append(self.cmd_subst(line[j + 1:k]))
                        j = k + 1
                        continue
                    part.append(d)
                    j += 1
                buf.append("".join(part))
                meta["in"] = meta["quoted"] = True
                i = j + 1
                continue
            if c == "\\":
                if i + 1 < n:
                    buf.append(line[i + 1])
                meta["in"] = meta["quoted"] = True
                i += 2
                continue
            if c == "$":
                txt, i = self._expand_dollar(line, i)
                buf.append(txt)
                meta["in"] = True
                continue
            if c == "`":
                k = line.find("`", i + 1)
                if k < 0:
                    raise ParseError("unexpected EOF while looking for matching ``'")
                buf.append(self.cmd_subst(line[i + 1:k]))
                meta["in"] = True
                i = k + 1
                continue
            # opérateurs
            if c in "12" and not meta["in"] and line[i + 1:i + 2] == ">":
                op = None
                for o in ("2>&1", "2>>", "1>>", "2>", "1>"):
                    if line.startswith(o, i):
                        op = o
                        break
                if op:
                    flush()
                    tokens.append(("op", op, None))
                    i += len(op)
                    continue
            if c in "|&;<>":
                flush()
                for o in OPS:
                    if o[0] in "12":
                        continue
                    if line.startswith(o, i):
                        tokens.append(("op", o, None))
                        i += len(o)
                        break
                continue
            if c in "*?[":
                meta["glob"] = True
            if c == "~" and not meta["in"]:
                meta["tilde"] = True
            if c == "{":
                meta["brace"] = True
            buf.append(c)
            meta["in"] = True
            i += 1
        flush()
        return tokens

    def expand_word(self, text, meta):
        words = [text]
        if meta["brace"] and not meta["quoted"]:
            words = brace_expand(text)
        res = []
        for w in words:
            if meta["tilde"]:
                w = self.expand_tilde(w)
            if meta["glob"] and not meta["quoted"]:
                matches = self.glob(w)
                if matches:
                    res.extend(matches)
                    continue
            res.append(w)
        return res

    def glob(self, pattern):
        absolute = pattern.startswith("/")
        base = "/" if absolute else self.session.cwd
        parts = [p for p in pattern.split("/") if p]
        results = [base]
        for idx, part in enumerate(parts):
            nxt = []
            for cur in results:
                if any(ch in part for ch in "*?["):
                    try:
                        names = self.m.fs.listdir(cur, self.cred())
                    except FSError:
                        continue
                    for nm in names:
                        if nm.startswith(".") and not part.startswith("."):
                            continue
                        if fnmatch.fnmatchcase(nm, part):
                            nxt.append(norm(nm, cur))
                else:
                    p = norm(part, cur)
                    if self.m.fs.exists(p):
                        nxt.append(p)
            results = nxt
        if not results:
            return []
        out = []
        for r in sorted(results):
            if absolute:
                out.append(r)
            else:
                rel = r[len(base.rstrip("/")) + 1:] if base != "/" else r[1:]
                out.append(rel)
        return out

    # ------------------------------------------------------------ analyse
    def parse(self, line):
        tokens = self.tokenize(line)
        seq = []           # [(connecteur, pipeline)]
        pipeline = []
        cmd = {"argv": [], "redirs": [], "assign": []}
        connector = None
        i = 0

        def end_cmd():
            if not cmd["argv"] and not cmd["assign"] and not cmd["redirs"]:
                return False
            pipeline.append(dict(cmd))
            return True

        while i < len(tokens):
            kind, val, meta = tokens[i]
            if kind == "op":
                if val in REDIR_OPS:
                    if val == "2>&1":
                        cmd["redirs"] = cmd["redirs"] + [(val, None)]
                        i += 1
                        continue
                    if i + 1 >= len(tokens) or tokens[i + 1][0] != "w":
                        raise ParseError("syntax error near unexpected token `newline'")
                    target = tokens[i + 1][1]
                    if tokens[i + 1][2]["tilde"]:
                        target = self.expand_tilde(target)
                    cmd["redirs"] = cmd["redirs"] + [(val, target)]
                    i += 2
                    continue
                if val == "|":
                    if not end_cmd():
                        raise ParseError("syntax error near unexpected token `|'")
                    cmd = {"argv": [], "redirs": [], "assign": []}
                    i += 1
                    continue
                # ; && || &
                if not end_cmd() and val in ("&&", "||"):
                    raise ParseError("syntax error near unexpected token `%s'" % val)
                if pipeline:
                    seq.append((connector, pipeline))
                pipeline = []
                cmd = {"argv": [], "redirs": [], "assign": []}
                connector = ";" if val in (";", "&") else val
                i += 1
                continue
            # mot
            if not cmd["argv"] and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", val):
                k, v = val.split("=", 1)
                cmd["assign"] = cmd["assign"] + [(k, v)]
            else:
                cmd["argv"] = cmd["argv"] + self.expand_word(val, meta)
            i += 1
        end_cmd()
        if pipeline:
            seq.append((connector, pipeline))
        return seq

    # ------------------------------------------------------------ exécution
    def run_line(self, line, stdin=None, record=True):
        """Exécute une ligne tapée. Retourne le code de retour."""
        line = line.rstrip("\n")
        if record and line.strip():
            self.history.append(line)
        try:
            seq = self.parse(line)
        except ParseError as e:
            self.emit_err("-bash: %s\n" % e)
            self.status = 2
            return 2
        status = 0
        for connector, pipeline in seq:
            if connector == "&&" and status != 0:
                continue
            if connector == "||" and status == 0:
                continue
            out, status = self.run_pipeline(pipeline, stdin)
            if out:
                self.write(out)
        self.status = status
        if record:
            for f in self.listeners:
                f(line, status)
        return status

    def capture(self, line, stdin=None):
        """Exécute et retourne la sortie standard (pour $(...))."""
        try:
            seq = self.parse(line)
        except ParseError as e:
            self.emit_err("-bash: %s\n" % e)
            return ""
        outs = []
        status = 0
        for connector, pipeline in seq:
            if connector == "&&" and status != 0:
                continue
            if connector == "||" and status == 0:
                continue
            out, status = self.run_pipeline(pipeline, stdin)
            outs.append(out)
        return "".join(outs)

    def run_pipeline(self, pipeline, stdin=None):
        data = stdin
        status = 0
        for idx, cmd in enumerate(pipeline):
            data, status = self.run_simple(cmd, data)
            if data is None:
                data = ""
        return data, status

    def _open_redirect(self, op, target):
        """Prépare une redirection de sortie ; retourne False si erreur."""
        if target == "/dev/null":
            return True
        path = norm(target, self.session.cwd)
        try:
            node = self.m.fs.get(path)
            if node is not None and node["t"] == "d":
                raise FSError("Is a directory")
            if op in (">", "1>", "2>", "&>"):
                self.m.fs.write(path, "", self.cred())
            elif node is None:
                self.m.fs.write(path, "", self.cred(), append=True)
            else:
                if not can(node, self.cred(), "w"):
                    raise FSError("Permission denied")
                if self.m.fs.readonly_hook and self.m.fs.readonly_hook(path):
                    raise FSError("Read-only file system")
        except FSError as e:
            self.emit_err("-bash: %s: %s\n" % (target, e.msg))
            return False
        return True

    def run_simple(self, cmd, stdin):
        # affectations seules : VAR=valeur
        if not cmd["argv"]:
            for k, v in cmd["assign"]:
                self.session.env[k] = v
            for op, target in cmd["redirs"]:
                if op in (">", "1>", "&>") and target:
                    self._open_redirect(op, target)
            return "", 0
        out_target = None
        out_append = False
        err_target = "tty"
        err_append = False
        merge_err = False
        for op, target in cmd["redirs"]:
            if op == "<":
                path = norm(target, self.session.cwd)
                try:
                    stdin = self.m.fs.read(path, self.cred())
                except FSError as e:
                    self.emit_err("-bash: %s: %s\n" % (target, e.msg))
                    return "", 1
            elif op in (">", ">>", "1>", "1>>"):
                if not self._open_redirect(op, target):
                    return "", 1
                out_target, out_append = target, op.endswith(">>")
            elif op in ("2>", "2>>"):
                if not self._open_redirect(op, target):
                    return "", 1
                err_target, err_append = target, op == "2>>"
            elif op in ("&>", "&>>"):
                if not self._open_redirect(op, target):
                    return "", 1
                out_target, out_append = target, op == "&>>"
                merge_err = True
            elif op == "2>&1":
                merge_err = True
        err_buf = []
        if err_target == "/dev/null":
            self.err_stack.append(DEVNULL)
        elif err_target != "tty" or merge_err:
            self.err_stack.append(err_buf)
        else:
            self.err_stack.append(self.err_stack[-1] if self.err_stack else TTY)
        try:
            out, status = self.execute(cmd["argv"], stdin, cmd["assign"])
        except ParseError as e:
            self.emit_err("-bash: %s\n" % e)
            out, status = "", 2
        finally:
            self.err_stack.pop()
        errs = "".join(err_buf)
        if merge_err:
            out = (out or "") + errs
            errs = ""
        if errs and err_target not in ("tty", "/dev/null"):
            path = norm(err_target, self.session.cwd)
            try:
                self.m.fs.write(path, errs, self.cred(), append=True)
            except FSError:
                pass
        elif errs:
            self.emit_err(errs)
        if out_target is not None:
            if out_target != "/dev/null":
                path = norm(out_target, self.session.cwd)
                try:
                    self.m.fs.write(path, out or "", self.cred(), append=True)
                except FSError as e:
                    self.emit_err("-bash: %s: %s\n" % (out_target, e.msg))
                    return "", 1
            out = ""
        return out, status

    def execute(self, argv, stdin=None, assign=None):
        name = argv[0]
        # alias
        if name in self.session.aliases and self.alias_depth < 5:
            self.alias_depth += 1
            try:
                value = self.session.aliases[name]
                line = value + "".join(" " + shlex.quote(a) for a in argv[1:])
                first = value.split()[0] if value.split() else ""
                if first == name:
                    # alias rm='rm -i' : ne pas boucler
                    saved = self.session.aliases.pop(name)
                    try:
                        out = self.capture_status(line, stdin)
                    finally:
                        self.session.aliases[name] = saved
                    return out
                return self.capture_status(line, stdin)
            finally:
                self.alias_depth -= 1
        if "/" in name:
            return self.run_path(argv, stdin)
        entry = self.commands.get(name)
        if entry is None:
            msg = "-bash: %s: command not found\n" % name
            self.emit_err(msg)
            sugg = difflib.get_close_matches(name, list(self.commands.keys()), n=1, cutoff=0.75)
            if sugg and self.assist:
                self.write(ui.dim("   (vouliez-vous dire « %s » ?)" % sugg[0]) + "\n")
            return "", 127
        if entry.package and entry.package not in self.m.packages:
            self.emit_err("-bash: %s: command not found\n" % name)
            if self.assist:
                self.help_msg("la commande %s fait partie du paquet « %s » : installe-le avec « dnf install %s »."
                              % (name, entry.package, entry.package))
            return "", 127
        if entry.root and self.cred().uid != 0:
            self.emit_err("%s: Permission denied.\n" % name)
            if self.assist:
                self.help_msg("cette commande demande les droits root : tape « exit » pour revenir à root.")
            return "", 1
        ctx = Ctx(self, argv, stdin)
        try:
            status = entry.func(ctx)
        except ExitShell:
            raise
        except FSError as e:
            ctx.err("%s: %s" % (name, e.msg))
            status = 1
        except (KeyboardInterrupt, EOFError):
            self.write("^C\n")
            status = 130
        return ctx.output(), (status or 0)

    def capture_status(self, line, stdin=None):
        seq = self.parse(line)
        outs = []
        status = 0
        for connector, pipeline in seq:
            if connector == "&&" and status != 0:
                continue
            if connector == "||" and status == 0:
                continue
            out, status = self.run_pipeline(pipeline, stdin)
            outs.append(out)
        return "".join(outs), status

    # ------------------------------------------------------------ scripts
    def run_path(self, argv, stdin):
        path = norm(self.expand_tilde(argv[0]), self.session.cwd)
        node = self.m.fs.get(path)
        if node is None:
            self.emit_err("-bash: %s: No such file or directory\n" % argv[0])
            return "", 127
        if node["t"] == "d":
            self.emit_err("-bash: %s: Is a directory\n" % argv[0])
            return "", 126
        base = path.rsplit("/", 1)[-1]
        if path.startswith(("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/")) and base in self.commands:
            return self.execute([base] + argv[1:], stdin)
        if not can(node, self.cred(), "x"):
            self.emit_err("-bash: %s: Permission denied\n" % argv[0])
            if self.assist:
                self.help_msg("le script n'est pas exécutable : fais « chmod +x %s » (ou lance-le avec « bash %s »)."
                              % (argv[0], argv[0]))
            return "", 126
        return self.run_script(path, argv[1:], stdin)

    def run_script(self, path, args=(), stdin=None):
        try:
            content = self.m.fs.read(path, self.cred())
        except FSError as e:
            self.emit_err("bash: %s: %s\n" % (path, e.msg))
            return "", 1
        parent = self.session
        sub = Session(parent.user, parent.cwd, dict(parent.env), {})
        for i, a in enumerate(args):
            sub.env[str(i + 1)] = a
        sub.env["0"] = path
        self.sessions.append(sub)
        outs = []
        status = 0
        try:
            status = self._run_lines(content.splitlines(), outs, stdin)
        except ExitShell as e:
            status = e.code
        finally:
            self.sessions.pop()
        return "".join(outs), status

    def source(self, path, quiet=False):
        content = self.m.fs.read(norm(path, self.session.cwd), self.cred())
        outs = []
        status = self._run_lines(content.splitlines(), outs, None)
        if not quiet:
            self.write("".join(outs))
        else:
            self.login_output = "".join(outs)
        return status

    def _run_lines(self, lines, outs, stdin):
        """Exécute des lignes de script avec prise en charge de if/then/else/fi."""
        status = 0
        stack = []   # [(actif_parent, condition_vraie, dans_else)]

        def active():
            return all(a and (c if not e else not c) for a, c, e in stack)

        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            # découpe les "; then" et "; fi" sur une même ligne
            parts = re.split(r";\s*(?=(?:then|fi|else|do|done)\b)", line)
            for part in parts:
                part = part.strip()
                if not part:
                    continue
                m_if = re.match(r"^(if|elif)\s+(.*)$", part)
                if m_if:
                    cond = m_if.group(2)
                    then_inline = None
                    mt = re.match(r"^(.*?);?\s*then\s*(.*)$", cond)
                    if mt:
                        cond = mt.group(1)
                        then_inline = mt.group(2)
                    if m_if.group(1) == "elif" and stack:
                        a, c, e = stack.pop()
                        if c:
                            stack.append((a, True, True))
                            continue
                    par = active()
                    ok = False
                    if par:
                        o, st = self.capture_status(cond.rstrip(";"), stdin)
                        outs.append(o)
                        ok = st == 0
                    stack.append((par, ok, False))
                    if then_inline:
                        if active():
                            o, status = self.capture_status(then_inline, stdin)
                            outs.append(o)
                    continue
                if part.startswith("then"):
                    rest = part[4:].strip()
                    if rest and active():
                        o, status = self.capture_status(rest, stdin)
                        outs.append(o)
                    continue
                if part == "else" or part.startswith("else "):
                    if stack:
                        a, c, e = stack.pop()
                        stack.append((a, c, True))
                    rest = part[4:].strip()
                    if rest and active():
                        o, status = self.capture_status(rest, stdin)
                        outs.append(o)
                    continue
                if part == "fi":
                    if stack:
                        stack.pop()
                    continue
                if not active():
                    continue
                try:
                    o, status = self.capture_status(part, stdin)
                except ParseError as e:
                    self.emit_err("bash: %s\n" % e)
                    status = 2
                    continue
                outs.append(o)
        return status


TTY = object()
DEVNULL = object()

EMERGENCY_OK = {"cat", "nano", "vi", "vim", "mount", "umount", "reboot", "systemctl", "ls", "cd", "pwd",
                "journalctl", "echo", "grep", "head", "tail", "exit", "shutdown", "lsblk", "blkid",
                "clear", "history", "findmnt", "sed", "cp", "mv", "df"}


def brace_expand(word):
    m = re.search(r"\{([^{}]*)\}", word)
    if not m:
        return [word]
    pre, body, post = word[:m.start()], m.group(1), word[m.end():]
    rng = re.match(r"^(-?\d+)\.\.(-?\d+)$", body)
    if rng:
        a, b = int(rng.group(1)), int(rng.group(2))
        step = 1 if b >= a else -1
        items = [str(x) for x in range(a, b + step, step)]
    elif "," in body:
        items = body.split(",")
    else:
        return [word]
    res = []
    for it in items:
        res.extend(brace_expand(pre + it + post))
    return res
