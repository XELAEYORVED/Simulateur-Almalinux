"""Système : systemctl, iptables, crontab, dnf, NFS, reboot, free/top/vmstat..."""
import datetime
import re
import shlex
import time

from . import command
from ..fs import FSError, norm
from ..machine import UNITS, parse_unit
from .. import editor, ui

# ====================================================================== systemd


def unit_name(n):
    if "." not in n:
        return n + ".service"
    return n


def unit_exists(m, name):
    if m.unit_path(name):
        return True
    return False


def unit_content(m, name):
    p = m.unit_path(name)
    return m.fs.read(p) if p else None


def loaded_content(m, name):
    """Contenu tel que systemd le connaît (dernier daemon-reload)."""
    loaded = m.systemd["loaded"]
    if name not in loaded:
        c = unit_content(m, name)
        if c is not None:
            loaded[name] = c
        return c
    return loaded[name]


def changed_on_disk(m, name):
    return name in m.systemd["loaded"] and unit_content(m, name) is not None and \
        m.systemd["loaded"][name] != unit_content(m, name)


def warn_changed(ctx, name):
    if changed_on_disk(ctx.m, name):
        ctx.err("Warning: The unit file, source configuration file or drop-ins of %s changed on disk. "
                "Run 'systemctl daemon-reload' to reload units." % name)
        ctx.auto_help("tu as modifié le fichier .service : il faut « systemctl daemon-reload » pour que systemd le relise.")


def start_unit(sh, name, out=None):
    """Démarre une unité. Retourne (ok, message_erreur)."""
    m = sh.m
    content = loaded_content(m, name)
    if content is None:
        return False, "Unit %s not found." % name
    u = parse_unit(content)
    svc = u.get("Service", {})
    execs = svc.get("ExecStart", [])
    now = time.time()
    m.systemd["since"][name] = now
    builtin = name in UNITS and m.unit_path(name) and m.unit_path(name).startswith("/usr/lib")
    if builtin:
        m.systemd["active"][name] = "active"
        m.systemd["result"][name] = {"code": 0, "exec": execs[0] if execs else ""}
        if name == "nfs-server.service":
            from .systeme import exportfs_apply
            exportfs_apply(m, None)
            m.systemd["active"]["rpcbind.service"] = "active"
        return True, None
    if not execs:
        m.systemd["active"][name] = "failed"
        return False, "Unit %s has a bad unit file setting." % name
    exe = execs[0]
    parts = shlex.split(exe.lstrip("-@+!"))
    script = None
    args = []
    if parts and parts[0].rsplit("/", 1)[-1] in ("bash", "sh") and len(parts) > 1:
        script, args = parts[1], parts[2:]
        need_x = False
    elif parts:
        script, args = parts[0], parts[1:]
        need_x = True
    code = 0
    status_txt = "0/SUCCESS"
    if not script or not script.startswith("/"):
        code, status_txt = 203, "203/EXEC"
    else:
        node = m.fs.get(script)
        if node is None or node["t"] != "f" or (need_x and not node["m"] & 0o111):
            code, status_txt = 203, "203/EXEC"
        else:
            from ..shell import Session
            sh.sessions.append(Session("root", "/", {"HOME": "/root", "USER": "root", "0": script}, {}))
            saved_assist = sh.assist
            sh.assist = False
            try:
                o, st = sh.run_script(script, args)
            finally:
                sh.sessions.pop()
                sh.assist = saved_assist
            m.systemd.setdefault("journal", {})[name] = o
            if st:
                code, status_txt = st, "%d/FAILURE" % st
    m.systemd["result"][name] = {"code": code, "exec": exe, "status": status_txt}
    remain = svc.get("RemainAfterExit", ["no"])[-1].lower() in ("yes", "true", "1")
    typ = svc.get("Type", ["simple"])[-1]
    if code:
        m.systemd["active"][name] = "failed"
        return False, "Job for %s failed because the control process exited with error code.\n" \
                      "See \"systemctl status %s\" and \"journalctl -xeu %s\" for details." % (name, name, name)
    if typ == "oneshot" and remain or remain:
        m.systemd["active"][name] = "exited"
    elif typ == "oneshot":
        m.systemd["active"][name] = "inactive"
    else:
        m.systemd["active"][name] = "dead-ok"
    return True, None


def enable_unit(ctx, name):
    m = ctx.m
    content = unit_content(m, name)
    u = parse_unit(content)
    inst = u.get("Install", {})
    targets = []
    for v in inst.get("WantedBy", []) + inst.get("RequiredBy", []):
        targets.extend(v.split())
    if not targets:
        ctx.err("The unit files have no installation config (WantedBy=, RequiredBy=, UpheldBy=,\n"
                "Also=, or Alias= settings in the [Install] section, and DefaultInstance= for\n"
                "template units). This means they are not meant to be enabled or disabled using systemctl.")
        ctx.auto_help("il manque la section [Install] avec WantedBy=multi-user.target (ou graphical.target) dans le fichier.")
        return 0
    src = m.unit_path(name)
    for t in targets:
        d = "/etc/systemd/system/%s.wants" % t
        if not m.fs.exists(d):
            m.fs.mkdir(d, None, mode=0o755, parents=True)
        link = d + "/" + name
        if m.fs.get(link, follow=False) is None:
            m.fs.symlink(src, link)
            ctx.out("Created symlink '%s' → '%s'." % (link, src))
    return 0


def disable_unit(ctx, name):
    m = ctx.m
    for t in m.unit_enabled_targets(name):
        link = "/etc/systemd/system/%s.wants/%s" % (t, name)
        m.fs.remove(link)
        ctx.out("Removed '%s'." % link)


def is_enabled(m, name):
    if m.unit_enabled_targets(name):
        return "enabled"
    c = unit_content(m, name)
    if c is not None and not parse_unit(c).get("Install"):
        return "static"
    return "disabled"


