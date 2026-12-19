"""Navigation, fichiers, texte, shell."""
import copy
import datetime
import fnmatch
import re
import time

from . import command, opts
from ..fs import FSError, norm, can, size_of, new_node, S_ISUID, S_ISGID, S_ISVTX
from ..shell import ExitShell
from .. import editor

BUILTINS = {"cd", "pwd", "echo", "alias", "unalias", "source", ".", "export", "exit", "logout", "history",
            "type", "test", "[", "true", "false", "umask", "printf"}


def mode_str(n):
    t = {"d": "d", "f": "-", "l": "l", "b": "b"}.get(n["t"], "-")
    m = n["m"]
    s = t
    for shift, special, ch in ((6, S_ISUID, "s"), (3, S_ISGID, "s"), (0, S_ISVTX, "t")):
        r = "r" if m >> shift & 4 else "-"
        w = "w" if m >> shift & 2 else "-"
        x = m >> shift & 1
        if m & special:
            xc = ch if x else ch.upper()
        else:
            xc = "x" if x else "-"
        s += r + w + xc
    return s


def fmt_time(ts):
    d = datetime.datetime.fromtimestamp(ts)
    return d.strftime("%b %d %H:%M").replace(" 0", "  ", 1) if d.day < 10 else d.strftime("%b %d %H:%M")


def human(nbytes):
    for unit in ("", "K", "M", "G", "T"):
        if nbytes < 1024:
            if unit == "":
                return str(int(nbytes))
            return ("%.1f%s" % (nbytes, unit)) if nbytes < 10 else ("%d%s" % (round(nbytes), unit))
        nbytes /= 1024.0
    return "%dP" % nbytes


def long_line(ctx, name, n, h=False):
    links = 2 + sum(1 for c in n.get("k", {}).values() if c["t"] == "d") if n["t"] == "d" else 1
    size = size_of(n)
    sz = human(size) if h else str(size)
    disp = name
    if n["t"] == "l":
        disp = "%s -> %s" % (name, n["c"])
    return "%s. %d %s %s %s %s %s" % (mode_str(n), links, ctx.m.uname(n["u"]), ctx.m.gname(n["g"]),
                                      sz.rjust(5), fmt_time(n["mt"]), disp)


# ------------------------------------------------------------------ navigation
@command("pwd")
def c_pwd(ctx):
    ctx.out(ctx.cwd)


@command("cd")
def c_cd(ctx):
    sess = ctx.sh.session
    args = [a for a in ctx.args if a != "--"]
    if not args or args[0] == "~":
        target = ctx.sh.home_of(ctx.user)
    elif args[0] == "-":
        target = sess.oldpwd
        ctx.out(target)
    else:
        target = ctx.path(args[0])
    try:
        n = ctx.m.fs.stat(target, ctx.cred)
    except FSError as e:
        ctx.err("-bash: cd: %s: %s" % (args[0] if args else target, e.msg))
        return 1
    if n["t"] != "d":
        ctx.err("-bash: cd: %s: Not a directory" % args[0])
        return 1
    if not can(n, ctx.cred, "x"):
        ctx.err("-bash: cd: %s: Permission denied" % args[0])
        return 1
    sess.oldpwd = sess.cwd
    sess.cwd = target
    return 0


