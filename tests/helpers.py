import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SIMULATEUR_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp_data"))

from sim import ui  # noqa: E402
from sim.machine import Machine  # noqa: E402
from sim.shell import Shell  # noqa: E402

ui.set_color(False)


def no_input(prompt=""):
    raise EOFError("saisie inattendue : %r" % prompt)


def new_shell(assist=True):
    out = []
    m = Machine()
    sh = Shell(m, write=out.append, ask=no_input, ask_secret=no_input, assist=assist)
    sh.reset_sessions(quiet=True)
    sh.out = out
    return sh


def run(sh, line, inputs=()):
    sh.feed(list(inputs))
    start = len(sh.out)
    sh.run_line(line)
    return "".join(sh.out[start:])


class Collect(object):
    """Remplace print : accumule tout ce qui est affiché."""

    def __init__(self):
        self.buf = []

    def __call__(self, s="", end="\n"):
        self.buf.append(str(s) + end)

    @property
    def text(self):
        return "".join(self.buf)
