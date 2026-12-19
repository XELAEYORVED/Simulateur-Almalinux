"""Utilisateurs et groupes : useradd, passwd, chage, usermod, gpasswd, id, su..."""
import copy
import datetime
import re

from . import command, opts
from ..fs import FSError, new_node
from ..machine import hash_password, check_password, EPOCH


def parse_date(s):
    """AAAA-MM-JJ ou nombre de jours -> jours depuis 1970 ; -1 -> '' ; None si invalide."""
    s = s.strip()
    if s in ("-1", ""):
        return ""
    if re.match(r"^\d+$", s):
        return int(s)
    try:
        d = datetime.datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None
    return (d - EPOCH).days


def fmt_day(days):
    d = EPOCH + datetime.timedelta(days=int(days))
    return d.strftime("%b %d, %Y")


def copy_skel(ctx, home, uid, gid):
    fs = ctx.m.fs
    skel = fs.get("/etc/skel")
    if not fs.exists(home):
        fs.mkdir(home, None, mode=0o700, uid=uid, gid=gid, parents=False)
    h = fs.get(home)
    h["u"], h["g"], h["m"] = uid, gid, 0o700
    if skel is None:
        return

    def rec(src, dst):
        for name, child in src["k"].items():
            c = copy.deepcopy(child)
            c["u"], c["g"] = uid, gid
            if c["t"] == "d":
                def chown_all(n):
                    n["u"], n["g"] = uid, gid
                    for sub in n.get("k", {}).values():
                        chown_all(sub)
                chown_all(c)
            dst["k"][name] = c
    rec(skel, h)


def _split_groups(s):
    return [g for g in s.split(",") if g]


@command("useradd", "adduser", root=True)
def c_useradd(ctx):
    r = opts(ctx, "c:d:e:f:g:G:mMs:u:p:rNk:o", ["comment=", "home-dir=", "expiredate=", "gid=", "groups=",
                                                  "create-home", "no-create-home", "shell=", "uid="])
    if r is None:
        return 2
    o, args = r
    if len(args) != 1:
        ctx.err("Usage: useradd [options] LOGIN")
        return 2
    name = args[0]
    m = ctx.m
    if not re.match(r"^[a-z_][a-z0-9_.-]*\$?$", name):
        ctx.err("useradd: invalid user name '%s': use --badname to ignore" % name)
        return 3
    if m.user(name):
        ctx.err("useradd: user '%s' already exists" % name)
        return 9
    opt = {}
    for k, v in o:
        opt[k] = v
    create_home = "-M" not in opt and "--no-create-home" not in opt
    uid = None
    if "-u" in opt or "--uid" in opt:
        uid = int(opt.get("-u", opt.get("--uid")))
        if m.user_by_uid(uid) and "-o" not in opt:
            ctx.err("useradd: UID %d is not unique" % uid)
            return 4
    if uid is None:
        uid = m.next_id("uid")
    groups = m.groups()
    gid = None
    gname = opt.get("-g", opt.get("--gid"))
    if gname:
        g = m.group(gname) or (m.group_by_gid(int(gname)) if gname.isdigit() else None)
        if not g:
            ctx.err("useradd: group '%s' does not exist" % gname)
            return 6
        gid = g["gid"]
    supp = _split_groups(opt.get("-G", opt.get("--groups", "")))
    for gn in supp:
        if not m.group(gn):
            ctx.err("useradd: group '%s' does not exist" % gn)
            return 6
    expire = ""
    e = opt.get("-e", opt.get("--expiredate"))
    if e is not None:
        expire = parse_date(e)
        if expire is None:
            ctx.err("useradd: invalid date '%s'" % e)
            return 3
    if gid is None:
        if m.group(name):
            ctx.err("useradd: group %s exists - if you want to add this user to that group, use -g." % name)
            return 9
        gid = uid if not m.group_by_gid(uid) else m.next_id("gid")
        groups.append({"name": name, "gid": gid, "members": []})
    for g in groups:
        if g["name"] in supp and name not in g["members"]:
            g["members"].append(name)
    m.write_groups(groups)
    home = opt.get("-d", opt.get("--home-dir", "/home/" + name))
    shell = opt.get("-s", opt.get("--shell", "/bin/bash"))
    users = m.users()
    users.append({"name": name, "uid": uid, "gid": gid, "gecos": opt.get("-c", opt.get("--comment", "")),
                  "home": home, "shell": shell})
    m.write_users(users)
    sh = m.shadow()
    pw = opt.get("-p", "!!")
    sh[name] = [name, pw, str(m.days_today()), "0", "99999", "7", "", str(expire), ""]
    m.save_shadow(sh)
    if create_home:
        if m.fs.exists(home):
            ctx.err("useradd: warning: the home directory %s already exists.\n"
                    "useradd: Not copying any file from skel directory into it." % home)
        else:
            try:
                copy_skel(ctx, home, uid, gid)
            except FSError as ex:
                ctx.err("useradd: cannot create directory %s: %s" % (home, ex.msg))
        try:
            m.fs.write("/var/spool/mail/" + name, "", None, mode=0o660, uid=uid, gid=12)
        except FSError:
            pass
    return 0


