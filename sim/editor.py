"""Mini-éditeur en ligne (remplace nano / vi / crontab -e / edquota)."""
from . import ui

AIDE = """Commandes du mini-éditeur :
  a <texte>        ajouter une ligne à la fin
  i <N> <texte>    insérer une ligne AVANT la ligne N
  r <N> <texte>    remplacer la ligne N
  d <N>            supprimer la ligne N
  p                afficher le fichier
  w                enregistrer          wq  (ou x)  enregistrer et quitter
  q                quitter              q!          quitter sans enregistrer
  h                cette aide"""


def show(write, lines, title):
    write(ui.cyan("─── %s " % title + "─" * max(0, 60 - len(title))) + "\n")
    if not lines:
        write(ui.dim("   (fichier vide)") + "\n")
    for i, l in enumerate(lines, 1):
        write(ui.dim("%3d│ " % i) + l + "\n")
    write(ui.cyan("─" * 66) + "\n")


def edit(sh, content, title, on_save=None):
    """Édite content ; retourne le nouveau contenu (str) ou None si abandon.

    on_save(texte) peut renvoyer un message d'erreur (str) pour refuser l'enregistrement.
    """
    write = sh.write
    lines = content.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    saved_lines = list(lines)
    saved_any = False
    write(ui.bold("Mini-éditeur : %s" % title) + ui.dim("   (tape h pour l'aide)") + "\n")
    show(write, lines, title)
    while True:
        try:
            cmd = sh.ask(ui.green("édition> "))
        except EOFError:
            cmd = "q!"
        raw = cmd
        cmd = cmd.strip()
        if not cmd:
            continue
        op, _, rest = raw.lstrip().partition(" ")
        try:
            if op == "h":
                write(AIDE + "\n")
            elif op == "p":
                show(write, lines, title)
            elif op == "a":
                lines.append(rest)
                show(write, lines, title)
            elif op in ("i", "r"):
                num, _, txt = rest.partition(" ")
                n = int(num)
                if op == "i":
                    if not 1 <= n <= len(lines) + 1:
                        raise ValueError
                    lines.insert(n - 1, txt)
                else:
                    if not 1 <= n <= len(lines):
                        raise ValueError
                    lines[n - 1] = txt
                show(write, lines, title)
            elif op == "d":
                n = int(rest.strip())
                if not 1 <= n <= len(lines):
                    raise ValueError
                del lines[n - 1]
                show(write, lines, title)
            elif op in ("w", "wq", "x", ":wq", ":x", ":w"):
                text = "\n".join(lines) + ("\n" if lines else "")
                if on_save:
                    msg = on_save(text)
                    if msg:
                        write(ui.red(msg) + "\n")
                        continue
                saved_lines = list(lines)
                saved_any = True
                write(ui.green("[ %d ligne(s) enregistrée(s) ]" % len(lines)) + "\n")
                if op in ("wq", "x", ":wq", ":x"):
                    return text
            elif op in ("q", ":q"):
                if lines != saved_lines:
                    write(ui.yellow("Modifications non enregistrées : tape w pour enregistrer, ou q! pour quitter sans enregistrer.") + "\n")
                    continue
                return "\n".join(saved_lines) + ("\n" if saved_lines else "") if saved_any else None
            elif op in ("q!", ":q!"):
                return "\n".join(saved_lines) + ("\n" if saved_lines else "") if saved_any else None
            else:
                write(ui.yellow("Commande inconnue « %s ». Tape h pour l'aide (ex. : a ma nouvelle ligne)." % op) + "\n")
        except ValueError:
            write(ui.yellow("Numéro de ligne invalide. Exemple : r 3 nouveau texte") + "\n")
