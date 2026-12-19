"""Réseau : nmcli, ip, ping, hostnamectl."""
import ipaddress
import re

from . import command
from ..fs import FSError
from ..machine import IFACE, parse_nmconnection, nm_ipv4_config

UUID = "5fb06bd0-0bb0-7ffb-45f1-d6edd65f3e03"
LO_UUID = "d1b3a7e2-5c3b-4b9f-8a1e-7f6e2c9d0b11"


def write_nm(m, cfg):
    """Réécrit la section [ipv4] du fichier .nmconnection."""
    path = m.nm_file()
    try:
        content = m.fs.read(path)
    except FSError:
        content = "[connection]\nid=%s\nuuid=%s\ntype=ethernet\ninterface-name=%s\n\n[ipv4]\nmethod=auto\n" % (IFACE, UUID, IFACE)
    lines = content.split("\n")
    out = []
    in_v4 = False
    done = False

    def v4_lines():
        res = []
        for i, a in enumerate(cfg["addresses"], 1):
            res.append("address%d=%s" % (i, a))
        if cfg["dns"]:
            res.append("dns=%s;" % ";".join(cfg["dns"]))
        if cfg["gateway"]:
            res.append("gateway=%s" % cfg["gateway"])
        res.append("method=%s" % cfg["method"])
        return res
    for l in lines:
        s = l.strip()
        if s.startswith("[") and s.endswith("]"):
            if in_v4 and not done:
                out.extend(v4_lines())
                out.append("")
                done = True
            in_v4 = s == "[ipv4]"
            out.append(l)
            continue
        if in_v4:
            continue
        out.append(l)
    if in_v4 and not done:
        out.extend(v4_lines())
        out.append("")
        done = True
    if not done:
        out += ["[ipv4]"] + v4_lines() + [""]
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    m.fs.write(path, text)


def valid_ip(s):
    try:
        ipaddress.IPv4Address(s)
        return True
    except ValueError:
        return False


@command("nmcli")
def c_nmcli(ctx):
    args = list(ctx.args)
    terse = False
    while args and args[0].startswith("-"):
        a = args.pop(0)
        if a in ("-t", "--terse"):
            terse = True
        if a in ("-f", "--fields", "-g", "--get-values") and args:
            args.pop(0)
    if not args:
        a = ctx.m.net["active"]
        ctx.out("%s: %s to %s" % (IFACE, "connected" if ctx.m.net["up"] else "disconnected", IFACE))
        ctx.out('        "VMware VMXNET3"\n        ethernet (vmxnet3), %s, hw, mtu 1500' % ctx.m.net["mac"].upper())
        if a["addresses"]:
            ctx.out("        inet4 %s" % a["addresses"][0])
        if a["gateway"]:
            ctx.out("        route4 default via %s metric 100" % a["gateway"])
        ctx.out("\nDNS configuration:\n        servers: %s\n        interface: %s" % (" ".join(a["dns"]), IFACE))
        return 0
    obj = args.pop(0)
    if "connection".startswith(obj) or obj == "con":
        return _connection(ctx, args)
    if "device".startswith(obj) or obj == "dev":
        sub = args[0] if args else "status"
        if "status".startswith(sub):
            ctx.out("DEVICE  TYPE      STATE                   CONNECTION")
            ctx.out("%-7s ethernet  %-23s %s" % (IFACE, "connected" if ctx.m.net["up"] else "disconnected",
                                                 IFACE if ctx.m.net["up"] else "--"))
            ctx.out("lo      loopback  connected (externally)  lo")
            return 0
        if "show".startswith(sub):
            a = ctx.m.net["active"]
            ctx.out("GENERAL.DEVICE:                         %s" % IFACE)
            ctx.out("GENERAL.TYPE:                           ethernet")
            ctx.out("GENERAL.HWADDR:                         %s" % ctx.m.net["mac"].upper())
            ctx.out("GENERAL.STATE:                          100 (connected)")
            for i, ad in enumerate(a["addresses"], 1):
                ctx.out("IP4.ADDRESS[%d]:                         %s" % (i, ad))
            ctx.out("IP4.GATEWAY:                            %s" % (a["gateway"] or "--"))
            for i, d in enumerate(a["dns"], 1):
                ctx.out("IP4.DNS[%d]:                             %s" % (i, d))
            return 0
        ctx.err("Error: argument '%s' not understood. Try passing --help instead." % sub)
        return 2
    if "general".startswith(obj):
        ctx.out("STATE      CONNECTIVITY  WIFI-HW  WIFI     WWAN-HW  WWAN    \nconnected  full          missing  enabled  missing  enabled ")
        return 0
    if "networking".startswith(obj):
        ctx.out("enabled")
        return 0
    ctx.err("Error: argument '%s' not understood. Try passing --help instead." % obj)
    return 2