@command("userdel", "deluser", root=True)
def c_userdel(ctx):
    r = opts(ctx, "rf", ["remove", "force"])
    if r is None:
        return 2
    o, args = r
    if len(args) != 1:
        ctx.err("Usage: userdel [options] LOGIN")
        return 2
    name = args[0]
    m = ctx.m
    u = m.user(name)
    if not u:
        ctx.err("userdel: user '%s' does not exist" % name)
        return 6
    if ctx.sh.sessions and any(s.user == name for s in ctx.sh.sessions):
        ctx.err("userdel: user %s is currently used by process 4242" % name)
        return 8
    m.write_users([x for x in m.users() if x["name"] != name])
    sh = m.shadow()
    sh.pop(name, None)
    m.save_shadow(sh)
    groups = []
    for g in m.groups():
        if name in g["members"]:
            g["members"].remove(name)
        if g["name"] == name and g["gid"] == u["gid"]:
            continue
        groups.append(g)
    m.write_groups(groups)
    if any(k in ("-r", "--remove") for k, v in o):
        for p in (u["home"], "/var/spool/mail/" + name):
            if m.fs.exists(p) and p not in ("/", "/home", "/root"):
                m.fs.remove(p, None, recursive=True)
    return 0


@command("usermod", root=True)
def c_usermod(ctx):
    r = opts(ctx, "aG:g:s:d:me:LUl:c:u:", ["append", "groups=", "gid=", "shell=", "home=", "expiredate=",
                                            "lock", "unlock", "login="])
    if r is None:
        return 2
    o, args = r
    if len(args) != 1:
        ctx.err("Usage: usermod [options] LOGIN")
        return 2
    name = args[0]
    m = ctx.m
    if not m.user(name):
        ctx.err("usermod: user '%s' does not exist" % name)
        return 6
    opt = dict(o)
    append = "-a" in opt or "--append" in opt
    gl = opt.get("-G", opt.get("--groups"))
    if append and gl is None:
        ctx.err("usermod: -a flag is ONLY allowed with the -G flag")
        return 2
    users = m.users()
    u = [x for x in users if x["name"] == name][0]
    groups = m.groups()
    if gl is not None:
        wanted = _split_groups(gl)
        for gn in wanted:
            if not m.group(gn):
                ctx.err("usermod: group '%s' does not exist" % gn)
                return 6
        if not append:
            had = [g["name"] for g in groups if name in g["members"] and g["name"] not in wanted]
            if had:
                ctx.auto_help("usermod -G SANS -a remplace les groupes secondaires : %s a été retiré de %s. "
                              "Utilise « usermod -aG » pour AJOUTER." % (name, ", ".join(had)))
        for g in groups:
            if g["name"] in wanted:
                if name not in g["members"]:
                    g["members"].append(name)
            elif not append and name in g["members"]:
                g["members"].remove(name)
        m.write_groups(groups)
    if "-g" in opt or "--gid" in opt:
        gn = opt.get("-g", opt.get("--gid"))
        g = m.group(gn) or (m.group_by_gid(int(gn)) if gn.isdigit() else None)
        if not g:
            ctx.err("usermod: group '%s' does not exist" % gn)
            return 6
        u["gid"] = g["gid"]
    if "-s" in opt or "--shell" in opt:
        u["shell"] = opt.get("-s", opt.get("--shell"))
    if "-c" in opt:
        u["gecos"] = opt["-c"]
    if "-d" in opt or "--home" in opt:
        new = opt.get("-d", opt.get("--home"))
        if "-m" in opt and m.fs.exists(u["home"]):
            m.fs.rename(u["home"], new)
        u["home"] = new
    if "-l" in opt or "--login" in opt:
        new = opt.get("-l", opt.get("--login"))
        u["name"] = new
        sh = m.shadow()
        if name in sh:
            row = sh.pop(name)
            row[0] = new
            sh[new] = row
        for g in groups:
            g["members"] = [new if x == name else x for x in g["members"]]
        m.write_groups(groups)
        m.write_users(users)
        m.save_shadow(sh)
        return 0
    m.write_users(users)
    sh = m.shadow()
    row = sh.get(name)
    if row:
        if "-e" in opt or "--expiredate" in opt:
            d = parse_date(opt.get("-e", opt.get("--expiredate")))
            if d is None:
                ctx.err("usermod: invalid date '%s'" % opt.get("-e"))
                return 3
            row[7] = str(d)
        if "-L" in opt or "--lock" in opt:
            if not row[1].startswith("!"):
                row[1] = "!" + row[1]
        if "-U" in opt or "--unlock" in opt:
            row[1] = row[1].lstrip("!") or "!!"
        m.save_shadow(sh)
    return 0