@command("ls", "ll", "dir")
def c_ls(ctx):
    r = opts(ctx, "laAdhR1itrF", ["all", "directory", "human-readable"])
    if r is None:
        return 2
    o, args = r
    flags = set()
    for k, v in o:
        flags.add({"--all": "a", "--directory": "d", "--human-readable": "h"}.get(k, k.lstrip("-")))
    if ctx.name == "ll":
        flags.add("l")
    if not args:
        args = ["."]
    status = 0
    files, dirs = [], []
    for a in args:
        p = ctx.path(a)
        try:
            n = ctx.m.fs.stat(p, ctx.cred, follow=True)
            ln = ctx.m.fs.get(p, follow=False)
        except FSError as e:
            ctx.err("ls: cannot access '%s': %s" % (a, e.msg))
            status = 2
            continue
        if ln is not None and ln["t"] == "l" and "l" in flags:
            n = ln
        if n["t"] == "d" and "d" not in flags:
            dirs.append((a, p, n))
        else:
            files.append((a, n))
    for a, n in files:
        ctx.out(long_line(ctx, a, n, "h" in flags) if "l" in flags else a)
    for idx, (a, p, n) in enumerate(dirs):
        if len(args) > 1:
            if files or idx:
                ctx.out("")
            ctx.out("%s:" % a)
        try:
            names = ctx.m.fs.listdir(p, ctx.cred)
        except FSError as e:
            ctx.err("ls: cannot open directory '%s': %s" % (a, e.msg))
            status = 2
            continue
        entries = []
        if "a" in flags:
            entries.append((".", n))
            parent = ctx.m.fs.get(norm("..", p)) or n
            entries.append(("..", parent))
        for nm in names:
            if nm.startswith(".") and not ("a" in flags or "A" in flags):
                continue
            entries.append((nm, n["k"][nm]))
        if "t" in flags:
            entries.sort(key=lambda e: -e[1]["mt"])
        if "r" in flags:
            entries.reverse()
        if "l" in flags:
            total = sum(max(4, (size_of(e[1]) + 4095) // 4096 * 4) for e in entries if e[0] not in (".", ".."))
            ctx.out("total %d" % total)
            for nm, c in entries:
                ctx.out(long_line(ctx, nm, c, "h" in flags))
        elif entries:
            if "1" in flags or ctx.sh is None:
                for nm, c in entries:
                    ctx.out(nm)
            else:
                ctx.out("  ".join(nm + ("/" if "F" in flags and c["t"] == "d" else "") for nm, c in entries))
    return status


# ------------------------------------------------------------------ fichiers
def read_inputs(ctx, args, cmdname):
    """Lit les fichiers (ou stdin). Retourne liste de (nom, contenu) ; erreurs affichées."""
    res = []
    status = 0
    if not args:
        return [("-", ctx.stdin or "")], 0
    for a in args:
        if a == "-":
            res.append(("-", ctx.stdin or ""))
            continue
        try:
            res.append((a, ctx.m.fs.read(ctx.path(a), ctx.cred)))
        except FSError as e:
            if cmdname in ("tail", "head"):
                ctx.err("%s: cannot open '%s' for reading: %s" % (cmdname, a, e.msg))
            else:
                ctx.err("%s: %s: %s" % (cmdname, a, e.msg))
            status = 1
    return res, status


@command("cat", "less", "more")
def c_cat(ctx):
    r = opts(ctx, "nAE")
    if r is None:
        return 1
    o, args = r
    number = any(k == "-n" for k, v in o)
    files, status = read_inputs(ctx, args, "cat")
    i = 1
    for name, content in files:
        if number:
            lines = content.split("\n")
            if lines and lines[-1] == "":
                lines.pop()
            for l in lines:
                ctx.out("%6d\t%s" % (i, l))
                i += 1
        else:
            ctx.out(content, end="")
    return status


@command("touch")
def c_touch(ctx):
    args = [a for a in ctx.args if not a.startswith("-")]
    if not args:
        ctx.err("touch: missing file operand")
        return 1
    status = 0
    for a in args:
        p = ctx.path(a)
        n = ctx.m.fs.get(p)
        try:
            if n is None:
                umask = 0o022 if ctx.is_root else 0o002
                ctx.m.fs.write(p, "", ctx.cred, mode=0o666 & ~umask)
            else:
                if not ctx.is_root and n["u"] != ctx.cred.uid and not can(n, ctx.cred, "w"):
                    raise FSError("Permission denied")
                if ctx.m.fs.readonly_hook(p):
                    raise FSError("Read-only file system")
                n["mt"] = time.time()
        except FSError as e:
            ctx.err("touch: cannot touch '%s': %s" % (a, e.msg))
            status = 1
    return status


@command("mkdir")
def c_mkdir(ctx):
    r = opts(ctx, "pvm:", ["parents", "mode="])
    if r is None:
        return 1
    o, args = r
    parents = any(k in ("-p", "--parents") for k, v in o)
    verbose = any(k == "-v" for k, v in o)
    mode = None
    for k, v in o:
        if k in ("-m", "--mode"):
            try:
                mode = int(v, 8)
            except ValueError:
                ctx.err("mkdir: invalid mode '%s'" % v)
                return 1
    if not args:
        ctx.err("mkdir: missing operand")
        return 1
    umask = 0o022 if ctx.is_root else 0o002
    status = 0
    for a in args:
        p = ctx.path(a)
        try:
            if parents and ctx.m.fs.isdir(p):
                continue
            ctx.m.fs.mkdir(p, ctx.cred, mode=0o777 & ~umask, parents=parents)
            if mode is not None:
                ctx.m.fs.get(p)["m"] = mode
            if verbose:
                ctx.out("mkdir: created directory '%s'" % a)
        except FSError as e:
            ctx.err("mkdir: cannot create directory '%s': %s" % (a, e.msg))
            status = 1
    return status


@command("rmdir")
def c_rmdir(ctx):
    status = 0
    for a in [x for x in ctx.args if not x.startswith("-")]:
        try:
            ctx.m.fs.rmdir(ctx.path(a), ctx.cred)
        except FSError as e:
            ctx.err("rmdir: failed to remove '%s': %s" % (a, e.msg))
            status = 1
    return status


@command("rm")
def c_rm(ctx):
    r = opts(ctx, "rRfiv", ["recursive", "force"])
    if r is None:
        return 1
    o, args = r
    rec = force = inter = verbose = False
    for k, v in o:
        if k in ("-r", "-R", "--recursive"):
            rec = True
        elif k in ("-f", "--force"):
            force, inter = True, False
        elif k == "-i":
            inter, force = True, False
        elif k == "-v":
            verbose = True
    if not args:
        ctx.err("rm: missing operand")
        return 1
    status = 0
    for a in args:
        p = ctx.path(a)
        n = ctx.m.fs.get(p, follow=False)
        if n is None:
            if not force:
                ctx.err("rm: cannot remove '%s': No such file or directory" % a)
                status = 1
            continue
        if n["t"] == "d" and not rec:
            ctx.err("rm: cannot remove '%s': Is a directory" % a)
            status = 1
            continue
        if p in ("/", "/etc", "/usr", "/boot", "/home", "/root", "/var"):
            ctx.err("rm: refusing to remove '%s' (protection du simulateur)" % a)
            status = 1
            continue
        if inter:
            kind = "directory" if n["t"] == "d" else ("regular empty file" if not n.get("c") else "regular file")
            rep = ctx.ask("rm: remove %s '%s'? " % (kind, a))
            if not rep.strip().lower().startswith(("y", "o")):
                continue
        try:
            ctx.m.fs.remove(p, ctx.cred, recursive=rec)
            if verbose:
                ctx.out("removed '%s'" % a)
        except FSError as e:
            ctx.err("rm: cannot remove '%s': %s" % (a, e.msg))
            status = 1
    return status


def _copy_node(ctx, src_node, dst, preserve, rec):
    fs = ctx.m.fs
    if src_node["t"] == "d":
        if not rec:
            raise FSError("-r not specified; omitting directory")
        if not fs.exists(dst):
            fs.mkdir(dst, ctx.cred, mode=src_node["m"])
        for name, child in src_node["k"].items():
            _copy_node(ctx, child, dst.rstrip("/") + "/" + name, preserve, rec)
        if preserve:
            d = fs.get(dst)
            d["u"], d["g"], d["m"] = src_node["u"], src_node["g"], src_node["m"]
        return
    if src_node["t"] == "l":
        if not fs.exists(dst):
            fs.symlink(src_node["c"], dst)
        return
    if not can(src_node, ctx.cred, "r"):
        raise FSError("Permission denied")
    existed = fs.get(dst)
    n = fs.write(dst, src_node.get("c", ""), ctx.cred, mode=src_node["m"] & 0o777)
    if preserve:
        n["u"], n["g"], n["m"] = src_node["u"], src_node["g"], src_node["m"]
    elif existed is None:
        n["m"] = src_node["m"] & 0o777


@command("cp")
def c_cp(ctx):
    r = opts(ctx, "rRapfiv", ["recursive", "archive"])
    if r is None:
        return 1
    o, args = r
    flags = "".join(k.lstrip("-")[0] for k, v in o)
    rec = any(c in flags for c in "rRa")
    preserve = any(c in flags for c in "ap")
    inter = "i" in flags and "f" not in flags
    if len(args) < 2:
        ctx.err("cp: missing destination file operand after '%s'" % (args[0] if args else ""))
        return 1
    *srcs, dst = args
    dstp = ctx.path(dst)
    dst_is_dir = ctx.m.fs.isdir(dstp)
    if len(srcs) > 1 and not dst_is_dir:
        ctx.err("cp: target '%s' is not a directory" % dst)
        return 1
    status = 0
    for s in srcs:
        sp = ctx.path(s)
        try:
            n = ctx.m.fs.stat(sp, ctx.cred)
        except FSError as e:
            ctx.err("cp: cannot stat '%s': %s" % (s, e.msg))
            status = 1
            continue
        target = dstp.rstrip("/") + "/" + sp.rsplit("/", 1)[-1] if dst_is_dir else dstp
        if n["t"] == "d" and not rec:
            ctx.err("cp: -r not specified; omitting directory '%s'" % s)
            status = 1
            continue
        if inter and ctx.m.fs.isfile(target):
            if not ctx.ask("cp: overwrite '%s'? " % target).strip().lower().startswith(("y", "o")):
                continue
        try:
            _copy_node(ctx, copy.deepcopy(n), target, preserve, rec)
        except FSError as e:
            ctx.err("cp: cannot create regular file '%s': %s" % (dst, e.msg))
            status = 1
    return status


@command("mv")
def c_mv(ctx):
    r = opts(ctx, "fiv")
    if r is None:
        return 1
    o, args = r
    inter = any(k == "-i" for k, v in o) and not any(k == "-f" for k, v in o)
    if len(args) < 2:
        ctx.err("mv: missing destination file operand after '%s'" % (args[0] if args else ""))
        return 1
    *srcs, dst = args
    status = 0
    for s in srcs:
        sp = ctx.path(s)
        if ctx.m.fs.get(sp, follow=False) is None:
            ctx.err("mv: cannot stat '%s': No such file or directory" % s)
            status = 1
            continue
        dp = ctx.path(dst)
        if inter and ctx.m.fs.isfile(dp):
            if not ctx.ask("mv: overwrite '%s'? " % dst).strip().lower().startswith(("y", "o")):
                continue
        try:
            ctx.m.fs.rename(sp, dp, ctx.cred)
        except FSError as e:
            ctx.err("mv: cannot move '%s' to '%s': %s" % (s, dst, e.msg))
            status = 1
    return status


@command("ln")
def c_ln(ctx):
    r = opts(ctx, "sf")
    if r is None:
        return 1
    o, args = r
    if len(args) != 2:
        ctx.err("ln: missing file operand")
        return 1
    target, link = args
    lp = ctx.path(link)
    if ctx.m.fs.isdir(lp):
        lp = lp.rstrip("/") + "/" + target.rstrip("/").rsplit("/", 1)[-1]
    if any(k == "-f" for k, v in o) and ctx.m.fs.get(lp, follow=False):
        ctx.m.fs.remove(lp)
    try:
        if any(k == "-s" for k, v in o):
            ctx.m.fs.symlink(target, lp, ctx.cred.uid, ctx.cred.gids[0])
        else:
            n = ctx.m.fs.stat(ctx.path(target))
            parent = ctx.m.fs.get(lp.rsplit("/", 1)[0] or "/")
            parent["k"][lp.rsplit("/", 1)[1]] = n
    except FSError as e:
        ctx.err("ln: failed to create link '%s': %s" % (link, e.msg))
        return 1
    return 0


@command("stat")
def c_stat(ctx):
    status = 0
    for a in [x for x in ctx.args if not x.startswith("-")]:
        try:
            n = ctx.m.fs.stat(ctx.path(a), ctx.cred, follow=False)
        except FSError as e:
            ctx.err("stat: cannot statx '%s': %s" % (a, e.msg))
            status = 1
            continue
        kind = {"d": "directory", "f": "regular file", "l": "symbolic link", "b": "block special file"}[n["t"]]
        if n["t"] == "f" and not n["c"]:
            kind = "regular empty file"
        ctx.out("  File: %s" % a)
        ctx.out("  Size: %-15d Blocks: %-10d IO Block: 4096   %s" % (size_of(n), 8, kind))
        ctx.out("Access: (%04o/%s)  Uid: (%5d/%8s)   Gid: (%5d/%8s)" % (
            n["m"] & 0o7777, mode_str(n), n["u"], ctx.m.uname(n["u"]), n["g"], ctx.m.gname(n["g"])))
        ctx.out("Modify: %s" % datetime.datetime.fromtimestamp(n["mt"]).strftime("%Y-%m-%d %H:%M:%S.000000000 +0100"))
    return status


@command("file")
def c_file(ctx):
    for a in ctx.args:
        n = ctx.m.fs.get(ctx.path(a))
        if n is None:
            ctx.out("%s: cannot open `%s' (No such file or directory)" % (a, a))
        elif n["t"] == "d":
            ctx.out("%s: directory" % a)
        elif n.get("c", "").startswith("#!/bin/bash") or n.get("c", "").startswith("#!/bin/sh"):
            ctx.out("%s: Bourne-Again shell script, ASCII text executable" % a)
        elif n.get("c", "").startswith("#!binaire"):
            ctx.out("%s: ELF 64-bit LSB pie executable, x86-64" % a)
        elif not n.get("c"):
            ctx.out("%s: empty" % a)
        else:
            ctx.out("%s: ASCII text" % a)


# ------------------------------------------------------------------ texte
def _unescape(s):
    return s.replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")


@command("echo")
def c_echo(ctx):
    args = list(ctx.args)
    newline = True
    esc = False
    while args and re.match(r"^-[neE]+$", args[0]):
        if "n" in args[0]:
            newline = False
        if "e" in args[0]:
            esc = True
        args.pop(0)
    text = " ".join(args)
    if esc:
        text = _unescape(text)
    ctx.out(text, end="\n" if newline else "")


@command("printf")
def c_printf(ctx):
    if not ctx.args:
        ctx.err("printf: usage: printf [-v var] format [arguments]")
        return 2
    fmt = _unescape(ctx.args[0])
    vals = ctx.args[1:]
    try:
        out = fmt.replace("%s", "{}").format(*vals) if "%s" in fmt else fmt
    except IndexError:
        out = fmt.replace("%s", "")
    ctx.out(out, end="")


def _head_tail_n(ctx, default=10):
    n = default
    args = []
    it = iter(range(len(ctx.args)))
    i = 0
    plus = False
    while i < len(ctx.args):
        a = ctx.args[i]
        if a == "-n" and i + 1 < len(ctx.args):
            v = ctx.args[i + 1]
            plus = v.startswith("+")
            n = int(v.lstrip("+"))
            i += 2
            continue
        if a.startswith("-n") and len(a) > 2:
            plus = a[2:].startswith("+")
            n = int(a[2:].lstrip("+"))
        elif a.startswith("--lines="):
            n = int(a.split("=", 1)[1])
        elif re.match(r"^-\d+$", a):
            n = int(a[1:])
        elif a in ("-f", "-F", "-q"):
            pass
        else:
            args.append(a)
        i += 1
    return n, args, plus


@command("head")
def c_head(ctx):
    try:
        n, args, plus = _head_tail_n(ctx)
    except ValueError:
        ctx.err("head: invalid number of lines")
        return 1
    files, status = read_inputs(ctx, args, "head")
    for idx, (name, content) in enumerate(files):
        if len(files) > 1:
            ctx.out(("\n" if idx else "") + "==> %s <==" % name)
        lines = content.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        for l in lines[:n]:
            ctx.out(l)
    return status


@command("tail")
def c_tail(ctx):
    try:
        n, args, plus = _head_tail_n(ctx)
    except ValueError:
        ctx.err("tail: invalid number of lines")
        return 1
    files, status = read_inputs(ctx, args, "tail")
    for idx, (name, content) in enumerate(files):
        if len(files) > 1:
            ctx.out(("\n" if idx else "") + "==> %s <==" % name)
        lines = content.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        sel = lines[n - 1:] if plus else (lines[-n:] if n else [])
        for l in sel:
            ctx.out(l)
    return status


def _bre_to_py(p, extended):
    if extended:
        return p
    # BRE : \| \+ \? \( \) sont spéciaux ; | + ? ( ) sont littéraux
    out = ""
    i = 0
    while i < len(p):
        c = p[i]
        if c == "\\" and i + 1 < len(p):
            d = p[i + 1]
            if d in "|+?(){}":
                out += d
            else:
                out += "\\" + d
            i += 2
            continue
        if c in "|+?(){}":
            out += "\\" + c
        else:
            out += c
        i += 1
    return out


@command("grep", "egrep")
def c_grep(ctx):
    r = opts(ctx, "ivncrRElwqoe:h", ["color=", "colour="])
    if r is None:
        return 2
    o, args = r
    flags = set(k.lstrip("-") for k, v in o if not k.startswith("--"))
    patterns = [v for k, v in o if k == "-e"]
    if not patterns:
        if not args:
            ctx.err("Usage: grep [OPTION]... PATTERNS [FILE]...")
            return 2
        patterns = [args.pop(0)]
    ext = "E" in flags or ctx.name == "egrep"
    try:
        rx = re.compile("|".join("(?:%s)" % _bre_to_py(p, ext) for p in patterns), re.I if "i" in flags else 0)
    except re.error:
        ctx.err("grep: Invalid regular expression")
        return 2
    if "w" in flags:
        rx = re.compile(r"\b(?:%s)\b" % rx.pattern, rx.flags)
    sources = []
    status = 0
    if ("r" in flags or "R" in flags) and args:
        for a in args:
            for p, n in ctx.m.fs.walk(ctx.path(a), ctx.cred):
                if n["t"] == "f" and can(n, ctx.cred, "r"):
                    sources.append((p, n.get("c", "")))
    else:
        sources, status = read_inputs(ctx, args, "grep")
    multi = len(sources) > 1 and "h" not in flags
    found = False
    for name, content in sources:
        count = 0
        lines = content.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        for i, l in enumerate(lines, 1):
            hit = bool(rx.search(l))
            if "v" in flags:
                hit = not hit
            if not hit:
                continue
            found = True
            count += 1
            if "q" in flags or "c" in flags or "l" in flags:
                continue
            prefix = (name + ":") if multi else ""
            if "n" in flags:
                prefix += "%d:" % i
            if "o" in flags and "v" not in flags:
                for mm in rx.finditer(l):
                    ctx.out(prefix + mm.group(0))
            else:
                ctx.out(prefix + l)
        if "c" in flags:
            ctx.out(((name + ":") if multi else "") + str(count))
        if "l" in flags and count:
            ctx.out(name)
    if status and not found:
        return 2
    return 0 if found else 1


@command("wc")
def c_wc(ctx):
    r = opts(ctx, "lwc")
    if r is None:
        return 1
    o, args = r
    flags = set(k.lstrip("-") for k, v in o) or {"l", "w", "c"}
    files, status = read_inputs(ctx, args, "wc")
    for name, content in files:
        parts = []
        if "l" in flags:
            parts.append(str(content.count("\n")))
        if "w" in flags:
            parts.append(str(len(content.split())))
        if "c" in flags:
            parts.append(str(len(content.encode())))
        ctx.out(" ".join(parts) + ("" if name == "-" else " " + name))
    return status


@command("sort")
def c_sort(ctx):
    r = opts(ctx, "rnut:k:")
    if r is None:
        return 1
    o, args = r
    flags = set(k.lstrip("-") for k, v in o)
    files, status = read_inputs(ctx, args, "sort")
    lines = []
    for _, c in files:
        lines.extend(l for l in c.split("\n") if l != "")
    key = None
    if "n" in flags:
        def key(l):
            m = re.match(r"\s*(-?\d+(\.\d+)?)", l)
            return float(m.group(1)) if m else 0
    lines.sort(key=key, reverse="r" in flags)
    if "u" in flags:
        seen = []
        for l in lines:
            if l not in seen:
                seen.append(l)
        lines = seen
    for l in lines:
        ctx.out(l)
    return status


@command("uniq")
def c_uniq(ctx):
    files, status = read_inputs(ctx, [a for a in ctx.args if not a.startswith("-")], "uniq")
    prev = None
    for _, c in files:
        for l in c.split("\n"):
            if l == "":
                continue
            if l != prev:
                ctx.out(l)
            prev = l
    return status


@command("cut")
def c_cut(ctx):
    r = opts(ctx, "d:f:c:")
    if r is None:
        return 1
    o, args = r
    d = "\t"
    fields = None
    chars = None
    for k, v in o:
        if k == "-d":
            d = v
        elif k == "-f":
            fields = v
        elif k == "-c":
            chars = v

    def parse_list(spec):
        res = []
        for part in spec.split(","):
            if "-" in part:
                a, b = part.split("-")
                res.extend(range(int(a or 1), int(b or 200) + 1))
            else:
                res.append(int(part))
        return res
    if fields is None and chars is None:
        ctx.err("cut: you must specify a list of bytes, characters, or fields")
        return 1
    files, status = read_inputs(ctx, args, "cut")
    for _, c in files:
        for l in c.split("\n"):
            if l == "" and c.endswith("\n"):
                continue
            if fields:
                parts = l.split(d)
                idx = parse_list(fields)
                ctx.out(d.join(parts[i - 1] for i in idx if i - 1 < len(parts)))
            else:
                idx = parse_list(chars)
                ctx.out("".join(l[i - 1] for i in idx if i - 1 < len(l)))
    return status


@command("tee")
def c_tee(ctx):
    append = "-a" in ctx.args
    data = ctx.stdin or ""
    status = 0
    for a in [x for x in ctx.args if x != "-a"]:
        if a == "/dev/null":
            continue
        try:
            ctx.m.fs.write(ctx.path(a), data, ctx.cred, append=append)
        except FSError as e:
            ctx.err("tee: %s: %s" % (a, e.msg))
            status = 1
    ctx.out(data, end="")
    return status


@command("sed")
def c_sed(ctx):
    args = list(ctx.args)
    inplace = False
    quiet = False
    exprs = []
    files = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-i" or a.startswith("-i"):
            inplace = True
        elif a == "-n":
            quiet = True
        elif a == "-e" and i + 1 < len(args):
            exprs.append(args[i + 1])
            i += 1
        elif a in ("-E", "-r"):
            pass
        elif not exprs and not a.startswith("-"):
            exprs.append(a)
        else:
            files.append(a)
        i += 1
    if not exprs:
        ctx.err("Usage: sed [OPTION]... {script-only-if-no-other-script} [input-file]...")
        return 1

    def apply(content):
        lines = content.split("\n")
        trail = lines and lines[-1] == ""
        if trail:
            lines.pop()
        for e in exprs:
            m = re.match(r"^s(.)(.*?)\1(.*?)\1([gI]*)$", e)
            if m:
                pat = _bre_to_py(m.group(2), False)
                rep = re.sub(r"\\(\d)", r"\\\1", m.group(3)).replace("&", r"\g<0>")
                cnt = 0 if "g" in m.group(4) else 1
                fl = re.I if "I" in m.group(4) else 0
                lines = [re.sub(pat, rep, l, count=cnt, flags=fl) for l in lines]
                continue
            m = re.match(r"^(\d+)d$", e)
            if m:
                n = int(m.group(1))
                lines = [l for j, l in enumerate(lines, 1) if j != n]
                continue
            m = re.match(r"^/(.*)/d$", e)
            if m:
                rx = re.compile(_bre_to_py(m.group(1), False))
                lines = [l for l in lines if not rx.search(l)]
                continue
            m = re.match(r"^\$a\\?\s?(.*)$", e)
            if m:
                lines.append(m.group(1))
                continue
            m = re.match(r"^(\d+)i\\?\s?(.*)$", e)
            if m:
                lines.insert(int(m.group(1)) - 1, m.group(2))
                continue
            m = re.match(r"^(\d+)p$", e)
            if m and quiet:
                n = int(m.group(1))
                lines = [lines[n - 1]] if n <= len(lines) else []
                continue
            raise ValueError(e)
        return "\n".join(lines) + ("\n" if trail or lines else "")
    try:
        if not files:
            ctx.out(apply(ctx.stdin or ""), end="")
            return 0
        for f in files:
            p = ctx.path(f)
            content = ctx.m.fs.read(p, ctx.cred)
            new = apply(content)
            if inplace:
                ctx.m.fs.write(p, new, ctx.cred)
            else:
                ctx.out(new, end="")
    except ValueError as e:
        ctx.err("sed: -e expression #1, char 1: unknown command: `%s'" % str(e)[:1])
        return 1
    except FSError as e:
        ctx.err("sed: can't read %s: %s" % (files[0], e.msg))
        return 2
    return 0


@command("awk")
def c_awk(ctx):
    args = list(ctx.args)
    sep = None
    if args and args[0].startswith("-F"):
        sep = args[0][2:] or args[1]
        args = args[1:] if args[0][2:] else args[2:]
    if not args:
        ctx.err("usage: awk [-F fs] 'prog' [file ...]")
        return 2
    prog = args[0]
    files, status = read_inputs(ctx, args[1:], "awk")
    m = re.match(r"^\s*(?:/(.*)/)?\s*(?:NR\s*==\s*(\d+))?\s*\{\s*print\s*(.*?)\s*;?\s*\}\s*$", prog)
    if not m:
        m2 = re.match(r"^\s*/(.*)/\s*$", prog)
        if m2:
            m = re.match(r"^/(.*)/()()$", "/%s/" % m2.group(1))
        else:
            ctx.err("awk: (simulateur) seule la forme '{print $1, $3}' est prise en charge")
            return 2
    rx = re.compile(m.group(1)) if m.group(1) else None
    nr_only = int(m.group(2)) if m.group(2) else None
    what = m.group(3) or "$0"
    nr = 0
    for _, c in files:
        for l in c.split("\n"):
            if l == "":
                continue
            nr += 1
            if rx and not rx.search(l):
                continue
            if nr_only and nr != nr_only:
                continue
            fields = l.split(sep) if sep else l.split()
            out = []
            for item in re.split(r"\s*,\s*", what):
                fm = re.match(r"^\$(\d+)$", item)
                if fm:
                    k = int(fm.group(1))
                    out.append(l if k == 0 else (fields[k - 1] if k - 1 < len(fields) else ""))
                elif item == "NF":
                    out.append(str(len(fields)))
                elif item == "NR":
                    out.append(str(nr))
                else:
                    out.append(item.strip('"'))
            ctx.out(" ".join(out))
    return status


# ------------------------------------------------------------------ find
def _perm_match(mode, spec):
    m = mode & 0o7777
    if spec.startswith("-"):
        want = int(spec[1:], 8)
        return m & want == want
    if spec.startswith("/"):
        want = int(spec[1:], 8)
        return bool(m & want) or want == 0
    return m == int(spec, 8)


@command("find")
def c_find(ctx):
    args = list(ctx.args)
    paths = []
    while args and not args[0].startswith("-") and args[0] not in ("(", "!"):
        paths.append(args.pop(0))
    if not paths:
        paths = ["."]
    tests = []
    maxdepth = None
    exec_cmd = None
    i = 0
    while i < len(args):
        a = args[i]
        val = args[i + 1] if i + 1 < len(args) else None
        if a in ("-name", "-iname", "-type", "-user", "-group", "-perm", "-uid", "-size", "-newer"):
            if val is None:
                ctx.err("find: missing argument to `%s'" % a)
                return 1
            tests.append((a, val))
            i += 2
            continue
        if a == "-maxdepth":
            maxdepth = int(val)
            i += 2
            continue
        if a == "-exec":
            j = i + 1
            cmd = []
            while j < len(args) and args[j] not in (";", "\\;", "+"):
                cmd.append(args[j])
                j += 1
            exec_cmd = cmd
            i = j + 1
            continue
        if a in ("-print", "-ls", "-xdev", "-mount"):
            if a == "-ls":
                tests.append(("-ls", None))
            i += 1
            continue
        ctx.err("find: unknown predicate `%s'" % a)
        return 1
    status = 0
    for start in paths:
        sp = ctx.path(start)
        if not ctx.m.fs.exists(sp):
            ctx.err("find: '%s': No such file or directory" % start)
            status = 1
            continue
        errors = []
        for p, n in ctx.m.fs.walk(sp, ctx.cred, errors):
            depth = 0 if p == sp else p[len(sp.rstrip("/")):].count("/")
            if maxdepth is not None and depth > maxdepth:
                continue
            ok = True
            show_ls = False
            name = p.rsplit("/", 1)[-1] or "/"
            for t, v in tests:
                if t == "-name":
                    ok = fnmatch.fnmatchcase(name, v)
                elif t == "-iname":
                    ok = fnmatch.fnmatch(name.lower(), v.lower())
                elif t == "-type":
                    ok = n["t"] == v or (v == "f" and n["t"] == "f")
                elif t == "-user":
                    ok = ctx.m.uname(n["u"]) == v or str(n["u"]) == v
                elif t == "-uid":
                    ok = str(n["u"]) == v
                elif t == "-group":
                    ok = ctx.m.gname(n["g"]) == v or str(n["g"]) == v
                elif t == "-perm":
                    try:
                        ok = _perm_match(n["m"], v)
                    except ValueError:
                        ok = False
                elif t == "-ls":
                    show_ls = True
                if not ok:
                    break
            if not ok:
                continue
            disp = start if p == sp else start.rstrip("/") + p[len(sp.rstrip("/")):]
            if exec_cmd:
                line = [disp if x == "{}" else x for x in exec_cmd]
                out, st = ctx.sh.execute(line, None)
                ctx.out(out, end="")
            elif show_ls:
                ctx.out(long_line(ctx, disp, n))
            else:
                ctx.out(disp or "/")
        for e in errors:
            disp = start if e == sp else start.rstrip("/") + e[len(sp.rstrip("/")):]
            ctx.err("find: '%s': Permission denied" % disp)
            status = 1
    return status


# ------------------------------------------------------------------ éditeur
@command("nano", "vi", "vim", "vim.tiny", "gedit")
def c_nano(ctx):
    files = [a for a in ctx.args if not a.startswith("-") and not a.startswith("+")]
    if not files:
        ctx.err("%s: (simulateur) indique le fichier à éditer, ex. : %s /etc/fstab" % (ctx.name, ctx.name))
        return 1
    p = ctx.path(files[0])
    n = ctx.m.fs.get(p)
    content = ""
    if n is not None:
        if n["t"] == "d":
            ctx.err('"%s" is a directory' % files[0])
            return 1
        try:
            content = ctx.m.fs.read(p, ctx.cred)
        except FSError as e:
            ctx.err("%s: %s: %s" % (ctx.name, files[0], e.msg))
            return 1

    def on_save(text):
        try:
            ctx.m.fs.write(p, text, ctx.cred)
        except FSError as e:
            return "Erreur à l'écriture de %s : %s" % (files[0], e.msg)
        if p == "/etc/fstab":
            ctx.m.fstab_mtime = time.time()
        return None
    editor.edit(ctx.sh, content, p, on_save)
    return 0


# ------------------------------------------------------------------ shell
@command("history")
def c_history(ctx):
    if ctx.args and ctx.args[0] == "-c":
        del ctx.sh.history[:]
        return 0
    for i, l in enumerate(ctx.sh.history, 1):
        ctx.out("%5d  %s" % (i, l))


@command("clear", "reset")
def c_clear(ctx):
    ctx.sh.clear_requested = True
    ctx.sh.write("\033[2J\033[H")


@command("alias")
def c_alias(ctx):
    aliases = ctx.sh.session.aliases
    if not ctx.args:
        for k in sorted(aliases):
            ctx.out("alias %s='%s'" % (k, aliases[k]))
        return 0
    status = 0
    for a in ctx.args:
        if "=" in a:
            k, v = a.split("=", 1)
            aliases[k] = v
        elif a in aliases:
            ctx.out("alias %s='%s'" % (a, aliases[a]))
        else:
            ctx.err("-bash: alias: %s: not found" % a)
            status = 1
    return status


@command("unalias")
def c_unalias(ctx):
    for a in ctx.args:
        if a == "-a":
            ctx.sh.session.aliases.clear()
        elif a in ctx.sh.session.aliases:
            del ctx.sh.session.aliases[a]
        else:
            ctx.err("-bash: unalias: %s: not found" % a)
            return 1


@command("source", ".")
def c_source(ctx):
    if not ctx.args:
        ctx.err("-bash: source: filename argument required")
        return 2
    p = ctx.path(ctx.args[0])
    if not ctx.m.fs.exists(p):
        ctx.err("-bash: %s: No such file or directory" % ctx.args[0])
        return 1
    content = ctx.m.fs.read(p, ctx.cred)
    outs = []
    st = ctx.sh._run_lines(content.splitlines(), outs, None)
    ctx.out("".join(outs), end="")
    return st


@command("bash", "sh")
def c_bash(ctx):
    args = [a for a in ctx.args if a not in ("-x", "-e", "-l")]
    if args and args[0] == "-c" and len(args) > 1:
        out, st = ctx.sh.capture_status(args[1])
        ctx.out(out, end="")
        return st
    if not args:
        ctx.out("(simulateur) sous-shell non simulé : tu restes dans le shell courant.")
        return 0
    p = ctx.path(args[0])
    if not ctx.m.fs.isfile(p):
        ctx.err("%s: %s: No such file or directory" % (ctx.name, args[0]))
        return 127
    out, st = ctx.sh.run_script(p, args[1:])
    ctx.out(out, end="")
    return st


@command("exit", "logout")
def c_exit(ctx):
    code = int(ctx.args[0]) if ctx.args and ctx.args[0].isdigit() else 0
    if len(ctx.sh.sessions) > 1 and not getattr(ctx.sh.session, "script", False) and "0" not in ctx.sh.session.env:
        ctx.sh.sessions.pop()
        ctx.sh.write("logout\n")
        return 0
    raise ExitShell(code)


@command("export")
def c_export(ctx):
    for a in ctx.args:
        if "=" in a:
            k, v = a.split("=", 1)
            ctx.sh.session.env[k] = v
    if not ctx.args:
        for k, v in sorted(ctx.sh.session.env.items()):
            ctx.out('declare -x %s="%s"' % (k, v))


@command("env", "printenv")
def c_env(ctx):
    for k, v in sorted(ctx.sh.session.env.items()):
        if not k.isdigit():
            ctx.out("%s=%s" % (k, v))


@command("test", "[")
def c_test(ctx):
    args = list(ctx.args)
    if ctx.name == "[":
        if not args or args[-1] != "]":
            ctx.err("-bash: [: missing `]'")
            return 2
        args = args[:-1]
    neg = False
    if args and args[0] == "!":
        neg = True
        args = args[1:]
    res = False
    if len(args) == 2:
        op, v = args
        p = ctx.path(v)
        n = ctx.m.fs.get(p)
        if op == "-f":
            res = n is not None and n["t"] == "f"
        elif op == "-d":
            res = n is not None and n["t"] == "d"
        elif op == "-e":
            res = n is not None
        elif op == "-x":
            res = n is not None and can(n, ctx.cred, "x")
        elif op == "-r":
            res = n is not None and can(n, ctx.cred, "r")
        elif op == "-w":
            res = n is not None and can(n, ctx.cred, "w")
        elif op == "-s":
            res = n is not None and bool(n.get("c"))
        elif op == "-z":
            res = v == ""
        elif op == "-n":
            res = v != ""
    elif len(args) == 3:
        a, op, b = args
        try:
            if op in ("=", "=="):
                res = a == b
            elif op == "!=":
                res = a != b
            elif op == "-eq":
                res = int(a) == int(b)
            elif op == "-ne":
                res = int(a) != int(b)
            elif op == "-lt":
                res = int(a) < int(b)
            elif op == "-gt":
                res = int(a) > int(b)
            elif op == "-le":
                res = int(a) <= int(b)
            elif op == "-ge":
                res = int(a) >= int(b)
        except ValueError:
            ctx.err("-bash: [: integer expression expected")
            return 2
    elif len(args) == 1:
        res = args[0] != ""
    if neg:
        res = not res
    return 0 if res else 1


@command("true", ":")
def c_true(ctx):
    return 0


@command("false")
def c_false(ctx):
    return 1


@command("sleep")
def c_sleep(ctx):
    return 0


@command("which")
def c_which(ctx):
    status = 0
    for a in ctx.args:
        if a in ctx.sh.session.aliases:
            ctx.out("alias %s='%s'" % (a, ctx.sh.session.aliases[a]))
            first = ctx.sh.session.aliases[a].split()[0]
            if first in ctx.sh.commands:
                ctx.out("\t/usr/bin/%s" % first)
            continue
        entry = ctx.sh.commands.get(a)
        if entry and (not entry.package or entry.package in ctx.m.packages):
            d = "/usr/sbin/" if ctx.m.fs.exists("/usr/sbin/" + a) else "/usr/bin/"
            ctx.out(d + a)
        else:
            ctx.err("/usr/bin/which: no %s in (/usr/local/bin:/usr/bin:/usr/local/sbin:/usr/sbin)" % a)
            status = 1
    return status


@command("type")
def c_type(ctx):
    status = 0
    for a in ctx.args:
        if a in ctx.sh.session.aliases:
            ctx.out("%s is aliased to `%s'" % (a, ctx.sh.session.aliases[a]))
        elif a in BUILTINS:
            ctx.out("%s is a shell builtin" % a)
        elif a in ctx.sh.commands:
            d = "/usr/sbin/" if ctx.m.fs.exists("/usr/sbin/" + a) else "/usr/bin/"
            ctx.out("%s is %s%s" % (a, d, a))
        else:
            ctx.err("-bash: type: %s: not found" % a)
            status = 1
    return status


@command("date")
def c_date(ctx):
    now = datetime.datetime.now()
    d = ctx.m.today()
    now = now.replace(year=d.year, month=d.month, day=d.day)
    fmt = None
    for a in ctx.args:
        if a.startswith("+"):
            fmt = a[1:]
    if fmt:
        ctx.out(now.strftime(fmt))
    else:
        ctx.out(now.strftime("%a %b %d %H:%M:%S CET %Y").replace(" 0", "  ", 1) if now.day < 10 else now.strftime("%a %b %d %H:%M:%S CET %Y"))


@command("cal")
def c_cal(ctx):
    import calendar
    d = ctx.m.today()
    ctx.out(calendar.month(d.year, d.month), end="")


@command("uname")
def c_uname(ctx):
    a = ctx.args
    if "-a" in a:
        ctx.out("Linux alma 6.12.0-55.el10.x86_64 #1 SMP PREEMPT_DYNAMIC x86_64 x86_64 x86_64 GNU/Linux")
    elif "-r" in a:
        ctx.out("6.12.0-55.el10.x86_64")
    elif "-n" in a:
        ctx.out("alma")
    else:
        ctx.out("Linux")


@command("hostname")
def c_hostname(ctx):
    if "-I" in ctx.args:
        ctx.out(" ".join(a.split("/")[0] for a in ctx.m.net["active"]["addresses"]) + " ")
    else:
        ctx.out("alma")


MAN = {
    "chmod": "chmod MODE FICHIER : change les droits. Octal : 4=r 2=w 1=x (propriétaire, groupe, autres). 1er chiffre optionnel : 4=SUID 2=SGID 1=sticky.",
    "chage": "chage -E AAAA-MM-JJ user : date d'expiration du COMPTE. chage -M N user : durée max du MOT DE PASSE (jours). chage -l user : afficher.",
    "useradd": "useradd [-m] [-e AAAA-MM-JJ] [-g groupe] [-G groupes] nom : crée un utilisateur (home copié depuis /etc/skel).",
    "crontab": "crontab -e : éditer ; -l : lister ; -r : supprimer. Format : minute heure jour_du_mois mois jour_semaine commande.",
    "lvextend": "lvextend -r -L +1G /dev/VG/LV : agrandit le volume logique ; -r agrandit aussi le système de fichiers.",
    "nmcli": "nmcli con show ; nmcli con mod IFACE ipv4.method manual ipv4.addresses IP/MASQUE ipv4.gateway GW ipv4.dns \"DNS1 DNS2\" ; nmcli con up IFACE",
    "setquota": "setquota -u user soft_blocs hard_blocs soft_inodes hard_inodes /point_de_montage",
    "exportfs": "exportfs -ra : relit /etc/exports ; exportfs -v : affiche les partages actifs.",
    "find": "find CHEMIN [-name motif] [-user u] [-perm -4000] [-type f|d]",
    "iptables": "iptables -F ; iptables -P INPUT DROP ; iptables -A INPUT -p tcp --dport 22 -j ACCEPT ; iptables -L -n",
    "systemctl": "systemctl start|stop|restart|status|enable|disable|is-enabled UNITÉ ; systemctl daemon-reload",
    "fdisk": "fdisk /dev/sda puis : n (nouvelle), p (primaire), numéro, premier secteur, +1G, t (type) 8e (LVM), w (écrire).",
    "mount": "mount : liste les montages. mount -o remount[,ro] /point : remonte avec les options de /etc/fstab.",
    "quotacheck": "quotacheck -cum /home : crée le fichier aquota.user (c=créer, u=utilisateurs, m=sans remonter en ro).",
}


@command("man", "help", "info")
def c_man(ctx):
    if not ctx.args:
        ctx.out("What manual page do you want?\nFor example, try 'man man'.")
        return 1
    a = ctx.args[-1]
    if a in MAN:
        ctx.out("%s(8)   [page simplifiée du simulateur]\n\n  %s" % (a.upper(), MAN[a]))
        return 0
    if a in ctx.sh.commands:
        ctx.out("%s : (simulateur) pas de page détaillée. Essaie « %s --help » ou la commande « aide »." % (a, a))
        return 0
    ctx.err("No manual entry for %s" % a)
    return 16


@command("du")
def c_du(ctx):
    args = [a for a in ctx.args if not a.startswith("-")] or ["."]
    for a in args:
        total = 0
        for p, n in ctx.m.fs.walk(ctx.path(a), ctx.cred):
            total += max(4, (size_of(n) + 4095) // 4096 * 4)
        ctx.out("%s\t%s" % (human(total * 1024) if "-sh" in ctx.args or "-h" in ctx.args else total, a))