def _connection(ctx, args):
    m = ctx.m
    sub = args.pop(0) if args else "show"
    if sub in ("show", "s", "sh"):
        if args and args[0] == "--active":
            args.pop(0)
        if not args:
            ctx.out("NAME    UUID                                  TYPE      DEVICE ")
            ctx.out("%-7s %s  ethernet  %-7s" % (IFACE, UUID, IFACE if m.net["up"] else "--"))
            ctx.out("lo      %s  loopback  lo     " % LO_UUID)
            return 0
        cid = args[0]
        if cid not in (IFACE, UUID):
            ctx.err("Error: %s - no such connection profile." % cid)
            return 10
        cfg = m.nm_config()
        a = m.net["active"]
        rows = [("connection.id", IFACE), ("connection.uuid", UUID), ("connection.type", "802-3-ethernet"),
                ("connection.interface-name", IFACE), ("connection.autoconnect", "yes"),
                ("ipv4.method", cfg["method"]), ("ipv4.dns", ",".join(cfg["dns"]) or "--"),
                ("ipv4.addresses", ", ".join(cfg["addresses"]) or "--"), ("ipv4.gateway", cfg["gateway"] or "--"),
                ("ipv6.method", "auto")]
        if m.net["up"]:
            rows.append(("GENERAL.STATE", "activated"))
            for i, ad in enumerate(a["addresses"], 1):
                rows.append(("IP4.ADDRESS[%d]" % i, ad))
            rows.append(("IP4.GATEWAY", a["gateway"] or "--"))
            for i, d in enumerate(a["dns"], 1):
                rows.append(("IP4.DNS[%d]" % i, d))
        for k, v in rows:
            ctx.out("%-40s%s" % (k + ":", v))
        return 0
    if sub in ("modify", "mod", "m", "mo", "modi"):
        if not args:
            ctx.err("Error: No connection specified.")
            return 2
        cid = args.pop(0)
        if cid == "id" and args:
            cid = args.pop(0)
        if cid not in (IFACE, UUID):
            ctx.err("Error: unknown connection '%s'." % cid)
            ctx.auto_help("le nom de la connexion est « %s » (voir « nmcli con show »)." % IFACE)
            return 10
        if len(args) % 2 != 0 or not args:
            ctx.err("Error: value for '%s' is missing." % (args[-1] if args else cid))
            return 2
        cfg = m.nm_config()
        aliases = {"ip4": "ipv4.addresses", "gw4": "ipv4.gateway", "ipv4.address": "ipv4.addresses"}
        for i in range(0, len(args), 2):
            prop, val = args[i], args[i + 1]
            op = ""
            if prop[0] in "+-":
                op, prop = prop[0], prop[1:]
            prop = aliases.get(prop, prop)
            if prop == "ipv4.method":
                if val not in ("manual", "auto", "disabled", "link-local", "shared"):
                    ctx.err("Error: failed to modify ipv4.method: '%s' not among [auto, link-local, manual, shared, disabled]." % val)
                    return 2
                cfg["method"] = val
            elif prop == "ipv4.addresses":
                items = [x for x in re.split(r"[,\s]+", val) if x]
                res = []
                for it in items:
                    ip, _, pfx = it.partition("/")
                    if not valid_ip(ip) or (pfx and not (pfx.isdigit() and 0 <= int(pfx) <= 32)):
                        ctx.err("Error: failed to modify ipv4.addresses: invalid IP address: Invalid IPv4 address '%s'." % it)
                        return 2
                    if not pfx:
                        pfx = "32"
                        ctx.auto_help("tu as oublié le masque : sans « /24 », NetworkManager met /32 (une seule machine) ! "
                                      "Écris par exemple ipv4.addresses %s/24" % ip)
                    res.append("%s/%s" % (ip, pfx))
                if op == "+":
                    cfg["addresses"] += res
                elif op == "-":
                    cfg["addresses"] = [a for a in cfg["addresses"] if a not in res]
                else:
                    cfg["addresses"] = res
            elif prop == "ipv4.gateway":
                if val and not valid_ip(val):
                    ctx.err("Error: failed to modify ipv4.gateway: invalid IP address '%s'." % val)
                    return 2
                cfg["gateway"] = val
            elif prop == "ipv4.dns":
                items = [x for x in re.split(r"[,;\s]+", val) if x]
                for it in items:
                    if not valid_ip(it):
                        ctx.err("Error: failed to modify ipv4.dns: invalid IPv4 address '%s'." % it)
                        return 2
                if op == "+":
                    cfg["dns"] += [x for x in items if x not in cfg["dns"]]
                elif op == "-":
                    cfg["dns"] = [x for x in cfg["dns"] if x not in items]
                else:
                    cfg["dns"] = items
            elif prop in ("connection.autoconnect", "ipv6.method", "ipv4.dns-search", "connection.id",
                          "ipv4.ignore-auto-dns", "ipv4.never-default"):
                pass
            else:
                ctx.err("Error: invalid property '%s': '%s' not among [ipv4.method, ipv4.addresses, ipv4.gateway, ipv4.dns, ...]." % (prop, prop.split(".")[-1]))
                return 2
        if cfg["method"] == "manual" and not cfg["addresses"]:
            ctx.err("Error: Failed to modify connection '%s': ipv4.addresses: this property cannot be empty for 'method=manual'" % IFACE)
            return 2
        if cfg["method"] == "auto" and cfg["addresses"] and "ipv4.method" not in args:
            ctx.auto_help("tu as mis une adresse mais la méthode est encore « auto » (DHCP). Ajoute « ipv4.method manual ».")
        write_nm(m, cfg)
        ctx.auto_help("configuration enregistrée dans le fichier, mais PAS encore appliquée : tape « nmcli con up %s »." % IFACE) \
            if True else None
        return 0
    if sub in ("up", "u"):
        if not args or args[-1] not in (IFACE, UUID):
            ctx.err("Error: unknown connection '%s'." % (args[-1] if args else ""))
            return 10
        cfg = m.nm_config()
        if cfg["method"] == "manual" and not cfg["addresses"]:
            ctx.err("Error: Connection activation failed: No suitable device found for this connection.")
            return 4
        m.apply_network()
        ctx.out("Connection successfully activated (D-Bus active path: /org/freedesktop/NetworkManager/ActiveConnection/%d)"
                % (3 + len(ctx.sh.history) % 7))
        return 0
    if sub in ("down", "d"):
        if not args or args[-1] not in (IFACE, UUID):
            ctx.err("Error: '%s' is not an active connection." % (args[-1] if args else ""))
            return 10
        m.net["up"] = False
        ctx.out("Connection '%s' successfully deactivated (D-Bus active path: /org/freedesktop/NetworkManager/ActiveConnection/2)" % IFACE)
        return 0
    if sub in ("reload", "load"):
        return 0
    if sub in ("add", "edit", "delete", "del", "clone"):
        ctx.err("Error: (simulateur) « nmcli con %s » n'est pas simulé. Utilise « nmcli con mod %s ... »." % (sub, IFACE))
        return 2
    ctx.err("Error: argument '%s' not understood. Try passing --help instead." % sub)
    return 2


