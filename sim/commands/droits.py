"""Droits : chmod, chown, chgrp, umask."""
import re

from . import command
from ..fs import FSError


def apply_symbolic(mode, spec, is_dir):
    """Applique un mode symbolique (u+x,o-rwx,g=rx,+t...) ; lève ValueError si invalide."""
    for clause in spec.split(","):
        m = re.match(r"^([ugoa]*)((?:[+=-][rwxXst]*)+)$", clause)
        if not m:
            m2 = re.match(r"^([ugoa]*)([+=-])([ugo])$", clause)
            if not m2:
                raise ValueError(spec)
            who, op, src = m2.groups()
            shift = {"u": 6, "g": 3, "o": 0}[src]
            bits = (mode >> shift) & 7
            perms = ("r" if bits & 4 else "") + ("w" if bits & 2 else "") + ("x" if bits & 1 else "")
            m = re.match(r"^([ugoa]*)((?:[+=-][rwxXst]*)+)$", who + op + perms)
        who = m.group(1) or "a"
        if "a" in who:
            who = "ugo"
        for op, perms in re.findall(r"([+=-])([rwxXst]*)", m.group(2)):
            bits = 0
            special = 0
            for w in who:
                shift = {"u": 6, "g": 3, "o": 0}[w]
                for p in perms:
                    if p == "r":
                        bits |= 4 << shift
                    elif p == "w":
                        bits |= 2 << shift
                    elif p == "x":
                        bits |= 1 << shift
                    elif p == "X":
                        if is_dir or mode & 0o111:
                            bits |= 1 << shift
                    elif p == "s":
                        if w == "u":
                            special |= 0o4000
                        elif w == "g":
                            special |= 0o2000
                    elif p == "t":
                        special |= 0o1000
            if "t" in perms and m.group(1) == "":
                special |= 0o1000
            if op == "+":
                mode |= bits | special
            elif op == "-":
                mode &= ~(bits | special)
            else:
                mask = 0
                for w in who:
                    mask |= 7 << {"u": 6, "g": 3, "o": 0}[w]
                mode = (mode & ~mask) | bits
                if special:
                    mode |= special
    return mode


def _targets(ctx, path, recursive):
    p = ctx.path(path)
    if not recursive:
        return [(path, ctx.m.fs.stat(p, ctx.cred))]
    return [(x, n) for x, n in ctx.m.fs.walk(p, ctx.cred)]


@command("chmod")
def c_chmod(ctx):
    args = list(ctx.args)
    recursive = False
    verbose = False
    while args and args[0] in ("-R", "-v", "-c", "-Rv", "--recursive"):
        a = args.pop(0)
        recursive = recursive or "R" in a or a == "--recursive"
        verbose = verbose or "v" in a
    if len(args) < 2:
        ctx.err("chmod: missing operand")
        ctx.err("Try 'chmod --help' for more information.")
        return 1
    spec, files = args[0], args[1:]
    octal = re.match(r"^[0-7]{1,4}$", spec)
    status = 0
    for f in files:
        try:
            targets = _targets(ctx, f, recursive)
        except FSError as e:
            ctx.err("chmod: cannot access '%s': %s" % (f, e.msg))
            status = 1
            continue
        for name, n in targets:
            if n["t"] == "l":
                continue
            if not ctx.is_root and n["u"] != ctx.cred.uid:
                ctx.err("chmod: changing permissions of '%s': Operation not permitted" % name)
                status = 1
                continue
            if ctx.m.fs.readonly_hook(ctx.path(name)):
                ctx.err("chmod: changing permissions of '%s': Read-only file system" % name)
                status = 1
                continue
            old = n["m"]
            if octal:
                val = int(spec, 8)
                if len(spec) <= 3 and n["t"] == "d":
                    val |= old & 0o2000  # chmod 755 conserve le SGID d'un dossier
                n["m"] = val
            else:
                try:
                    n["m"] = apply_symbolic(old, spec, n["t"] == "d")
                except ValueError:
                    ctx.err("chmod: invalid mode: '%s'" % spec)
                    ctx.err("Try 'chmod --help' for more information.")
                    return 1
            if verbose:
                ctx.out("mode of '%s' changed from %04o to %04o" % (name, old & 0o7777, n["m"] & 0o7777))
    return status


def _resolve_owner(ctx, spec, cmd):
    user = group = None
    sep = ":" if ":" in spec else ("." if "." in spec and not ctx.m.user(spec) else None)
    if sep:
        u, g = spec.split(sep, 1)
    else:
        u, g = spec, None
    if u:
        uu = ctx.m.user(u) or (ctx.m.user_by_uid(int(u)) if u.isdigit() else None)
        if not uu:
            raise ValueError("%s: invalid user: '%s'" % (cmd, spec))
        user = uu["uid"]
        if sep and g == "":
            group = uu["gid"]
    if g:
        gg = ctx.m.group(g) or (ctx.m.group_by_gid(int(g)) if g.isdigit() else None)
        if not gg:
            raise ValueError("%s: invalid group: '%s'" % (cmd, spec))
        group = gg["gid"]
    return user, group


@command("chown")
def c_chown(ctx):
    args = list(ctx.args)
    recursive = False
    while args and args[0].startswith("-"):
        a = args.pop(0)
        recursive = recursive or "R" in a
    if len(args) < 2:
        ctx.err("chown: missing operand")
        return 1
    try:
        uid, gid = _resolve_owner(ctx, args[0], "chown")
    except ValueError as e:
        ctx.err(str(e))
        return 1
    status = 0
    for f in args[1:]:
        try:
            targets = _targets(ctx, f, recursive)
        except FSError as e:
            ctx.err("chown: cannot access '%s': %s" % (f, e.msg))
            status = 1
            continue
        for name, n in targets:
            if not ctx.is_root:
                ctx.err("chown: changing ownership of '%s': Operation not permitted" % name)
                status = 1
                continue
            if ctx.m.fs.readonly_hook(ctx.path(name)):
                ctx.err("chown: changing ownership of '%s': Read-only file system" % name)
                status = 1
                continue
            if uid is not None:
                n["u"] = uid
                if n["t"] == "f":
                    n["m"] &= ~0o4000
            if gid is not None:
                n["g"] = gid
    return status


@command("chgrp")
def c_chgrp(ctx):
    args = list(ctx.args)
    recursive = False
    while args and args[0].startswith("-"):
        a = args.pop(0)
        recursive = recursive or "R" in a
    if len(args) < 2:
        ctx.err("chgrp: missing operand")
        return 1
    g = ctx.m.group(args[0]) or (ctx.m.group_by_gid(int(args[0])) if args[0].isdigit() else None)
    if not g:
        ctx.err("chgrp: invalid group: '%s'" % args[0])
        return 1
    status = 0
    for f in args[1:]:
        try:
            targets = _targets(ctx, f, recursive)
        except FSError as e:
            ctx.err("chgrp: cannot access '%s': %s" % (f, e.msg))
            status = 1
            continue
        for name, n in targets:
            if not ctx.is_root and (n["u"] != ctx.cred.uid or g["gid"] not in ctx.cred.gids):
                ctx.err("chgrp: changing group of '%s': Operation not permitted" % name)
                status = 1
                continue
            n["g"] = g["gid"]
    return status


@command("umask")
def c_umask(ctx):
    ctx.out("0022" if ctx.is_root else "0002")
