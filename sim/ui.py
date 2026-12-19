"""Petits utilitaires d'affichage (couleurs ANSI, cadres, pagination)."""
import os
import shutil
import sys

_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def set_color(enabled):
    global _COLOR
    _COLOR = enabled


def _c(code, text):
    if not _COLOR:
        return text
    return "\033[%sm%s\033[0m" % (code, text)


def bold(t):
    return _c("1", t)


def dim(t):
    return _c("2", t)


def red(t):
    return _c("31", t)


def green(t):
    return _c("32", t)


def yellow(t):
    return _c("33", t)


def blue(t):
    return _c("34", t)


def magenta(t):
    return _c("35", t)


def cyan(t):
    return _c("36", t)


def width():
    return min(shutil.get_terminal_size((90, 24)).columns, 100)


def titre(text, color=cyan):
    w = width()
    line = "═" * (w - 2)
    return color("╔" + line + "╗") + "\n" + color("║ ") + bold(text.ljust(w - 4)) + color(" ║") + "\n" + color("╚" + line + "╝")


def sous_titre(text, color=cyan):
    return color("── " + text + " " + "─" * max(0, width() - len(text) - 4))


def cadre(text, color=blue):
    lines = text.split("\n")
    w = max([len(l) for l in lines] + [10])
    w = min(w, width() - 4)
    out = [color("┌" + "─" * (w + 2) + "┐")]
    for l in lines:
        out.append(color("│ ") + l.ljust(w) + color(" │"))
    out.append(color("└" + "─" * (w + 2) + "┘"))
    return "\n".join(out)


OK = "✅"
PARTIEL = "⚠️ "
KO = "❌"