@command("groupadd", root=True)
def c_groupadd(ctx):
    r = opts(ctx, "g:rf", ["gid="])
    if r is None:
        return 2
    o, args = r
    if len(args) != 1:
        ctx.err("Usage: groupadd [options] GROUP")
        return 2
    name = args[0]
    m = ctx.m
    if m.group(name):
        if any(k == "-f" for k, v in o):
            return 0
        ctx.err("groupadd: group '%s' already exists" % name)
        return 9
    gid = None
    for k, v in o:
        if k in ("-g", "--gid"):
            gid = int(v)
            if m.group_by_gid(gid):
                ctx.err("groupadd: GID '%d' already exists" % gid)
                return 4
    if gid is None:
        gid = m.next_id("gid")
    groups = m.groups()
    groups.append({"name": name, "gid": gid, "members": []})
    m.write_groups(groups)
    return 0


@command("groupdel", root=True)
def c_groupdel(ctx):
    if len(ctx.args) != 1:
        ctx.err("Usage: groupdel [options] GROUP")
        return 2
    name = ctx.args[0]
    m = ctx.m
    g = m.group(name)
    if not g:
        ctx.err("groupdel: group '%s' does not exist" % name)
        return 6
    for u in m.users():
        if u["gid"] == g["gid"]:
            ctx.err("groupdel: cannot remove the primary group of user '%s'" % u["name"])
            return 8
    m.write_groups([x for x in m.groups() if x["name"] != name])
    return 0


@command("gpasswd", root=True)
def c_gpasswd(ctx):
    r = opts(ctx, "a:d:M:A:r", gnu=False)
    if r is None:
        return 2
    o, args = r
    if len(args) != 1:
        ctx.err("Usage: gpasswd [option] GROUP")
        return 2
    gname = args[0]
    m = ctx.m
    groups = m.groups()
    g = [x for x in groups if x["name"] == gname]
    if not g:
        ctx.err("gpasswd: group '%s' does not exist in /etc/group" % gname)
        return 3
    g = g[0]
    if not o:
        ctx.out("Changing the password for group %s" % gname)
        ctx.ask_secret("New Password: ")
        ctx.ask_secret("Re-enter new password: ")
        return 0
    for k, v in o:
        if k == "-a":
            if not m.user(v):
                ctx.err("gpasswd: user '%s' does not exist" % v)
                return 3
            ctx.out("Adding user %s to group %s" % (v, gname))
            if v not in g["members"]:
                g["members"].append(v)
        elif k == "-d":
            if v not in g["members"]:
                ctx.err("gpasswd: user '%s' is not a member of '%s'" % (v, gname))
                return 3
            ctx.out("Removing user %s from group %s" % (v, gname))
            g["members"].remove(v)
        elif k == "-M":
            members = _split_groups(v)
            for u in members:
                if not m.user(u):
                    ctx.err("gpasswd: user '%s' does not exist" % u)
                    return 3
            g["members"] = members
    m.write_groups(groups)
    return 0


def _set_password(ctx, name, pwd):
    m = ctx.m
    sh = m.shadow()
    if name not in sh:
        sh[name] = [name, "!!", "", "0", "99999", "7", "", "", ""]
    sh[name][1] = hash_password(pwd)
    sh[name][2] = str(m.days_today())
    m.save_shadow(sh)