@command("ip")
def c_ip(ctx):
    args = [a for a in ctx.args if a not in ("-4", "-c", "-br", "--brief")]
    brief = "-br" in ctx.args or "--brief" in ctx.args
    m = ctx.m
    a = m.net["active"] if m.net["up"] else {"addresses": [], "gateway": "", "dns": []}
    obj = args[0] if args else ""
    if obj and "address".startswith(obj) or obj in ("a", "addr"):
        if brief:
            ctx.out("lo               UNKNOWN        127.0.0.1/8 ::1/128 ")
            ctx.out("%-16s UP             %s " % (IFACE, " ".join(a["addresses"])))
            return 0
        ctx.out("1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN group default qlen 1000")
        ctx.out("    link/loopback 00:00:00:00:00:00 brd 00:00:00:00:00:00")
        ctx.out("    inet 127.0.0.1/8 scope host lo\n       valid_lft forever preferred_lft forever")
        ctx.out("2: %s: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc mq state UP group default qlen 1000" % IFACE)
        ctx.out("    link/ether %s brd ff:ff:ff:ff:ff:ff\n    altname enp3s0" % m.net["mac"])
        for ad in a["addresses"]:
            net = ipaddress.IPv4Interface(ad).network
            dyn = "dynamic " if m.net["active"].get("method") == "auto" else ""
            ctx.out("    inet %s brd %s scope global %snoprefixroute %s" % (ad, net.broadcast_address, dyn, IFACE))
            ctx.out("       valid_lft forever preferred_lft forever")
        return 0
    if obj and ("route".startswith(obj) or obj == "r"):
        if a["gateway"]:
            ctx.out("default via %s dev %s proto static metric 100 " % (a["gateway"], IFACE))
        for ad in a["addresses"]:
            net = ipaddress.IPv4Interface(ad).network
            ctx.out("%s dev %s proto kernel scope link src %s metric 100 " % (net, IFACE, ad.split("/")[0]))
        return 0
    if obj and "link".startswith(obj):
        ctx.out("1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN mode DEFAULT group default qlen 1000")
        ctx.out("2: %s: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc mq state UP mode DEFAULT group default qlen 1000" % IFACE)
        ctx.out("    link/ether %s brd ff:ff:ff:ff:ff:ff" % m.net["mac"])
        return 0
    ctx.err('Object "%s" is unknown, try "ip help".' % obj)
    return 1


