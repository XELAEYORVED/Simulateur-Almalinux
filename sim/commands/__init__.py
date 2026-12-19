"""Registre des commandes Linux simulées."""
import getopt


class Cmd(object):
    def __init__(self, func, root=False, package=None):
        self.func = func
        self.root = root
        self.package = package


REGISTRY = {}


def command(*names, **kw):
    def deco(f):
        for n in names:
            REGISTRY[n] = Cmd(f, kw.get("root", False), kw.get("package"))
        return f
    return deco


def opts(ctx, short, long_opts=(), gnu=True):
    """getopt ; en cas d'erreur, affiche un message à la Linux et retourne None."""
    try:
        if gnu:
            o, a = getopt.gnu_getopt(ctx.args, short, list(long_opts))
        else:
            o, a = getopt.getopt(ctx.args, short, list(long_opts))
    except getopt.GetoptError as e:
        opt = e.opt
        if e.msg.startswith("option") and "requires argument" in e.msg:
            ctx.err("%s: option requires an argument -- '%s'" % (ctx.name, opt))
        else:
            if len(opt) > 1:
                ctx.err("%s: unrecognized option '--%s'" % (ctx.name, opt))
            else:
                ctx.err("%s: invalid option -- '%s'" % (ctx.name, opt))
        ctx.err("Try '%s --help' for more information." % ctx.name)
        return None
    return o, a


from . import fichiers, utilisateurs, droits, reseau, stockage, systeme  # noqa: E402,F401