@command("passwd")
def c_passwd(ctx):
    r = opts(ctx, "lduSe", ["stdin", "status"])
    if r is None:
        return 2
    o, args = r
    flags = set(k for k, v in o)
    m = ctx.m
    name = args[0] if args else ctx.user
    if args and not ctx.is_root and name != ctx.user:
        ctx.err("passwd: Only root can specify a user name.")
        return 1
    if not m.user(name):
        ctx.err("passwd: Unknown user name '%s'." % name)
        return 1
    sh = m.shadow()
    row = sh.get(name)
    if "-S" in flags or "--status" in flags:
        h = row[1] if row else "!!"
        st = "LK" if h.startswith("!") and len(h) > 2 else ("NP" if h in ("", "!!", "*") else "PS")
        desc = {"LK": "Password locked.", "NP": "Empty password." if h == "" else "Password locked.",
                "PS": "Password set, SHA512 crypt."}[st]
        last = fmt_iso(row[2]) if row and row[2] else "1970-01-01"
        ctx.out("%s %s %s %s %s %s %s (%s)" % (name, st, last, row[3] or "0", row[4] or "99999", row[5] or "7",
                                              row[6] or "-1", desc))
        return 0
    if "-l" in flags:
        row[1] = "!!" + row[1] if not row[1].startswith("!") else row[1]
        m.save_shadow(sh)
        ctx.out("Locking password for user %s.\npasswd: Success" % name)
        return 0
    if "-u" in flags:
        row[1] = row[1].lstrip("!") or "!!"
        m.save_shadow(sh)
        ctx.out("Unlocking password for user %s.\npasswd: Success" % name)
        return 0
    if "-d" in flags:
        row[1] = ""
        m.save_shadow(sh)
        ctx.out("Removing password for user %s.\npasswd: Success" % name)
        return 0
    if "-e" in flags:
        row[2] = "0"
        m.save_shadow(sh)
        ctx.out("Expiring password for user %s.\npasswd: Success" % name)
        return 0
    if "--stdin" in flags:
        pwd = (ctx.stdin or "").split("\n")[0]
        if not pwd:
            ctx.err("passwd: Authentication token manipulation error")
            return 1
        ctx.out("Changing password for user %s." % name)
        _set_password(ctx, name, pwd)
        ctx.out("passwd: all authentication tokens updated successfully.")
        return 0
    ctx.say("Changing password for user %s." % name)
    if not ctx.is_root:
        cur = ctx.ask_secret("Current password: ")
        if not check_password(cur, row[1]):
            ctx.err("passwd: Authentication token manipulation error")
            return 1
    for attempt in range(3):
        p1 = ctx.ask_secret("New password: ")
        if not p1:
            ctx.err("No password has been supplied.")
            continue
        if len(p1) < 8:
            ctx.say("BAD PASSWORD: The password is shorter than 8 characters")
        p2 = ctx.ask_secret("Retype new password: ")
        if p1 != p2:
            ctx.say("Sorry, passwords do not match.")
            continue
        _set_password(ctx, name, p1)
        ctx.out("passwd: all authentication tokens updated successfully.")
        return 0
    ctx.err("passwd: Have exhausted maximum number of retries for service")
    return 1


def fmt_iso(days):
    return (EPOCH + datetime.timedelta(days=int(days))).isoformat()


@command("chpasswd", root=True)
def c_chpasswd(ctx):
    for line in (ctx.stdin or "").splitlines():
        if ":" not in line:
            continue
        name, pwd = line.split(":", 1)
        if not ctx.m.user(name):
            ctx.err("chpasswd: (user %s) pam_chauthtok() failed, error:\nAuthentication token manipulation error" % name)
            return 1
        _set_password(ctx, name, pwd)
    return 0