def fmt_since(ts):
    d = datetime.datetime.fromtimestamp(ts)
    ago = int(time.time() - ts)
    if ago < 60:
        a = "%ds ago" % ago
    elif ago < 3600:
        a = "%dmin ago" % (ago // 60)
    else:
        a = "%dh %dmin ago" % (ago // 3600, ago % 3600 // 60)
    return "%s CET; %s" % (d.strftime("%a %Y-%m-%d %H:%M:%S"), a)


def _status(ctx, name):
    m = ctx.m
    content = loaded_content(m, name)
    if content is None:
        ctx.err("Unit %s could not be found." % name)
        return 4
    u = parse_unit(content)
    desc = u.get("Unit", {}).get("Description", [name])[-1]
    state = m.systemd["active"].get(name, "inactive")
    path = m.unit_path(name)
    en = is_enabled(m, name)
    dot = {"active": ui.green("●"), "exited": ui.green("●"), "failed": ui.red("×")}.get(state, "○")
    ctx.out("%s %s - %s" % (dot, name, desc))
    ctx.out("     Loaded: loaded (%s; %s; preset: disabled)" % (path, en))
    since = m.systemd["since"].get(name)
    res = m.systemd["result"].get(name, {})
    if state == "active":
        ctx.out("     Active: active (running) since %s" % fmt_since(since or time.time()))
    elif state == "exited":
        ctx.out("     Active: active (exited) since %s" % fmt_since(since or time.time()))
    elif state == "failed":
        ctx.out("     Active: failed (Result: exit-code) since %s" % fmt_since(since or time.time()))
    else:
        ctx.out("     Active: inactive (dead)" + ((" since %s" % fmt_since(since)) if since else ""))
    if res.get("exec") and path and not path.startswith("/usr/lib"):
        ctx.out("    Process: 4242 ExecStart=%s (code=exited, status=%s)" % (res["exec"], res.get("status", "0/SUCCESS")))
        ctx.out("   Main PID: 4242 (code=exited, status=%s)" % res.get("status", "0/SUCCESS"))
    elif state == "active":
        exe = u.get("Service", {}).get("ExecStart", [""])[-1]
        ctx.out("   Main PID: 1%03d (%s)\n      Tasks: 1 (limit: 22950)\n     CGroup: /system.slice/%s\n             └─1%03d %s"
                % (len(name), exe.split()[0].rsplit("/", 1)[-1] if exe else name, name, len(name), exe))
    elif not since:
        exe = u.get("Service", {}).get("ExecStart", [""])[-1]
        if exe:
            ctx.out("   (ExecStart=%s)" % exe) if ctx.sh.assist else None
    journal = m.systemd.get("journal", {}).get(name)
    if journal:
        for l in journal.strip().split("\n")[-3:]:
            ctx.out("alma %s[4242]: %s" % (name.split(".")[0], l))
    warn_changed(ctx, name)
    return 0 if state in ("active", "exited") else 3


@command("systemctl")
def c_systemctl(ctx):
    args = [a for a in ctx.args if a not in ("--no-pager", "-l", "--full", "-q", "--quiet")]
    now = "--now" in args
    args = [a for a in args if a != "--now"]
    m = ctx.m
    if not args:
        args = ["list-units"]
    verb = args[0]
    units = [unit_name(a) for a in args[1:] if not a.startswith("-")]
    root_verbs = {"start", "stop", "restart", "reload", "enable", "disable", "daemon-reload", "set-default",
                  "reboot", "poweroff", "mask", "unmask", "try-restart", "reload-or-restart"}
    if verb in root_verbs and not ctx.is_root:
        ctx.err("Failed to %s: Access denied" % verb)
        return 1
    if verb == "daemon-reload":
        for d in ("/etc/systemd/system", "/usr/lib/systemd/system"):
            node = m.fs.get(d)
            for nm, child in (node["k"].items() if node else []):
                if child["t"] == "f" and nm.endswith((".service", ".target", ".timer", ".mount")):
                    if d == "/usr/lib/systemd/system" and m.fs.isfile("/etc/systemd/system/" + nm):
                        continue
                    m.systemd["loaded"][nm] = child["c"]
        m.systemd["reloaded_at"] = time.time()
        return 0
    if verb in ("reboot",):
        return reboot(ctx, confirm=True)
    if verb in ("poweroff", "halt"):
        ctx.out("(simulateur) éteindre la machine terminerait l'examen : commande ignorée.")
        return 0
    if verb == "get-default":
        ctx.out(m.systemd["default"])
        return 0
    if verb == "set-default":
        if units:
            m.systemd["default"] = units[0]
            ctx.out("Created symlink '/etc/systemd/system/default.target' → '/usr/lib/systemd/system/%s'." % units[0])
        return 0
    if verb == "default":
        if m.boot.get("emergency"):
            return boot(ctx.sh, ctx)
        return 0
    if verb in ("list-units", "list-unit-files"):
        names = set()
        for d in ("/usr/lib/systemd/system", "/etc/systemd/system"):
            node = m.fs.get(d)
            for nm, child in (node["k"].items() if node else []):
                if nm.endswith(".service") and child["t"] == "f":
                    names.add(nm)
        if verb == "list-units":
            ctx.out("  UNIT                         LOAD   ACTIVE   SUB     DESCRIPTION")
            for nm in sorted(names):
                st = m.systemd["active"].get(nm)
                if st in ("active", "exited", "failed"):
                    desc = parse_unit(unit_content(m, nm)).get("Unit", {}).get("Description", [nm])[-1]
                    sub = {"active": "running", "exited": "exited", "failed": "failed"}[st]
                    act = "failed" if st == "failed" else "active"
                    ctx.out("  %-28s loaded %-8s %-7s %s" % (nm, act, sub, desc))
        else:
            ctx.out("UNIT FILE                    STATE           PRESET")
            for nm in sorted(names):
                ctx.out("%-28s %-15s disabled" % (nm, is_enabled(m, nm)))
        return 0
    if not units:
        ctx.err("Too few arguments.")
        return 1
    status = 0
    for name in units:
        if name.endswith(".target") and verb in ("status", "is-active", "is-enabled"):
            ctx.out("active" if verb == "is-active" else "static" if verb == "is-enabled" else "● %s\n     Loaded: loaded\n     Active: active since boot" % name)
            continue
        if not unit_exists(m, name):
            if verb == "status":
                ctx.err("Unit %s could not be found." % name)
                status = 4
            elif verb in ("is-active",):
                ctx.out("inactive")
                status = 3
            elif verb == "is-enabled":
                ctx.err("Failed to get unit file state for %s: No such file or directory" % name)
                status = 1
            else:
                ctx.err("Failed to %s %s: Unit %s not found." % (verb if verb != "enable" else "enable unit", name, name)
                        if verb not in ("enable", "disable") else
                        "Failed to %s unit: Unit file %s does not exist." % (verb, name))
                if name.startswith("nfs"):
                    ctx.auto_help("le service NFS vient du paquet nfs-utils : « dnf install nfs-utils ».")
                status = 5 if verb not in ("enable", "disable") else 1
            continue
        if verb in ("start", "restart", "reload", "try-restart", "reload-or-restart"):
            warn_changed(ctx, name)
            ok, err = start_unit(ctx.sh, name)
            if not ok:
                ctx.err(err if err.startswith("Job") else "Failed to start %s: %s" % (name, err))
                status = 1
        elif verb == "stop":
            m.systemd["active"][name] = "inactive"
            m.systemd["since"][name] = time.time()
            if name == "nfs-server.service":
                m.nfs["exported"] = []
        elif verb == "enable":
            enable_unit(ctx, name)
            if now:
                ok, err = start_unit(ctx.sh, name)
                if not ok:
                    ctx.err(err)
                    status = 1
        elif verb == "disable":
            disable_unit(ctx, name)
            if now:
                m.systemd["active"][name] = "inactive"
        elif verb == "status":
            st = _status(ctx, name)
            status = status or st
        elif verb == "is-enabled":
            e = is_enabled(m, name)
            ctx.out(e)
            if e == "disabled":
                status = 1
        elif verb == "is-active":
            st = m.systemd["active"].get(name, "inactive")
            ctx.out({"exited": "active", "dead-ok": "inactive"}.get(st, st))
            if st not in ("active", "exited"):
                status = 3
        elif verb == "cat":
            ctx.out("# %s" % m.unit_path(name))
            ctx.out(unit_content(m, name), end="")
        elif verb in ("mask", "unmask"):
            pass
        else:
            ctx.err("Unknown command verb '%s'." % verb)
            return 1
    return status


@command("journalctl")
def c_journalctl(ctx):
    args = ctx.args
    unit = None
    for i, a in enumerate(args):
        if a in ("-u", "--unit") and i + 1 < len(args):
            unit = unit_name(args[i + 1])
        elif a.startswith("-xeu") and i + 1 < len(args):
            unit = unit_name(args[i + 1])
    if unit:
        j = ctx.m.systemd.get("journal", {}).get(unit, "")
        res = ctx.m.systemd["result"].get(unit, {})
        ctx.out("%s alma systemd[1]: Starting %s..." % (ctx.m.today().strftime("%b %d"), unit))
        for l in j.strip().split("\n") if j.strip() else []:
            ctx.out("%s alma %s[4242]: %s" % (ctx.m.today().strftime("%b %d"), unit.split(".")[0], l))
        if res.get("code"):
            ctx.out("%s alma systemd[1]: %s: Main process exited, code=exited, status=%s" % (
                ctx.m.today().strftime("%b %d"), unit, res.get("status")))
            if res.get("code") == 203:
                ctx.out("%s alma (script)[4242]: %s: Unable to locate executable '%s': No such file or directory / Permission denied"
                        % (ctx.m.today().strftime("%b %d"), unit, res.get("exec")))
        return 0
    ctx.out("-- Boot %s --" % ("a1b2c3" * 5))
    ctx.out("%s alma systemd[1]: Started Session 1 of User root." % ctx.m.today().strftime("%b %d"))
    if ctx.m.boot.get("emergency"):
        ctx.out("%s alma systemd[1]: %s" % (ctx.m.today().strftime("%b %d"), ctx.m.boot.get("reason", "")))
        ctx.out("%s alma systemd[1]: Dependency failed for Local File Systems." % ctx.m.today().strftime("%b %d"))
    return 0


# ====================================================================== iptables
CHAINS = ("INPUT", "FORWARD", "OUTPUT")
TARGETS = ("ACCEPT", "DROP", "REJECT", "LOG", "RETURN")
PORTNAMES = {20: "ftp-data", 21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "domain", 80: "http",
             110: "pop3", 143: "imap2", 443: "https", 2049: "nfs", 3306: "mysql"}
IPT = "iptables v1.8.11 (nf_tables)"


def parse_rule(tokens):
    """Liste de tokens -> dict de règle ; lève ValueError(message)."""
    r = {"proto": "all", "src": "", "dst": "", "in": "", "out": "", "dports": [], "sports": [], "state": [],
         "target": "", "match": [], "neg_proto": False}
    i = 0
    modules = []
    while i < len(tokens):
        t = tokens[i]
        v = tokens[i + 1] if i + 1 < len(tokens) else None

        def need():
            if v is None:
                raise ValueError("%s: option \"%s\" requires an argument" % (IPT, t))
            return v
        if t in ("-p", "--protocol"):
            r["proto"] = need().lower()
            if r["proto"] not in ("tcp", "udp", "icmp", "all"):
                raise ValueError("%s: unknown protocol \"%s\" specified" % (IPT, v))
            i += 2
        elif t in ("-s", "--source"):
            r["src"] = need()
            i += 2
        elif t in ("-d", "--destination"):
            r["dst"] = need()
            i += 2
        elif t in ("-i", "--in-interface"):
            r["in"] = need()
            i += 2
        elif t in ("-o", "--out-interface"):
            r["out"] = need()
            i += 2
        elif t in ("-m", "--match"):
            mod = need()
            if mod not in ("state", "conntrack", "tcp", "udp", "multiport", "comment", "icmp"):
                raise ValueError("%s: Couldn't load match `%s':No such file or directory" % (IPT, mod))
            modules.append(mod)
            r["match"].append(mod)
            i += 2
        elif t in ("--dport", "--destination-port", "--sport", "--source-port"):
            if r["proto"] not in ("tcp", "udp"):
                raise ValueError("%s: unknown option \"%s\"" % (IPT, t))
            val = need()
            ports = []
            for p in val.replace(":", "-").split(","):
                if "-" in p:
                    a, b = p.split("-")
                    ports.append((int(a), int(b)))
                elif p.isdigit():
                    ports.append((int(p), int(p)))
                else:
                    num = {v2: k2 for k2, v2 in PORTNAMES.items()}.get(p)
                    if num is None:
                        raise ValueError("%s: invalid port/service `%s' specified" % (IPT, p))
                    ports.append((num, num))
            if len(ports) > 1:
                raise ValueError("%s: invalid port/service `%s' specified" % (IPT, val))
            r["dports" if "d" in t[2:4] else "sports"] = ports
            i += 2
        elif t in ("--dports", "--sports", "--destination-ports"):
            if "multiport" not in modules:
                raise ValueError("%s: unknown option \"%s\"" % (IPT, t))
            val = need()
            ports = []
            for p in val.split(","):
                if ":" in p:
                    a, b = p.split(":")
                    ports.append((int(a), int(b)))
                else:
                    ports.append((int(p), int(p)))
            r["dports" if "d" in t[2:4] else "sports"] = ports
            r["multiport"] = True
            i += 2
        elif t in ("--state", "--ctstate"):
            if (t == "--state" and "state" not in modules) or (t == "--ctstate" and "conntrack" not in modules):
                raise ValueError("%s: unknown option \"%s\"" % (IPT, t))
            states = need().upper().split(",")
            for s in states:
                if s not in ("NEW", "ESTABLISHED", "RELATED", "INVALID", "UNTRACKED"):
                    raise ValueError("%s: Bad ctstate \"%s\"" % (IPT, s))
            r["state"] = states
            r["state_kw"] = "ctstate" if t == "--ctstate" else "state"
            i += 2
        elif t in ("-j", "--jump"):
            tg = need()
            if tg not in TARGETS:
                raise ValueError("%s: Couldn't load target `%s':No such file or directory" % (IPT, tg))
            r["target"] = tg
            i += 2
        elif t == "--comment":
            i += 2
        elif t == "--reject-with" or t == "--log-prefix":
            i += 2
        else:
            raise ValueError("Bad argument `%s'" % t)
    return r


def rule_matches(r, pkt):
    if r["proto"] != "all" and r["proto"] != pkt["proto"]:
        return False
    if r["in"] and r["in"] != pkt["iface"]:
        return False
    if r["src"] and r["src"] not in ("0.0.0.0/0", pkt.get("src")):
        import ipaddress
        try:
            if ipaddress.IPv4Address(pkt.get("src", "10.9.9.9")) not in ipaddress.IPv4Network(r["src"], strict=False):
                return False
        except ValueError:
            return False
    if r["dports"]:
        if not any(a <= pkt["dport"] <= b for a, b in r["dports"]):
            return False
    if r["state"]:
        if pkt["state"] not in r["state"]:
            return False
    return True


def evaluate(ipt, pkt, chain="INPUT"):
    """Retourne la cible finale (ACCEPT / DROP / REJECT) pour un paquet."""
    for r in ipt["rules"][chain]:
        if r["target"] in ("ACCEPT", "DROP", "REJECT") and rule_matches(r, pkt):
            return r["target"]
    return ipt["policy"][chain]


def _rule_extra(r, numeric):
    extra = []
    if r.get("multiport") and r["dports"]:
        extra.append("multiport dports " + ",".join(str(a) if a == b else "%d:%d" % (a, b) for a, b in r["dports"]))
    elif r["dports"]:
        a, b = r["dports"][0]
        if a == b:
            extra.append("%s dpt:%s" % (r["proto"], a if numeric else PORTNAMES.get(a, a)))
        else:
            extra.append("%s dpts:%d:%d" % (r["proto"], a, b))
    if r["state"]:
        extra.append("%s %s" % (r.get("state_kw", "state"), ",".join(r["state"])))
    return " ".join(extra)


def _rule_spec(r):
    s = []
    if r["src"]:
        s += ["-s", r["src"]]
    if r["in"]:
        s += ["-i", r["in"]]
    if r["proto"] != "all":
        s += ["-p", r["proto"]]
    if r["state"]:
        kw = r.get("state_kw", "state")
        s += ["-m", "conntrack" if kw == "ctstate" else "state", "--" + kw, ",".join(r["state"])]
    if r.get("multiport"):
        s += ["-m", "multiport", "--dports", ",".join(str(a) for a, b in r["dports"])]
    elif r["dports"]:
        s += ["-m", r["proto"], "--dport", str(r["dports"][0][0])]
    s += ["-j", r["target"]]
    return " ".join(s)


@command("iptables")
def c_iptables(ctx):
    if not ctx.is_root:
        ctx.err("%s: Could not fetch rule set generation id: Permission denied (you must be root)" % IPT)
        return 4
    args = list(ctx.args)
    ipt = ctx.m.iptables
    table = "filter"
    if "-t" in args:
        i = args.index("-t")
        table = args[i + 1] if i + 1 < len(args) else "filter"
        del args[i:i + 2]
    numeric = "-n" in args or any(re.match(r"^-[A-Za-z]*n[A-Za-z]*$", a) and "L" in a for a in args)
    verbose = "-v" in args
    linenum = "--line-numbers" in args
    args = [a for a in args if a not in ("-n", "-v", "--line-numbers", "-nv", "-vn")]
    if not args:
        ctx.err("%s: no command specified\nTry `iptables -h' or 'iptables --help' for more information." % IPT)
        return 2
    cmd = args[0]
    if re.match(r"^-[LS]n?v?$|^-n[LS]$|^-vnL$|^-nvL$", cmd):
        cmd = "-L" if "L" in cmd else "-S"
    rest = args[1:]
    if table != "filter":
        ctx.out("(simulateur) table %s : non simulée, seule la table filter compte pour l'examen." % table)
        return 0

    def chain_ok(c):
        if c not in CHAINS:
            ctx.err("iptables: No chain/target/match by that name.")
            if c.upper() in CHAINS:
                ctx.auto_help("les noms de chaînes sont en MAJUSCULES : %s" % c.upper())
            return False
        return True
    if cmd in ("-F", "--flush"):
        if rest:
            if not chain_ok(rest[0]):
                return 1
            ipt["rules"][rest[0]] = []
        else:
            for c in CHAINS:
                ipt["rules"][c] = []
        return 0
    if cmd in ("-X", "--delete-chain", "-Z", "--zero"):
        return 0
    if cmd in ("-P", "--policy"):
        if len(rest) != 2:
            ctx.err("%s: -P requires a chain and a policy" % IPT)
            return 2
        c, pol = rest
        if not chain_ok(c):
            return 1
        if pol not in ("ACCEPT", "DROP"):
            ctx.err("iptables: Bad policy name. Run `dmesg' for more information.")
            return 1
        ipt["policy"][c] = pol
        return 0
    if cmd in ("-A", "--append", "-I", "--insert", "-D", "--delete"):
        if not rest:
            ctx.err("%s: option \"%s\" requires an argument" % (IPT, cmd))
            return 2
        c = rest[0]
        if not chain_ok(c):
            return 1
        spec = rest[1:]
        pos = None
        if cmd in ("-I", "--insert", "-D", "--delete") and spec and spec[0].isdigit():
            pos = int(spec[0])
            spec = spec[1:]
        if cmd in ("-D", "--delete") and pos is not None and not spec:
            if not 1 <= pos <= len(ipt["rules"][c]):
                ctx.err("iptables: Index of deletion too big.")
                return 1
            del ipt["rules"][c][pos - 1]
            return 0
        try:
            r = parse_rule(spec)
        except ValueError as e:
            ctx.err(str(e))
            ctx.err("Try `iptables -h' or 'iptables --help' for more information.")
            if "--dport" in str(e):
                ctx.auto_help("--dport exige un protocole avant : -p tcp --dport 22")
            if "--state" in str(e):
                ctx.auto_help("--state exige le module : -m state --state ESTABLISHED,RELATED")
            return 2
        if not r["target"]:
            ctx.auto_help("règle sans -j (cible) : elle ne fait rien. Ajoute -j ACCEPT ou -j DROP.")
        if cmd in ("-D", "--delete"):
            for k, existing in enumerate(ipt["rules"][c]):
                if _rule_spec(existing) == _rule_spec(r):
                    del ipt["rules"][c][k]
                    return 0
            ctx.err("iptables: Bad rule (does a matching rule exist in that chain?).")
            return 1
        if cmd in ("-I", "--insert"):
            ipt["rules"][c].insert((pos or 1) - 1, r)
        else:
            ipt["rules"][c].append(r)
        return 0
    if cmd in ("-L", "--list"):
        chains = [rest[0]] if rest else list(CHAINS)
        for idx, c in enumerate(chains):
            if not chain_ok(c):
                return 1
            if idx:
                ctx.out("")
            ctx.out("Chain %s (policy %s%s)" % (c, ipt["policy"][c], " 0 packets, 0 bytes" if verbose else ""))
            ctx.out(("num  " if linenum else "") + "target     prot opt source               destination         ")
            for k, r in enumerate(ipt["rules"][c], 1):
                src = r["src"] or ("0.0.0.0/0" if numeric else "anywhere")
                dst = r["dst"] or ("0.0.0.0/0" if numeric else "anywhere")
                line = "%-10s %-4s --  %-20s %-20s %s" % (r["target"], r["proto"], src, dst, _rule_extra(r, numeric))
                if r["in"] and verbose:
                    line += " in:" + r["in"]
                ctx.out(("%-4d " % k if linenum else "") + line.rstrip())
        return 0
    if cmd in ("-S", "--list-rules"):
        for c in CHAINS:
            ctx.out("-P %s %s" % (c, ipt["policy"][c]))
        for c in CHAINS:
            for r in ipt["rules"][c]:
                ctx.out("-A %s %s" % (c, _rule_spec(r)))
        return 0
    if cmd in ("-N", "--new-chain"):
        ctx.err("(simulateur) les chaînes personnalisées ne sont pas simulées.")
        return 1
    ctx.err("%s: unknown option \"%s\"\nTry `iptables -h' or 'iptables --help' for more information." % (IPT, cmd))
    return 2


@command("iptables-save")
def c_iptables_save(ctx):
    ctx.out("# Generated by iptables-save v1.8.11 (nf_tables)\n*filter")
    for c in CHAINS:
        ctx.out(":%s %s [0:0]" % (c, ctx.m.iptables["policy"][c]))
    for c in CHAINS:
        for r in ctx.m.iptables["rules"][c]:
            ctx.out("-A %s %s" % (c, _rule_spec(r)))
    ctx.out("COMMIT")


# ====================================================================== cron
FIELDS = [("minute", 0, 59), ("hour", 0, 23), ("day-of-month", 1, 31), ("month", 1, 12), ("day-of-week", 0, 7)]
FIELDS_FR = {"minute": "minutes (0-59)", "hour": "heures (0-23)", "day-of-month": "jour du mois (1-31)",
             "month": "mois (1-12)", "day-of-week": "jour de la semaine (0-7)"}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DAYS = "sun mon tue wed thu fri sat".split()


def _field_ok(val, lo, hi, names=None):
    for item in val.split(","):
        if not item:
            return False
        step = None
        if "/" in item:
            item, step = item.split("/", 1)
            if not step.isdigit() or int(step) == 0:
                return False
        if item == "*":
            continue
        rng = item.split("-")
        if len(rng) > 2:
            return False
        nums = []
        for x in rng:
            x = x.lower()
            if names and x in names:
                nums.append(names.index(x) + (1 if names is MONTHS else 0))
            elif x.isdigit():
                nums.append(int(x))
            else:
                return False
        if any(not lo <= n <= hi for n in nums):
            return False
        if len(nums) == 2 and nums[0] > nums[1]:
            return False
    return True


def validate_cron_line(line, system=False):
    """None si la ligne est valide, sinon (code_anglais, explication_fr)."""
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", s):
        return None
    if s.startswith("@"):
        kw = s.split()[0]
        if kw not in ("@reboot", "@yearly", "@annually", "@monthly", "@weekly", "@daily", "@midnight", "@hourly"):
            return ("bad time specifier", "mot-clé « %s » inconnu" % kw)
        return None
    parts = s.split(None, 6 if system else 5)
    if len(parts) < 6:
        return ("bad command" if len(parts) == 5 else "bad %s" % FIELDS[min(len(parts), 4)][0],
                "il faut 5 champs de temps + une commande (trouvé %d élément(s))" % len(parts))
    for (name, lo, hi), val in zip(FIELDS, parts[:5]):
        names = MONTHS if name == "month" else (DAYS if name == "day-of-week" else None)
        if not _field_ok(val, lo, hi, names):
            return ("bad %s" % name, "le champ %s vaut « %s » : invalide" % (FIELDS_FR[name], val))
    return None


def crontab_path(user):
    return "/var/spool/cron/" + user


def check_crontab_text(text):
    for i, l in enumerate(text.split("\n"), 1):
        r = validate_cron_line(l)
        if r:
            return i, r
    return None


@command("crontab")
def c_crontab(ctx):
    args = list(ctx.args)
    user = ctx.user
    if "-u" in args:
        i = args.index("-u")
        if i + 1 >= len(args):
            ctx.err("crontab: option requires an argument -- 'u'")
            return 1
        if not ctx.is_root:
            ctx.err("must be privileged to use -u")
            return 1
        user = args[i + 1]
        del args[i:i + 2]
        if not ctx.m.user(user):
            ctx.err("crontab: user '%s' unknown" % user)
            return 1
    m = ctx.m
    path = crontab_path(user)
    if not args:
        ctx.err("crontab: usage error: file name or - (for stdin) must be specified")
        return 1
    a = args[0]
    if a == "-l":
        if not m.fs.exists(path):
            ctx.err("no crontab for %s" % user)
            return 1
        ctx.out(m.fs.read(path), end="")
        return 0
    if a == "-r":
        if not m.fs.exists(path):
            ctx.err("no crontab for %s" % user)
            return 1
        m.fs.remove(path)
        return 0
    if a == "-e":
        content = m.fs.read(path) if m.fs.exists(path) else ""
        if not content:
            ctx.say(ui.dim("(crontab vide) format : minute heure jour_du_mois mois jour_semaine commande"))

        def on_save(text):
            err = check_crontab_text(text)
            if err:
                line, (code, fr) = err
                msg = '"/tmp/crontab.Xq2Jz1":%d: %s\nerrors in crontab file, can\'t install.' % (line, code)
                if ctx.sh.assist:
                    msg += "\n💡 Ligne %d : %s. Corrige la ligne avec « r %d ... » puis wq." % (line, fr, line)
                else:
                    msg += "\nDo you want to retry the same edit? (y/n) y"
                return msg
            m.fs.write(path, text, None, mode=0o600, uid=m.user(user)["uid"] if m.user(user) else 0)
            ctx.say("crontab: installing new crontab")
            return None
        editor.edit(ctx.sh, content, "/tmp/crontab.Xq2Jz1", on_save)
        return 0
    # installation depuis un fichier ou stdin
    if a == "-":
        text = ctx.stdin or ""
    else:
        try:
            text = m.fs.read(ctx.path(a), ctx.cred)
        except FSError as e:
            ctx.err("crontab: %s: %s" % (a, e.msg))
            return 1
    err = check_crontab_text(text)
    if err:
        line, (code, fr) = err
        ctx.err('"-":%d: %s\nerrors in crontab file, can\'t install.' % (line, code))
        ctx.auto_help("ligne %d : %s" % (line, fr))
        return 1
    m.fs.write(path, text, None, mode=0o600)
    return 0


# ====================================================================== paquets
AVAILABLE = {"nfs-utils": "1:2.6.4-0.el10", "httpd": "2.4.62-1.el10", "vsftpd": "3.0.5-8.el10",
             "vim-enhanced": "2:9.1.083-2.el10", "tree": "2.1.0-8.el10", "mc": "1:4.8.31-4.el10",
             "wget": "1.24.5-5.el10", "net-tools": "2.0-0.69.el10", "bash-completion": "1:2.11-16.el10",
             "tar": "2:1.35-4.el10", "iptables-services": "1.5.11-1.el10", "samba": "4.20.2-2.el10",
             "quota": "1:4.09-9.el10", "nano": "8.1-2.el10", "cronie": "1.7.0-6.el10", "firewalld": "2.2.1-1.el10",
             "lvm2": "2.03.24-1.el10", "chrony": "4.6-1.el10", "openssh-server": "9.8p1-3.el10",
             "e2fsprogs": "1.47.1-3.el10", "xfsprogs": "6.5.0-4.el10", "NetworkManager": "1:1.48.10-1.el10"}


def install_package(m, pkg):
    if pkg in m.packages:
        return
    m.packages.append(pkg)
    if pkg == "nfs-utils":
        for name in ("nfs-server.service", "rpcbind.service"):
            m._write_builtin_unit(name)
        for b in ("exportfs", "showmount", "rpc.nfsd"):
            m._f("/usr/sbin/" + b, "#!binaire ELF simulé\n", 0o755)
        if not m.fs.exists("/etc/exports"):
            m._f("/etc/exports", "")
    elif pkg == "httpd":
        m._write_builtin_unit("httpd.service")
        m._d("/var/www/html")
    elif pkg == "vsftpd":
        m._write_builtin_unit("vsftpd.service")
        m._f("/etc/vsftpd/vsftpd.conf", "anonymous_enable=NO\nlocal_enable=YES\nwrite_enable=YES\n")


@command("dnf", "yum")
def c_dnf(ctx):
    args = list(ctx.args)
    yes = "-y" in args or "--assumeyes" in args
    args = [a for a in args if a not in ("-y", "--assumeyes", "-q")]
    m = ctx.m
    if not args:
        ctx.err("usage: dnf [options] COMMAND")
        return 1
    verb, pkgs = args[0], args[1:]
    if verb in ("install", "in", "reinstall"):
        if not ctx.is_root:
            ctx.err("Error: This command has to be run with superuser privileges (under the root user on most systems).")
            return 1
        if not pkgs:
            ctx.err("Error: Need to pass a list of pkgs to install")
            return 1
        unknown = [p for p in pkgs if p not in AVAILABLE]
        if unknown:
            ctx.out("Updating and loading repositories:\nRepositories loaded.")
            for p in unknown:
                ctx.err("No match for argument: %s" % p)
            ctx.err("Error: Unable to find a match: %s" % " ".join(unknown))
            return 1
        todo = [p for p in pkgs if p not in m.packages]
        ctx.out("Updating and loading repositories:\nRepositories loaded.")
        for p in pkgs:
            if p in m.packages:
                ctx.out("Package \"%s-%s.x86_64\" is already installed." % (p, AVAILABLE[p]))
        if not todo:
            ctx.out("\nNothing to do.")
            return 0
        ctx.out("Package                     Arch     Version                 Repository      Size")
        ctx.out("Installing:")
        for p in todo:
            ctx.out(" %-27s x86_64   %-23s baseos     1.2 MiB" % (p, AVAILABLE[p]))
        if "nfs-utils" in todo:
            ctx.out("Installing dependencies:\n gssproxy                    x86_64   0.9.2-7.el10            baseos   300 KiB\n"
                    " libnfsidmap                 x86_64   1:2.6.4-0.el10          baseos   150 KiB\n"
                    " rpcbind                     x86_64   1.2.7-2.el10            baseos   120 KiB")
        ctx.out("\nTransaction Summary:\n Installing:        %d packages\n" % (len(todo) + (3 if "nfs-utils" in todo else 0)))
        if not yes:
            rep = ctx.ask("Is this ok [y/N]: ").strip().lower()
            if rep not in ("y", "yes", "o", "oui"):
                ctx.out("Operation aborted by the user.")
                return 1
        for p in todo:
            install_package(m, p)
            ctx.out("[1/1] Installing %s-%s.x86_64 100%% |  10.0 MiB/s |   1.2 MiB |  00m00s" % (p, AVAILABLE[p]))
        ctx.out("Complete!")
        return 0
    if verb in ("remove", "erase", "rm"):
        for p in pkgs:
            if p in m.packages and p not in ("bash", "systemd", "coreutils", "dnf"):
                m.packages.remove(p)
                ctx.out("Removing: %s\nComplete!" % p)
            else:
                ctx.err("No packages to remove for argument: %s" % p)
        return 0
    if verb == "list":
        for p in sorted(m.packages):
            if not pkgs[1:] or p in pkgs:
                ctx.out("%-30s %-25s @baseos" % (p + ".x86_64", AVAILABLE.get(p, "1.0-1.el10")))
        return 0
    if verb in ("search", "info", "provides"):
        for p in AVAILABLE:
            if any(x in p for x in pkgs):
                ctx.out("%s.x86_64 : paquet %s" % (p, p))
        return 0
    if verb in ("update", "upgrade", "check-update", "makecache", "clean", "repolist"):
        ctx.out("Updating and loading repositories:\nRepositories loaded.\nNothing to do.")
        return 0
    ctx.err("Unknown argument \"%s\" for command \"dnf\"." % verb)
    return 2


@command("rpm")
def c_rpm(ctx):
    args = ctx.args
    m = ctx.m
    if "-qa" in args:
        for p in sorted(m.packages):
            ctx.out("%s-%s.x86_64" % (p, AVAILABLE.get(p, "1.0-1.el10")))
        return 0
    if args and args[0] in ("-q", "-qi"):
        st = 0
        for p in args[1:]:
            if p in m.packages:
                ctx.out("%s-%s.x86_64" % (p, AVAILABLE.get(p, "1.0-1.el10").split(":")[-1]))
            else:
                ctx.out("package %s is not installed" % p)
                st = 1
        return st
    ctx.err("rpm: (simulateur) seules les options -q et -qa sont simulées")
    return 1


# ====================================================================== NFS
EXPORT_OPTS = {"rw", "ro", "sync", "async", "all_squash", "no_all_squash", "root_squash", "no_root_squash",
               "subtree_check", "no_subtree_check", "secure", "insecure", "wdelay", "no_wdelay", "hide", "nohide",
               "anonuid", "anongid", "sec", "fsid", "crossmnt", "mp"}


def parse_exports(m, content=None):
    """Retourne (entrées, erreurs, avertissements)."""
    if content is None:
        try:
            content = m.fs.read("/etc/exports")
        except FSError:
            content = ""
    entries, errors, warns = [], [], []
    for i, raw in enumerate(content.split("\n"), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        toks = line.split()
        path = toks[0]
        if not path.startswith("/"):
            errors.append("exportfs: /etc/exports:%d: bad path \"%s\"" % (i, path))
            continue
        clients = toks[1:]
        if not clients:
            warns.append("exportfs: No host name given with %s (ro,sync,wdelay,hide,no_subtree_check,sec=sys,secure,"
                         "root_squash,no_all_squash), suggest *(ro,...) to avoid warning" % path)
            entries.append({"path": path, "client": "*", "opts": [], "line": i})
            continue
        for c in clients:
            if c.startswith("("):
                client, opts_s = "*", c[1:].rstrip(")")
                warns.append("exportfs: No host name given with %s %s, suggest *%s to avoid warning" % (path, c, c))
                warns.append("__ESPACE__")
            else:
                mm = re.match(r"^([^()]+)(?:\((.*)\))?$", c)
                if not mm:
                    errors.append("exportfs: /etc/exports:%d: syntax error: bad option list" % i)
                    continue
                client, opts_s = mm.group(1), mm.group(2)
                if opts_s is None:
                    warns.append("exportfs: No options for %s %s: suggest %s(sync) to avoid warning" % (path, client, client))
                    opts_s = ""
            opts = [o for o in opts_s.split(",") if o]
            bad = [o for o in opts if o.split("=")[0] not in EXPORT_OPTS]
            if bad:
                errors.append("exportfs: /etc/exports:%d: unknown keyword \"%s\"" % (i, bad[0]))
                continue
            entries.append({"path": path, "client": client, "opts": opts, "line": i})
    return entries, errors, warns


def full_opts(opts):
    o = list(opts)
    res = ["sync" if "async" not in o else "async", "wdelay", "hide", "no_subtree_check" if "subtree_check" not in o else "subtree_check"]
    for x in o:
        if x.startswith("anonuid") or x.startswith("anongid"):
            res.append(x)
    res += ["sec=sys", "rw" if "rw" in o else "ro", "secure" if "insecure" not in o else "insecure",
            "root_squash" if "no_root_squash" not in o else "no_root_squash",
            "all_squash" if "all_squash" in o else "no_all_squash"]
    return res


def exportfs_apply(m, ctx):
    entries, errors, warns = parse_exports(m)
    ok = []
    for e in entries:
        if not m.fs.isdir(e["path"]):
            msg = "exportfs: Failed to stat %s: No such file or directory" % e["path"]
            if ctx:
                ctx.err(msg)
            continue
        ok.append(e)
    if ctx:
        for e in errors:
            ctx.err(e)
        for w in warns:
            if w == "__ESPACE__":
                ctx.auto_help("il y a un ESPACE entre l'hôte et la parenthèse : « hote (rw) » exporte en rw pour "
                              "TOUT LE MONDE ! Écris « hote(rw,...) » sans espace.")
            else:
                ctx.err(w)
    m.nfs["exported"] = ok
    return not errors


@command("exportfs", root=True, package="nfs-utils")
def c_exportfs(ctx):
    flags = "".join(a.lstrip("-") for a in ctx.args if a.startswith("-"))
    m = ctx.m
    if "u" in flags:
        m.nfs["exported"] = []
        return 0
    if "r" in flags or "a" in flags:
        ok = exportfs_apply(m, ctx)
        if not ok:
            return 1
        if "v" in flags:
            for e in m.nfs["exported"]:
                ctx.out("exporting %s:%s" % (e["client"], e["path"]))
        return 0
    if "s" in flags:
        for e in m.nfs["exported"]:
            ctx.out("%s  %s(%s)" % (e["path"], e["client"], ",".join(full_opts(e["opts"]))))
        return 0
    for e in m.nfs["exported"]:
        if "v" in flags:
            ctx.out("%-15s\t%s(%s)" % (e["path"], e["client"], ",".join(full_opts(e["opts"]))))
        else:
            ctx.out("%-15s\t%s" % (e["path"], e["client"]))
    return 0


@command("showmount", package="nfs-utils")
def c_showmount(ctx):
    m = ctx.m
    if m.systemd["active"].get("nfs-server.service") not in ("active", "exited"):
        ctx.err("clnt_create: RPC: Program not registered")
        ctx.auto_help("le serveur NFS ne tourne pas : « systemctl enable --now nfs-server ».")
        return 1
    ctx.out("Export list for alma:")
    by_path = {}
    for e in m.nfs["exported"]:
        by_path.setdefault(e["path"], []).append(e["client"])
    for p, cl in by_path.items():
        ctx.out("%-15s %s" % (p, ",".join(cl)))
    return 0


# ====================================================================== démarrage
EMERGENCY_TXT = """[  OK  ] Reached target Local File Systems (Pre).
[FAILED] Failed to mount %s.
[DEPEND] Dependency failed for Local File Systems.
[  OK  ] Started Emergency Shell.
[  OK  ] Reached target Emergency Mode.

You are in emergency mode. After logging in, type "journalctl -xb" to view
system logs, "systemctl reboot" to reboot, or "exit"
to continue bootup.
Give root password for maintenance
(or press Control-D to continue): """


def boot(sh, ctx=None):
    """Simule un démarrage complet de la machine."""
    from .stockage import fstab_entries, effective_opts
    m = sh.m
    write = sh.write
    m.boot["count"] = m.boot.get("count", 0) + 1
    entries, errors = fstab_entries(m)
    fatal = []
    for err in errors:
        if "point de montage" in err:
            continue
        fatal.append(err)
    # disques / LVM
    for disk, d in m.disk.items():
        d["kernel"] = [p["n"] for p in d["parts"]]
    write(ui.dim("[  OK  ] Started Journal Service.\n[  OK  ] Finished Load Kernel Modules.\n"
                 "[  OK  ] Found device VMware_Virtual_S 2.\n"))
    if fatal:
        m.boot["emergency"] = True
        m.boot["reason"] = "; ".join(fatal)
        m.mounts = {"/": {"dev": "/dev/mapper/almalinux-root", "fstype": "xfs", "opts": ["ro", "relatime"]}}
        bad = fatal[0]
        write(ui.red(EMERGENCY_TXT % ("/etc/fstab (%s)" % bad)) + "\n")
        sh.reset_sessions(quiet=True)
        write(ui.yellow("\n💥 La machine n'a pas démarré : /etc/fstab contient une erreur (%s).\n"
                        "   En mode urgence, / est en lecture seule. Pour réparer :\n"
                        "     mount -o remount,rw /   puis   nano /etc/fstab   puis   reboot\n" % bad))
        return 1
    m.boot["emergency"] = False
    m.boot["reason"] = ""
    mounts = {}
    for e in entries:
        if e["mp"] in ("none", "swap") or "noauto" in e["opts"]:
            continue
        if not m.fs.isdir(e["mp"]):
            m.fs.mkdir(e["mp"], None, parents=True)
        mounts[e["mp"]] = {"dev": e["dev"], "fstype": e["fstype"], "opts": effective_opts(e["opts"], e["fstype"])}
    if "/" not in mounts:
        mounts["/"] = {"dev": "/dev/mapper/almalinux-root", "fstype": "xfs", "opts": ["rw", "relatime"]}
    m.mounts = mounts
    # quotas : activés au démarrage si usrquota + fichier présent
    for mp, info in mounts.items():
        has = "usrquota" in info["opts"] or "quota" in info["opts"]
        q = m.quota.get(mp)
        if q is not None:
            q["on"] = bool(has and m.fs.exists(mp.rstrip("/") + "/aquota.user"))
    write(ui.dim("[  OK  ] Mounted /boot.\n[  OK  ] Mounted /home.\n[  OK  ] Reached target Local File Systems.\n"))
    # réseau
    m.apply_network()
    m.iptables = m.empty_iptables()
    # systemd : relit tout, puis démarre les unités activées
    m.systemd["loaded"] = {}
    m.systemd["active"] = {}
    m.systemd["result"] = {}
    m.systemd["reloaded_at"] = time.time()
    m.fstab_mtime = 0
    targets = ["multi-user.target"]
    if m.systemd.get("default") == "graphical.target":
        targets.append("graphical.target")
    sh.reset_sessions(quiet=True)
    for t in targets:
        node = m.fs.get("/etc/systemd/system/%s.wants" % t)
        for name in sorted(node["k"].keys()) if node else []:
            if not unit_exists(m, name):
                continue
            ok, err = start_unit(sh, name)
            desc = parse_unit(unit_content(m, name)).get("Unit", {}).get("Description", [name])[-1]
            if ok:
                write(ui.dim("[  OK  ] Started %s.\n" % desc))
            else:
                write(ui.red("[FAILED] Failed to start %s.\n" % desc))
    if not m.systemd["active"].get("nfs-server.service"):
        m.nfs["exported"] = []
    write(ui.dim("[  OK  ] Reached target %s.\n\n" % ("Graphical Interface" if "graphical.target" in targets else "Multi-User System")))
    write("AlmaLinux 10.0 (Purple Lion)\nKernel 6.12.0-55.el10.x86_64 on x86_64\n\nalma login: root\nPassword: \n")
    write("Last login: %s on pts/0\n" % datetime.datetime.now().strftime("%a %b %d %H:%M:%S"))
    sh.reset_sessions(quiet=True)
    out = getattr(sh, "login_output", "")
    if out:
        write(out)
        sh.login_output = ""
    return 0


def reboot(ctx, confirm=True):
    if confirm and not getattr(ctx.sh, "no_reboot_confirm", False):
        rep = ctx.ask(ui.yellow("⚠️  L'énoncé déconseille de redémarrer. Es-tu sûr de vouloir redémarrer ? (o/n) "))
        if not rep.strip().lower().startswith(("o", "y")):
            ctx.out("Redémarrage annulé.")
            return 0
    ctx.sh.write("Broadcast message from root@alma on pts/0:\n\nThe system will reboot now!\n\n")
    return boot(ctx.sh, ctx)


@command("reboot", root=True)
def c_reboot(ctx):
    return reboot(ctx)


@command("shutdown", "poweroff", "halt", "init", root=True)
def c_shutdown(ctx):
    if ctx.name == "shutdown" and "-r" in ctx.args or (ctx.name == "init" and ctx.args == ["6"]):
        return reboot(ctx)
    ctx.out("(simulateur) éteindre la machine terminerait l'examen : commande ignorée. (pour redémarrer : reboot)")
    return 0


# ====================================================================== surveillance
@command("free")
def c_free(ctx):
    h = "-h" in ctx.args
    g = "-g" in ctx.args
    if h:
        ctx.out("               total        used        free      shared  buff/cache   available")
        ctx.out("Mem:           3.6Gi       612Mi       2.3Gi        17Mi       913Mi       3.0Gi")
        ctx.out("Swap:          2.0Gi          0B       2.0Gi")
    elif "-m" in ctx.args or "--mega" in ctx.args:
        ctx.out("               total        used        free      shared  buff/cache   available")
        ctx.out("Mem:            3648         612        2355          17         913        3036")
        ctx.out("Swap:           2047           0        2047")
    elif g:
        ctx.out("               total        used        free      shared  buff/cache   available")
        ctx.out("Mem:               3           0           2           0           0           2")
        ctx.out("Swap:              1           0           1")
    else:
        ctx.out("               total        used        free      shared  buff/cache   available")
        ctx.out("Mem:         3735472      626720     2412200       17408      934904     3108752")
        ctx.out("Swap:        2097148           0     2097148")


TOP = """top - %s up  2:13,  1 user,  load average: 0.00, 0.01, 0.05
Tasks: 178 total,   1 running, 177 sleeping,   0 stopped,   0 zombie
%%Cpu(s):  1.6 us,  0.8 sy,  0.0 ni, 97.4 id,  0.0 wa,  0.2 hi,  0.0 si,  0.0 st
MiB Mem :   3648.0 total,   2355.7 free,    612.0 used,    913.0 buff/cache
MiB Swap:   2048.0 total,   2048.0 free,      0.0 used.   3036.0 avail Mem

    PID USER      PR  NI    VIRT    RES    SHR S  %%CPU  %%MEM     TIME+ COMMAND
      1 root      20   0  172540  17280  10432 S   0.0   0.5   0:01.52 systemd
    812 root      20   0   16344   7020   6056 S   0.0   0.2   0:00.03 sshd
    845 root      20   0  221880   3072   2688 S   0.0   0.1   0:00.01 crond
   1234 root      20   0  226040   5376   3456 R   0.0   0.1   0:00.00 top"""


@command("top", "htop")
def c_top(ctx):
    ctx.out(TOP % datetime.datetime.now().strftime("%H:%M:%S"))
    if not any(a.startswith("-b") or "b" in a.lstrip("-") for a in ctx.args if a.startswith("-")):
        ctx.out(ui.dim("(simulateur) top interactif non simulé : affichage unique. Pour un script/cron : top -bn1"))


@command("vmstat")
def c_vmstat(ctx):
    ctx.out("procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------")
    ctx.out(" r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu")
    ctx.out(" 1  0      0 2412200   3204 931840    0    0    48    12   87  132  1  1 98  0  0  0")


@command("mpstat", "sar")
def c_mpstat(ctx):
    ctx.out("Linux 6.12.0-55.el10.x86_64 (alma)\n\n%s     CPU    %%usr   %%sys %%iowait   %%idle\n%s     all    1.60   0.80    0.00   97.40"
            % (datetime.datetime.now().strftime("%H:%M:%S"), datetime.datetime.now().strftime("%H:%M:%S")))


@command("uptime")
def c_uptime(ctx):
    ctx.out(" %s up  2:13,  1 user,  load average: 0.00, 0.01, 0.05" % datetime.datetime.now().strftime("%H:%M:%S"))


@command("ps")
def c_ps(ctx):
    ctx.out("USER         PID %CPU %MEM    VSZ   RSS TTY      STAT START   TIME COMMAND")
    ctx.out("root           1  0.0  0.4 172540 17280 ?        Ss   08:02   0:01 /usr/lib/systemd/systemd")
    ctx.out("root         812  0.0  0.1  16344  7020 ?        Ss   08:02   0:00 sshd: /usr/sbin/sshd -D")
    ctx.out("root         845  0.0  0.0 221880  3072 ?        Ss   08:02   0:00 /usr/sbin/crond -n")
    if ctx.m.systemd["active"].get("nfs-server.service") == "active":
        ctx.out("root        1501  0.0  0.0      0     0 ?        S    08:05   0:00 [nfsd]")
    ctx.out("root        1234  0.0  0.1 224876  3968 pts/0    R+   10:15   0:00 ps aux")


@command("kill", "killall", "pkill")
def c_kill(ctx):
    return 0