@command("ping")
def c_ping(ctx):
    args = list(ctx.args)
    count = 4
    host = None
    i = 0
    while i < len(args):
        if args[i] == "-c" and i + 1 < len(args):
            count = int(args[i + 1])
            i += 2
            continue
        if not args[i].startswith("-"):
            host = args[i]
        i += 1
    if not host:
        ctx.err("ping: usage error: Destination address required")
        return 1
    a = ctx.m.net["active"] if ctx.m.net["up"] else {"addresses": [], "gateway": ""}
    target = host
    if not valid_ip(host):
        if host in ("localhost", "alma"):
            target = "127.0.0.1"
        elif not a.get("dns"):
            ctx.err("ping: %s: Name or service not known" % host)
            return 2
        else:
            target = "142.250.75.238"
    reachable = target.startswith("127.") or any(target == ad.split("/")[0] for ad in a["addresses"])
    for ad in a["addresses"]:
        if ipaddress.IPv4Address(target) in ipaddress.IPv4Interface(ad).network and target == a.get("gateway"):
            reachable = True
    if a.get("gateway") and not reachable and a["addresses"] and target != a["gateway"]:
        reachable = not ipaddress.IPv4Address(target).is_private
    ctx.out("PING %s (%s) 56(84) bytes of data." % (host, target))
    if reachable:
        for s in range(1, count + 1):
            ctx.out("64 bytes from %s: icmp_seq=%d ttl=64 time=0.%d ms" % (target, s, 30 + s))
        ctx.out("\n--- %s ping statistics ---\n%d packets transmitted, %d received, 0%% packet loss, time %dms"
                % (host, count, count, count * 1000 - 1))
        return 0
    for s in range(1, count + 1):
        ctx.out("From %s icmp_seq=%d Destination Host Unreachable" % ((a["addresses"] or ["0.0.0.0"])[0].split("/")[0], s))
    ctx.out("\n--- %s ping statistics ---\n%d packets transmitted, 0 received, +%d errors, 100%% packet loss" % (host, count, count))
    return 1


@command("hostnamectl")
def c_hostnamectl(ctx):
    ctx.out(" Static hostname: alma\n       Icon name: computer-vm\n         Chassis: vm\n"
            "Operating System: AlmaLinux 10.0 (Purple Lion)\n          Kernel: Linux 6.12.0-55.el10.x86_64\n"
            "    Architecture: x86-64")