@command("chage")
def c_chage(ctx):
    r = opts(ctx, "lE:M:m:W:I:d:", ["list", "expiredate=", "maxdays=", "mindays=", "warndays=", "inactive=",
                                     "lastday="])
    if r is None:
        return 2
    o, args = r
    if len(args) != 1:
        ctx.err("Usage: chage [options] LOGIN")
        return 2
    name = args[0]
    m = ctx.m
    if not m.user(name):
        ctx.err("chage: user '%s' does not exist in /etc/passwd" % name)
        return 1
    if not ctx.is_root and not (len(o) == 1 and o[0][0] in ("-l", "--list") and name == ctx.user):
        ctx.err("chage: Permission denied.")
        return 1
    sh = m.shadow()
    row = sh[name]
    if any(k in ("-l", "--list") for k, v in o):
        last = row[2]
        if last == "0":
            last_s, exp_s = "password must be changed", "password must be changed"
        else:
            last_s = fmt_day(last) if last else "never"
            mx = row[4]
            exp_s = fmt_day(int(last) + int(mx)) if last and mx and mx != "99999" and mx != "-1" else "never"
        inact = row[6]
        inact_s = fmt_day(int(row[2]) + int(row[4]) + int(inact)) if inact and row[4] not in ("", "99999") and row[2] else "never"
        acc = fmt_day(row[7]) if row[7] not in ("", "-1") else "never"
        ctx.out("Last password change\t\t\t\t\t: %s" % last_s)
        ctx.out("Password expires\t\t\t\t\t: %s" % exp_s)
        ctx.out("Password inactive\t\t\t\t\t: %s" % inact_s)
        ctx.out("Account expires\t\t\t\t\t\t: %s" % acc)
        ctx.out("Minimum number of days between password change\t\t: %s" % (row[3] or "0"))
        ctx.out("Maximum number of days between password change\t\t: %s" % (row[4] or "99999"))
        ctx.out("Number of days of warning before password expires\t: %s" % (row[5] or "7"))
        return 0
    if not o:
        ctx.say("Changing the aging information for %s" % name)
        ctx.say("Enter the new value, or press ENTER for the default\n")
        fields = [("Minimum Password Age", 3), ("Maximum Password Age", 4), ("Last Password Change (YYYY-MM-DD)", 2),
                  ("Password Expiration Warning", 5), ("Password Inactive", 6), ("Account Expiration Date (YYYY-MM-DD)", 7)]
        for label, idx in fields:
            cur = row[idx]
            if idx in (2, 7):
                cur_disp = fmt_iso(cur) if cur not in ("", "-1") else "-1"
            else:
                cur_disp = cur or "-1"
            v = ctx.ask("\t%s [%s]: " % (label, cur_disp)).strip()
            if v:
                if idx in (2, 7):
                    d = parse_date(v)
                    if d is None:
                        ctx.err("chage: error changing fields")
                        return 1
                    row[idx] = str(d)
                else:
                    row[idx] = "" if v == "-1" else v
        m.save_shadow(sh)
        return 0
    for k, v in o:
        if k in ("-E", "--expiredate"):
            d = parse_date(v)
            if d is None:
                ctx.err("chage: invalid date '%s'" % v)
                return 1
            row[7] = str(d)
        elif k in ("-M", "--maxdays"):
            if not re.match(r"^-?\d+$", v):
                ctx.err("chage: invalid maximum age '%s'" % v)
                return 1
            row[4] = "" if v == "-1" else v
        elif k in ("-m", "--mindays"):
            row[3] = v
        elif k in ("-W", "--warndays"):
            row[5] = v
        elif k in ("-I", "--inactive"):
            row[6] = "" if v == "-1" else v
        elif k in ("-d", "--lastday"):
            d = parse_date(v)
            if d is None:
                ctx.err("chage: invalid date '%s'" % v)
                return 1
            row[2] = str(d)
    m.save_shadow(sh)
    return 0


@command("id")
def c_id(ctx):
    r = opts(ctx, "ugGnr")
    if r is None:
        return 1
    o, args = r
    flags = set(k for k, v in o)
    name = args[0] if args else ctx.user
    m = ctx.m
    u = m.user(name)
    if not u and name.isdigit():
        u = m.user_by_uid(int(name))
    if not u:
        ctx.err("id: '%s': no such user" % name)
        return 1
    gids = m.user_gids(u["name"])
    if "-u" in flags:
        ctx.out(u["name"] if "-n" in flags else str(u["uid"]))
    elif "-g" in flags:
        ctx.out(m.gname(u["gid"]) if "-n" in flags else str(u["gid"]))
    elif "-G" in flags:
        ctx.out(" ".join(m.gname(g) if "-n" in flags else str(g) for g in gids))
    else:
        ctx.out("uid=%d(%s) gid=%d(%s) groups=%s" % (u["uid"], u["name"], u["gid"], m.gname(u["gid"]),
                                                    ",".join("%d(%s)" % (g, m.gname(g)) for g in gids)))
    return 0


@command("whoami")
def c_whoami(ctx):
    ctx.out(ctx.user)


@command("groups")
def c_groups(ctx):
    names = ctx.args or [ctx.user]
    for n in names:
        if not ctx.m.user(n):
            ctx.err("groups: '%s': no such user" % n)
            return 1
        gs = " ".join(ctx.m.gname(g) for g in ctx.m.user_gids(n))
        ctx.out(("%s : %s" % (n, gs)) if ctx.args else gs)


