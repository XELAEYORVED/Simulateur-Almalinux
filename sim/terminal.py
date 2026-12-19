"""Interface terminal réaliste : boucle de saisie, readline (historique, Tab), chrono, commandes spéciales."""
import datetime
import os
import signal
import sys
import time

from . import ui
from .shell import ExitShell
from .fs import norm

try:
    import readline
except ImportError:  # pragma: no cover
    readline = None


class Timeout(Exception):
    pass


class StopConsole(Exception):
    """Levée par un écouteur pour arrêter la console (exercice réussi...)."""


def setup_readline(sh, specials):
    if readline is None:
        return
    try:
        readline.clear_history()
        for h in sh.history[-200:]:
            readline.add_history(h)
    except Exception:
        pass

    def complete(text, state):
        buf = readline.get_line_buffer()
        words = buf[:readline.get_endidx()].split()
        first = not words or (len(words) == 1 and not buf.endswith(" "))
        if first:
            opts = sorted(set(list(sh.commands.keys()) + list(specials.keys()) + list(sh.session.aliases.keys())))
            res = [o + " " for o in opts if o.startswith(text)]
        else:
            d, _, base = text.rpartition("/")
            path = sh.expand_tilde(d) if d else ""
            full = norm(path, sh.session.cwd) if d or text.startswith("/") else sh.session.cwd
            if text.startswith("/") and not d:
                full = "/"
            try:
                names = sh.m.fs.listdir(full, sh.cred())
            except Exception:
                names = []
            res = []
            for nm in names:
                if nm.startswith(base) and (base.startswith(".") or not nm.startswith(".")):
                    p = (d + "/" if d or text.startswith("/") else "") + nm
                    if text.startswith("/") and not d:
                        p = "/" + nm
                    res.append(p + ("/" if sh.m.fs.isdir(norm(nm, full)) else " "))
        return res[state] if state < len(res) else None

    readline.set_completer(complete)
    readline.set_completer_delims(" \t\n;|&><")
    if "libedit" in (readline.__doc__ or ""):
        readline.parse_and_bind("bind ^I rl_complete")
    else:
        readline.parse_and_bind("tab: complete")


def set_title(text):
    if sys.stdout.isatty():
        sys.stdout.write("\033]0;%s\007" % text)
        sys.stdout.flush()


def fmt_duration(sec):
    sec = max(0, int(sec))
    return "%02d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)


def login_banner(sh):
    now = datetime.datetime.now()
    sh.write("\nAlmaLinux 10.0 (Purple Lion)\nKernel 6.12.0-55.el10.x86_64 on x86_64\n\n"
             "Activate the web console with: systemctl enable --now cockpit.socket\n\n")
    sh.write("alma login: root\nPassword: \nLast login: %s from 192.168.0.10\n" % now.strftime("%a %b %d %H:%M:%S %Y"))
    if sh.login_output:
        sh.write(sh.login_output)
        sh.login_output = ""


class Console(object):
    """Boucle d'un terminal simulé.

    specials : {nom: fonction(args) -> None ou "stop:<raison>"}
    title    : fonction() -> texte du titre de la fenêtre (chrono...)
    deadline : timestamp de fin stricte (examen sans assistance)
    after    : fonction(ligne) appelée après chaque commande Linux
    """

    def __init__(self, sh, specials=None, title=None, deadline=None, after=None, status_every=0, status=None,
                 inputs=None):
        self.sh = sh
        self.specials = specials or {}
        self.title = title
        self.deadline = deadline
        self.after = after
        self.status_every = status_every
        self.status = status
        self.count = 0
        self.inputs = inputs   # liste de lignes pour les tests (sinon input())

    def _read(self, prompt):
        if self.inputs is not None:
            if not self.inputs:
                raise EOFError
            line = self.inputs.pop(0)
            self.sh.write(prompt + line + "\n")
            return line
        return input(prompt)

    def _alarm(self, signum, frame):
        raise Timeout()

    def run(self):
        setup_readline(self.sh, self.specials)
        use_alarm = self.deadline and hasattr(signal, "SIGALRM") and self.inputs is None
        if use_alarm:
            old = signal.signal(signal.SIGALRM, self._alarm)
        try:
            while True:
                if self.deadline and time.time() >= self.deadline:
                    return "timeout"
                if self.title:
                    set_title(self.title())
                if self.status and self.status_every and self.count and self.count % self.status_every == 0:
                    self.sh.write(ui.dim(self.status()) + "\n")
                    self.count += 1
                if use_alarm:
                    signal.alarm(max(1, int(self.deadline - time.time()) + 1))
                try:
                    line = self._read(self.sh.prompt())
                except KeyboardInterrupt:
                    self.sh.write("^C\n")
                    continue
                except EOFError:
                    self.sh.write("\n")
                    if len(self.sh.sessions) > 1:
                        self.sh.sessions.pop()
                        self.sh.write("logout\n")
                        continue
                    r = self.specials.get("quitter")
                    if r:
                        res = r([])
                        if res and res.startswith("stop:"):
                            return res[5:]
                        continue
                    return "quitter"
                except Timeout:
                    self.sh.write("\n")
                    return "timeout"
                finally:
                    if use_alarm:
                        signal.alarm(0)
                if not line.strip():
                    continue
                word = line.strip().split()[0]
                if word in self.specials:
                    res = self.specials[word](line.strip().split()[1:])
                    if res and res.startswith("stop:"):
                        return res[5:]
                    continue
                try:
                    self.sh.run_line(line)
                except ExitShell:
                    self.sh.write(ui.yellow("(tu es déjà root au premier niveau : tape « quitter » pour sortir du terminal, "
                                            "ou « menu »)") + "\n")
                except Timeout:
                    return "timeout"
                except StopConsole:
                    raise
                except Exception as e:  # filet de sécurité : le simulateur ne doit jamais planter
                    self.sh.write(ui.red("(erreur interne du simulateur : %s — la commande a été ignorée)" % e) + "\n")
                self.count += 1
                if self.after:
                    try:
                        self.after(line)
                    except Exception:
                        pass
        finally:
            if use_alarm:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old)
            set_title("Terminal")


def pause(sh, msg="Appuie sur Entrée pour continuer…", inputs=None):
    if inputs is not None:
        if not inputs:
            raise EOFError
        return inputs.pop(0)
    try:
        return input(ui.dim(msg))
    except KeyboardInterrupt:
        print()
        return ""


def ask(prompt, inputs=None):
    if inputs is not None:
        if not inputs:
            raise EOFError
        v = inputs.pop(0)
        print(prompt + v)
        return v
    return input(prompt)