@command("getent")
def c_getent(ctx):
    if not ctx.args:
        ctx.err("Usage: getent [OPTION...] database [key ...]")
        return 1
    db = ctx.args[0]
    path = {"passwd": "/etc/passwd", "group": "/etc/group", "shadow": "/etc/shadow", "hosts": "/etc/hosts"}.get(db)
    if not path:
        ctx.err("Unknown database: %s" % db)
        return 1
    if db == "shadow" and not ctx.is_root:
        return 2
    keys = ctx.args[1:]
    found = False
    for line in ctx.m.fs.read(path).splitlines():
        if not line.strip():
            continue
        if not keys or line.split(":")[0] in keys or (db == "hosts" and any(k in line.split() for k in keys)):
            ctx.out(line)
            found = True
    return 0 if found or not keys else 2


def account_problem(m, name):
    sh = m.shadow().get(name)
    if not sh:
        return None
    if sh[7] not in ("", "-1") and int(sh[7]) <= m.days_today():
        return "Your account has expired; please contact your system administrator.\nsu: User account has expired"
    if sh[2] == "0":
        return "You are required to change your password immediately (administrator enforced)."
    return None


@command("su")
def c_su(ctx):
    args = list(ctx.args)
    login = False
    cmd = None
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-", "-l", "--login"):
            login = True
        elif a == "-c" and i + 1 < len(args):
            cmd = args[i + 1]
            i += 1
        else:
            rest.append(a)
        i += 1
    name = rest[0] if rest else "root"
    m = ctx.m
    u = m.user(name)
    if not u:
        ctx.err("su: user %s does not exist or the user entry does not contain all the required fields" % name)
        return 1
    if not ctx.is_root:
        pwd = ctx.ask_secret("Password: ")
        row = m.shadow().get(name)
        if not row or not check_password(pwd, row[1]):
            ctx.err("su: Authentication failure")
            return 1
    prob = account_problem(m, name)
    if prob and prob.startswith("Your account has expired"):
        ctx.err(prob)
        return 1
    if u["shell"].endswith("nologin"):
        ctx.out("This account is currently not available.")
        return 1
    if prob:
        ctx.say(prob)
    if cmd:
        sh = ctx.sh
        from ..shell import Session
        cwd = u["home"] if login and m.fs.isdir(u["home"]) else sh.session.cwd
        sh.sessions.append(Session(name, cwd, {"HOME": u["home"], "USER": name, "0": "su"}, {}))
        try:
            out, st = sh.capture_status(cmd)
        finally:
            sh.sessions.pop()
        ctx.out(out, end="")
        return st
    if login:
        ctx.sh.login(name, quiet=True)
        out = getattr(ctx.sh, "login_output", "")
        if out:
            ctx.out(out, end="")
            ctx.sh.login_output = ""
    else:
        from ..shell import Session
        sess = Session(name, ctx.sh.session.cwd, dict(ctx.sh.session.env), {})
        sess.env.update({"USER": name, "HOME": u["home"]})
        ctx.sh.sessions.append(sess)
        if m.fs.isfile(u["home"] + "/.bashrc"):
            try:
                ctx.sh.source(u["home"] + "/.bashrc", quiet=True)
            except FSError:
                pass
    return 0


@command("sudo")
def c_sudo(ctx):
    args = list(ctx.args)
    while args and args[0].startswith("-"):
        args.pop(0)
    if not args:
        ctx.err("usage: sudo command")
        return 1
    if not ctx.is_root:
        gids = ctx.m.user_gids(ctx.user)
        if 10 not in gids:
            ctx.err("%s is not in the sudoers file.  This incident will be reported." % ctx.user)
            return 1
        ctx.ask_secret("[sudo] password for %s: " % ctx.user)
    from ..shell import Session
    ctx.sh.sessions.append(Session("root", ctx.sh.session.cwd, {"0": "sudo", "HOME": "/root", "USER": "root"}, {}))
    try:
        out, st = ctx.sh.execute(args, ctx.stdin)
    finally:
        ctx.sh.sessions.pop()
    ctx.out(out, end="")
    return st


@command("who", "w", "users")
def c_who(ctx):
    users = []
    for s in ctx.sh.sessions:
        if s.user not in users and "0" not in s.env:
            users.append(s.user)
    for u in users[:1] or ["root"]:
        ctx.out("%-8s pts/0        %s 08:02 (192.168.0.10)" % (u, ctx.m.today().isoformat()))
