"""Stockage : fstab, mount, quotas, disques, fdisk, LVM."""
import re
import time

from . import command, opts
from ..fs import FSError, new_node, norm
from ..machine import BOOT_UUID

KNOWN_FS = {"xfs", "ext4", "ext3", "ext2", "swap", "nfs", "nfs4", "tmpfs", "vfat", "auto", "iso9660", "btrfs"}
KNOWN_OPTS = {"defaults", "ro", "rw", "usrquota", "grpquota", "quota", "uquota", "gquota", "prjquota", "pquota",
              "noexec", "exec", "nosuid", "suid", "nodev", "dev", "noatime", "atime", "relatime", "auto",
              "noauto", "user", "nouser", "users", "async", "sync", "_netdev", "nofail", "discard", "owner",
              "usrjquota", "grpjquota", "jqfmt", "context", "uid", "gid", "umask", "mode", "size", "errors"}


# ------------------------------------------------------------------ fstab
def fstab_entries(m):
    """Retourne (entrées, erreurs). Une entrée = dict(dev, mp, fstype, opts, line_no)."""
    try:
        content = m.fs.read("/etc/fstab")
    except FSError:
        return [], ["/etc/fstab introuvable"]
    entries, errors = [], []
    for i, raw in enumerate(content.split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        f = line.split()
        if len(f) < 4 or len(f) > 6:
            errors.append("ligne %d : %d colonne(s) au lieu de 6 (« %s »)" % (i, len(f), line))
            continue
        dev, mp, fstype, options = f[0], f[1], f[2], f[3]
        rest = f[4:]
        for x in rest:
            if not x.isdigit():
                errors.append("ligne %d : « %s » n'est pas un nombre (colonnes dump/pass)" % (i, x))
        if fstype not in KNOWN_FS:
            errors.append("ligne %d : type de système de fichiers inconnu « %s »" % (i, fstype))
        bad = [o for o in options.split(",") if o.split("=")[0] not in KNOWN_OPTS and not o.startswith("x-")]
        if bad:
            errors.append("ligne %d : option(s) inconnue(s) « %s »" % (i, ",".join(bad)))
        if fstype == "xfs" and any(o in ("usrquota", "grpquota") for o in options.split(",")) and mp in ("/", ):
            pass
        if not device_exists(m, dev):
            errors.append("ligne %d : périphérique introuvable « %s »" % (i, dev))
        if mp not in ("none", "swap") and not m.fs.isdir(mp):
            errors.append("ligne %d : le point de montage « %s » n'existe pas" % (i, mp))
        entries.append({"dev": dev, "mp": mp, "fstype": fstype, "opts": options.split(","), "line": i})
    return entries, errors


def device_exists(m, dev):
    if dev.startswith("UUID="):
        return dev[5:] == BOOT_UUID
    if dev.startswith("LABEL="):
        return False
    if m.lv_key(dev):
        return True
    disk, part = m.part_by_dev(dev)
    if part is not None:
        return True
    if ":" in dev:  # nfs
        return True
    return dev in ("tmpfs", "/dev/sda", "proc", "sysfs")


def fstab_for(m, mp):
    entries, _ = fstab_entries(m)
    for e in entries:
        if e["mp"] == mp:
            return e
    return None


def effective_opts(opts_list, fstype):
    """defaults,usrquota -> [rw, relatime, quota, usrquota] (comme l'affiche mount)."""
    res = ["ro" if "ro" in opts_list else "rw", "relatime"]
    if fstype == "ext4" and any(o in ("usrquota", "grpquota", "quota") for o in opts_list):
        res.append("quota")
    for o in opts_list:
        if o in ("usrquota", "grpquota", "noexec", "nosuid", "nodev", "noatime", "sync"):
            if o not in res:
                res.append(o)
        if fstype == "xfs" and o in ("uquota", "usrquota"):
            res.append("usrquota")
    return res


# ------------------------------------------------------------------ mount
def _mount_lines(m):
    lines = ["proc on /proc type proc (rw,nosuid,nodev,noexec,relatime)",
             "sysfs on /sys type sysfs (rw,nosuid,nodev,noexec,relatime,seclabel)",
             "devtmpfs on /dev type devtmpfs (rw,nosuid,seclabel,size=4096k,nr_inodes=465788,mode=755)",
             "tmpfs on /run type tmpfs (rw,nosuid,nodev,seclabel,size=748964k,nr_inodes=819200,mode=755)"]
    order = sorted(m.mounts.keys(), key=lambda x: (len(x), x))
    for mp in order:
        info = m.mounts[mp]
        opts_s = ",".join(info["opts"] + (["seclabel", "attr2", "inode64", "logbufs=8", "logbsize=32k", "noquota"]
                                          if info["fstype"] == "xfs" and "usrquota" not in info["opts"] else
                                          (["seclabel"] if info["fstype"] != "nfs" else [])))
        lines.append("%s on %s type %s (%s)" % (info["dev"], mp, info["fstype"], opts_s))
    return lines


@command("mount")
def c_mount(ctx):
    args = list(ctx.args)
    m = ctx.m
    if not args or args == ["-l"] or args == ["-v"]:
        for l in _mount_lines(m):
            ctx.out(l)
        return 0
    o = []
    rest = []
    all_ = False
    i = 0
    tflag = None
    while i < len(args):
        a = args[i]
        if a == "-o" and i + 1 < len(args):
            o.extend(args[i + 1].split(","))
            i += 2
            continue
        if a.startswith("-o") and len(a) > 2:
            o.extend(a[2:].split(","))
        elif a == "-a":
            all_ = True
        elif a == "-t" and i + 1 < len(args):
            tflag = args[i + 1]
            i += 1
        elif a in ("-v", "-n"):
            pass
        else:
            rest.append(a)
        i += 1
    if not ctx.is_root:
        ctx.err("mount: only root can do that")
        return 1
    if all_:
        entries, errors = fstab_entries(m)
        if errors:
            for e in errors:
                ctx.err("mount: /etc/fstab: %s" % e)
            ctx.auto_help("/etc/fstab contient une erreur : NE REDÉMARRE PAS avant de l'avoir corrigée (sinon mode urgence).")
            return 64
        for e in entries:
            if e["mp"] in ("none", "swap") or "noauto" in e["opts"]:
                continue
            if e["mp"] not in m.mounts:
                m.mounts[e["mp"]] = {"dev": e["dev"], "fstype": e["fstype"], "opts": effective_opts(e["opts"], e["fstype"])}
        _fstab_hint(ctx)
        return 0
    if "remount" in o:
        if not rest:
            ctx.err("mount: no mount point specified")
            return 1
        mp = norm(rest[0], ctx.cwd)
        if mp not in m.mounts:
            ctx.err("mount: %s: mount point not mounted or bad option." % rest[0])
            return 32
        info = m.mounts[mp]
        e = fstab_for(m, mp)
        base = list(e["opts"]) if e else []
        extra = [x for x in o if x != "remount"]
        new_opts = base + extra
        if "rw" in extra and "ro" in new_opts:
            new_opts = [x for x in new_opts if x != "ro"]
        if "ro" in extra and "rw" in new_opts:
            new_opts = [x for x in new_opts if x != "rw"]
        bad = [x for x in new_opts if x.split("=")[0] not in KNOWN_OPTS]
        if bad:
            ctx.err("mount: %s: mount point not mounted or bad option." % mp)
            ctx.err("       dmesg(1) may have more information after failed mount system call.")
            return 32
        if info["fstype"] == "xfs" and any(x in ("usrquota", "uquota", "quota") for x in new_opts) and \
                "usrquota" not in info["opts"]:
            ctx.err("mount: %s: mount point not mounted or bad option." % mp)
            ctx.auto_help("sur XFS, les quotas ne s'activent qu'au démarrage (pas avec remount). Ici /home est en ext4.")
            return 32
        info["opts"] = effective_opts(new_opts, info["fstype"])
        _fstab_hint(ctx)
        return 0
    # montage simple : mount /dev/x /mnt  ou  mount /mnt
    if len(rest) == 1:
        e = fstab_for(m, norm(rest[0], ctx.cwd))
        if not e:
            ctx.err("mount: %s: can't find in /etc/fstab." % rest[0])
            return 1
        if e["mp"] in m.mounts:
            ctx.err("mount: %s: %s already mounted on %s." % (e["mp"], e["dev"], e["mp"]))
            return 32
        m.mounts[e["mp"]] = {"dev": e["dev"], "fstype": e["fstype"], "opts": effective_opts(e["opts"], e["fstype"])}
        return 0
    if len(rest) == 2:
        dev, mp = rest[0], norm(rest[1], ctx.cwd)
        if not m.fs.isdir(mp):
            ctx.err("mount: %s: mount point does not exist." % rest[1])
            return 32
        if not device_exists(m, dev):
            ctx.err("mount: %s: special device %s does not exist." % (rest[1], dev))
            return 32
        m.mounts[mp] = {"dev": dev, "fstype": tflag or "xfs", "opts": effective_opts(o, tflag or "xfs")}
        return 0
    ctx.err("mount: bad usage\nTry 'mount --help' for more information.")
    return 1


def _fstab_hint(ctx):
    if ctx.m.fstab_mtime and ctx.m.fstab_mtime > ctx.m.systemd.get("reloaded_at", 0):
        ctx.err("mount: (hint) your fstab has been modified, but systemd still uses\n"
                "       the old version; use 'systemctl daemon-reload' to reload.")


@command("umount")
def c_umount(ctx):
    if not ctx.args:
        ctx.err("umount: bad usage")
        return 1
    mp = norm(ctx.args[-1], ctx.cwd)
    if mp in ("/", "/home", "/boot") or any(s.cwd.startswith(mp) for s in ctx.sh.sessions):
        ctx.err("umount: %s: target is busy." % mp)
        return 32
    if mp not in ctx.m.mounts:
        ctx.err("umount: %s: not mounted." % ctx.args[-1])
        return 32
    del ctx.m.mounts[mp]
    return 0


@command("findmnt")
def c_findmnt(ctx):
    ctx.out("TARGET  SOURCE                     FSTYPE OPTIONS")
    for mp in sorted(ctx.m.mounts):
        if ctx.args and norm(ctx.args[-1]) != mp:
            continue
        i = ctx.m.mounts[mp]
        ctx.out("%-7s %-26s %-6s %s" % (mp, i["dev"], i["fstype"], ",".join(i["opts"])))


# ------------------------------------------------------------------ df / lsblk / blkid
def _gsize(mb):
    """Taille à la manière de lsblk/df -h."""
    if mb >= 1024:
        g = mb / 1024.0
        if abs(g - round(g)) < 0.05:
            return "%dG" % round(g)
        return "%.1fG" % g
    return "%dM" % mb


@command("df")
def c_df(ctx):
    h = any("h" in a for a in ctx.args if a.startswith("-"))
    T = any("T" in a for a in ctx.args if a.startswith("-"))
    targets = [a for a in ctx.args if not a.startswith("-")]
    m = ctx.m
    rows = [("devtmpfs", "devtmpfs", 4, 0, "/dev"), ("tmpfs", "tmpfs", 1829, 0, "/dev/shm"),
            ("tmpfs", "tmpfs", 732, 9, "/run")]
    used = {"/": 2150, "/boot": 250, "/home": 1}
    for mp in sorted(m.mounts, key=len):
        info = m.mounts[mp]
        if mp == "/boot":
            size = 960
        else:
            key = m.lv_key(info["dev"])
            size = m.lvm["lvs"][key]["fs_size"] if key else 1024
            if info["fstype"] == "ext4":
                size = int(size * 0.96)
        rows.append((info["dev"], info["fstype"], size, used.get(mp, 1), mp))
    rows.append(("tmpfs", "tmpfs", 366, 0, "/run/user/0"))
    if targets:
        wanted = set()
        for t in targets:
            p = norm(t, ctx.cwd)
            wanted.add(m.mount_of(p) if not p.startswith("/dev") else p)
        rows = [r for r in rows if r[4] in wanted or r[0] in wanted]
    hdr = "Filesystem                  %sSize  Used Avail Use%% Mounted on" % ("Type      " if T else "")
    if not h:
        hdr = "Filesystem                 %s1K-blocks    Used Available Use%% Mounted on" % ("Type     " if T else "")
    ctx.out(hdr)
    for dev, fstype, size, usedmb, mp in rows:
        avail = max(0, size - usedmb)
        pct = int(round(100.0 * usedmb / size)) if size else 0
        t = ("%-9s " % fstype) if T else ""
        if h:
            ctx.out("%-27s %s%5s %5s %5s %3d%% %s" % (dev, t, _gsize(size), _gsize(usedmb) if usedmb else "0",
                                                     _gsize(avail), pct, mp))
        else:
            ctx.out("%-26s %s%10d %7d %9d %3d%% %s" % (dev, t, size * 1024, usedmb * 1024, avail * 1024, pct, mp))
    return 0


@command("lsblk")
def c_lsblk(ctx):
    m = ctx.m
    showfs = "-f" in ctx.args
    ctx.out("NAME               MAJ:MIN RM  SIZE RO TYPE MOUNTPOINTS" if not showfs else
            "NAME               FSTYPE      MOUNTPOINTS")
    for disk, d in m.disk.items():
        ctx.out("%-18s   8:0    0 %4s  0 disk " % (disk, _gsize(d["sectors"] * 512 // 1048576)) if not showfs else disk)
        parts = [p for p in d["parts"] if p["n"] in d["kernel"]]
        for idx, p in enumerate(parts):
            last = idx == len(parts) - 1
            dev = "/dev/%s%d" % (disk, p["n"])
            br = "└─" if last else "├─"
            mp = ""
            for mpt, info in m.mounts.items():
                if info["dev"] == dev:
                    mp = mpt
            fstype = "xfs" if p["n"] == 1 else ("LVM2_member" if dev in m.lvm["pvs"] else "")
            if showfs:
                ctx.out("%-18s %-11s %s" % (br + disk + str(p["n"]), fstype, mp))
            else:
                ctx.out("%-18s   8:%-3d  0 %4s  0 part %s" % (br + "%s%d" % (disk, p["n"]), p["n"], _gsize(m.part_mb(p)), mp))
            pv = m.lvm["pvs"].get(dev)
            if pv:
                order = {"root": 0, "swap": 1, "home": 2}
                lvs = sorted([(k, lv) for k, lv in m.lvm["lvs"].items() if k.split("/")[0] == pv["vg"]],
                             key=lambda x: order.get(x[0].split("/")[1], 9))
                if dev != sorted(x for x in m.lvm["pvs"] if m.lvm["pvs"][x]["vg"] == pv["vg"])[0]:
                    lvs = [(k, lv) for k, lv in lvs if k == "almalinux/home" and lv["size"] > 5112]
                for j, (k, lv) in enumerate(lvs):
                    vg, name = k.split("/")
                    pre = ("  " if last else "│ ") + ("└─" if j == len(lvs) - 1 else "├─")
                    mpl = {"root": "/", "swap": "[SWAP]", "home": "/home"}.get(name, "")
                    for mpt, info in m.mounts.items():
                        if m.lv_key(info["dev"]) == k:
                            mpl = mpt
                    size = lv["size"]
                    if showfs:
                        ctx.out("%-18s %-11s %s" % (pre + "%s-%s" % (vg, name), lv["fs"], mpl))
                    else:
                        ctx.out("%-18s 253:%-3d  0 %4s  0 lvm  %s" % (pre + "%s-%s" % (vg, name),
                                                                    ["root", "swap", "home"].index(name) if name in ("root", "swap", "home") else 3,
                                                                    _gsize(size), mpl))
    if not showfs:
        ctx.out("sr0                 11:0    1 1024M  0 rom  ")
    return 0


@command("blkid", root=True)
def c_blkid(ctx):
    ctx.out('/dev/sda1: UUID="%s" TYPE="xfs" PARTUUID="6b1f6a8c-01"' % BOOT_UUID)
    ctx.out('/dev/sda2: UUID="Xq2lL3-aB1c-Zz9d" TYPE="LVM2_member" PARTUUID="6b1f6a8c-02"')
    ctx.out('/dev/mapper/almalinux-root: UUID="a1b2c3d4-1111-4222-8333-944455556666" TYPE="xfs"')
    ctx.out('/dev/mapper/almalinux-swap: UUID="b2c3d4e5-2222-4333-8444-a55566667777" TYPE="swap"')
    ctx.out('/dev/mapper/almalinux-home: UUID="c3d4e5f6-3333-4444-8555-b66677778888" TYPE="ext4"')
    for p in ctx.m.disk["sda"]["parts"]:
        if p["n"] > 2 and p["n"] in ctx.m.disk["sda"]["kernel"]:
            t = ' TYPE="LVM2_member"' if "/dev/sda%d" % p["n"] in ctx.m.lvm["pvs"] else ""
            ctx.out('/dev/sda%d:%s PARTUUID="6b1f6a8c-0%d"' % (p["n"], t, p["n"]))


# ------------------------------------------------------------------ fdisk
TYPES = {"83": "Linux", "8e": "Linux LVM", "82": "Linux swap / Solaris", "5": "Extended", "7": "HPFS/NTFS/exFAT",
         "b": "W95 FAT32", "fd": "Linux raid autodetect", "ef": "EFI (FAT-12/16/32)"}
TYPE_ALIASES = {"linux": "83", "lvm": "8e", "swap": "82", "raid": "fd", "uefi": "ef", "extended": "5"}


def _print_table(ctx, disk, d, write):
    sectors = d["sectors"]
    write("Disk /dev/%s: %d GiB, %d bytes, %d sectors" % (disk, sectors * 512 // (1024 ** 3), sectors * 512, sectors))
    write("Disk model: VMware Virtual S\nUnits: sectors of 1 * 512 = 512 bytes")
    write("Sector size (logical/physical): 512 bytes / 512 bytes\nI/O size (minimum/optimal): 512 bytes / 512 bytes")
    write("Disklabel type: dos\nDisk identifier: %s\n" % d["id"])
    if d["parts"]:
        write("Device     Boot    Start      End  Sectors Size Id Type")
        for p in sorted(d["parts"], key=lambda x: x["n"]):
            n = p["end"] - p["start"] + 1
            write("/dev/%s%d  %s %9d %8d %8d %4s %2s %s" % (disk, p["n"], "*" if p.get("boot") else " ", p["start"],
                                                          p["end"], n, _gsize(n * 512 // 1048576), p["type"],
                                                          TYPES.get(p["type"], "Unknown")))


def _free_ranges(d):
    used = sorted((p["start"], p["end"]) for p in d["parts"])
    ranges = []
    cur = 2048
    for s, e in used:
        if s > cur:
            ranges.append((cur, s - 1))
        cur = max(cur, e + 1)
    if cur < d["sectors"]:
        ranges.append((cur, d["sectors"] - 1))
    return ranges


def _parse_size(v, first):
    v = v.strip()
    m = re.match(r"^\+(\d+)([KMGT]i?B?)?$", v, re.I)
    if m:
        n = int(m.group(1))
        unit = (m.group(2) or "S").upper()[0]
        mult = {"K": 2, "M": 2048, "G": 2048 * 1024, "T": 2048 * 1024 * 1024, "S": 1}[unit]
        return first + n * mult - 1
    if v.isdigit():
        return int(v)
    return None


@command("fdisk", root=True)
def c_fdisk(ctx):
    args = list(ctx.args)
    m = ctx.m
    if "-l" in args:
        targets = [a for a in args if a != "-l"] or ["/dev/sda"]
        for t in targets:
            disk = t.replace("/dev/", "")
            if disk not in m.disk:
                ctx.err("fdisk: cannot open %s: No such file or directory" % t)
                return 1
            _print_table(ctx, disk, m.disk[disk], ctx.out)
        return 0
    if not args:
        ctx.err("Usage:\n fdisk [options] <disk>         change partition table\n fdisk [options] -l [<disk>...] list partition table(s)")
        return 1
    dev = args[0]
    disk = dev.replace("/dev/", "")
    if disk not in m.disk:
        if re.match(r"^sda\d+$", disk):
            ctx.err("fdisk: %s : c'est une PARTITION ; fdisk travaille sur le DISQUE entier (/dev/sda)." % dev)
        else:
            ctx.err("fdisk: cannot open %s: No such file or directory" % dev)
        return 1
    import copy
    d = copy.deepcopy(m.disk[disk])
    say = ctx.say
    say("\nWelcome to fdisk (util-linux 2.40.2).\nChanges will remain in memory only, until you decide to write them.\n"
        "Be careful before using the write command.\n")
    while True:
        try:
            c = ctx.ask("Command (m for help): ").strip()
        except EOFError:
            return 0
        if c == "m":
            say("\nHelp:\n\n  DOS (MBR)\n   a   toggle a bootable flag\n\n  Generic\n   d   delete a partition\n"
                "   l   list known partition types\n   n   add a new partition\n   p   print the partition table\n"
                "   t   change a partition type\n\n  Save & Exit\n   w   write table to disk and exit\n"
                "   q   quit without saving changes\n")
        elif c == "p":
            _print_table(ctx, disk, d, say)
            say("")
        elif c == "l":
            for k in ("83", "8e", "82", "5", "fd", "ef"):
                say(" %2s  %s" % (k, TYPES[k]))
        elif c == "q":
            return 0
        elif c == "n":
            free = _free_ranges(d)
            used_nums = [p["n"] for p in d["parts"]]
            if len(used_nums) >= 4:
                say("The maximum number of partitions has been created.")
                continue
            if not free or free[-1][1] - free[-1][0] < 2048:
                say("No free sectors available.")
                continue
            say("Partition type\n   p   primary (%d primary, 0 extended, %d free)\n   e   extended (container for logical partitions)"
                % (len(used_nums), 4 - len(used_nums)))
            t = ctx.ask("Select (default p): ").strip() or "p"
            if t not in ("p", "e"):
                say("Value out of range.")
                continue
            if t == "p":
                pass
            free_nums = [n for n in range(1, 5) if n not in used_nums]
            num = ctx.ask("Partition number (%s, default %d): " % (",".join(map(str, free_nums)), free_nums[0])).strip()
            num = int(num) if num.isdigit() else (free_nums[0] if not num else -1)
            if num not in free_nums:
                say("Value out of range.")
                continue
            lo, hi = free[-1] if free[0][1] - free[0][0] < 2048 else free[0]
            first = ctx.ask("First sector (%d-%d, default %d): " % (lo, hi, lo)).strip()
            first = int(first) if first.isdigit() else (lo if not first else -1)
            if not lo <= first <= hi:
                say("Value out of range.")
                continue
            last_in = ctx.ask("Last sector, +/-sectors or +/-size{K,M,G,T,P} (%d-%d, default %d): " % (first, hi, hi)).strip()
            last = hi if not last_in else _parse_size(last_in, first)
            if last is None or not first < last <= hi:
                say("Value out of range.")
                if last_in and not last_in.startswith("+") and not last_in.isdigit():
                    ctx.auto_help("pour une taille, il faut le + devant : +1G")
                continue
            d["parts"].append({"n": num, "start": first, "end": last, "type": "83" if t == "p" else "5", "boot": False})
            say("\nCreated a new partition %d of type 'Linux' and of size %s.\n" % (num, _gsize((last - first + 1) * 512 // 1048576)))
        elif c == "t":
            nums = sorted(p["n"] for p in d["parts"])
            if not nums:
                say("No partition is defined yet!")
                continue
            num = ctx.ask("Partition number (%s, default %d): " % (",".join(map(str, nums)), nums[-1])).strip()
            num = int(num) if num.isdigit() else (nums[-1] if not num else -1)
            if num not in nums:
                say("Value out of range.")
                continue
            code = ctx.ask("Hex code or alias (type L to list all): ").strip().lower()
            if code == "l":
                for k in ("83", "8e", "82", "fd"):
                    say(" %2s  %s" % (k, TYPES[k]))
                code = ctx.ask("Hex code or alias (type L to list all): ").strip().lower()
            code = TYPE_ALIASES.get(code, code)
            if code not in TYPES:
                say("Failed to parse '%s' partition type." % code)
                continue
            for p in d["parts"]:
                if p["n"] == num:
                    p["type"] = code
            say("Changed type of partition 'Linux' to '%s'.\n" % TYPES[code])
        elif c == "d":
            nums = sorted(p["n"] for p in d["parts"])
            num = ctx.ask("Partition number (%s, default %d): " % (",".join(map(str, nums)), nums[-1])).strip()
            num = int(num) if num.isdigit() else (nums[-1] if not num else -1)
            if num in (1, 2):
                say("(simulateur) suppression de sda%d refusée : elle contient le système !" % num)
                continue
            d["parts"] = [p for p in d["parts"] if p["n"] != num]
            say("Partition %d has been deleted.\n" % num)
        elif c == "a":
            say("The bootable flag on partition 1 is enabled now.")
        elif c == "w":
            kernel = m.disk[disk]["kernel"]
            d["kernel"] = kernel
            m.disk[disk] = d
            say("The partition table has been altered.\nCalling ioctl() to re-read partition table.")
            if any(p["n"] not in kernel for p in d["parts"]) or any(n not in [p["n"] for p in d["parts"]] for n in kernel):
                say("Re-reading the partition table failed.: Device or resource busy\n\n"
                    "The kernel still uses the old table. The new table will be used at the next reboot or after you\n"
                    "run partprobe(8) or partx(8).\n")
                ctx.auto_help("tape maintenant « partprobe » pour que le noyau voie la nouvelle partition.")
            say("Syncing disks.\n")
            return 0
        elif c == "":
            continue
        else:
            say("%s: unknown command" % c)


@command("partprobe", "partx", root=True)
def c_partprobe(ctx):
    for disk, d in ctx.m.disk.items():
        d["kernel"] = [p["n"] for p in d["parts"]]
        fsd = ctx.m.fs.get("/dev")
        for p in d["parts"]:
            name = "%s%d" % (disk, p["n"])
            if name not in fsd["k"]:
                fsd["k"][name] = new_node("b", 0o660, 0, 6)
    return 0


# ------------------------------------------------------------------ LVM
def _lvsize(mb):
    g = mb / 1024.0
    s = "%.2f" % g
    if abs(float(s) - g) > 1e-9:
        if float(s) > g:
            return "<%sg" % s
    return "%sg" % s


def _pv_size_for(m, dev):
    disk, p = m.part_by_dev(dev)
    mb = m.part_mb(p)
    return (mb - 4) // 4 * 4


def _check_dev(ctx, dev, cmd):
    m = ctx.m
    disk, p = m.part_by_dev(dev)
    if p is None or p["n"] not in m.disk[disk]["kernel"]:
        ctx.err("  No device found for %s." % dev)
        if p is not None:
            ctx.auto_help("le noyau ne voit pas encore %s : tape « partprobe » après fdisk." % dev)
        return None
    return p


@command("pvcreate", root=True)
def c_pvcreate(ctx):
    devs = [a for a in ctx.args if not a.startswith("-")]
    if not devs:
        ctx.err("  Please enter a physical volume path.")
        return 3
    m = ctx.m
    for dev in devs:
        if dev in m.lvm["pvs"]:
            pv = m.lvm["pvs"][dev]
            if pv["vg"]:
                ctx.err('  Can\'t initialize physical volume "%s" of volume group "%s" without -ff' % (dev, pv["vg"]))
                ctx.err("  %s: physical volume not initialized." % dev)
                return 5
            continue
        if dev == "/dev/sda1" or dev == "/dev/sda":
            ctx.err("  Cannot use %s: device is partitioned" % dev if dev == "/dev/sda" else
                    "  Can't open %s exclusively.  Mounted filesystem?" % dev)
            return 5
        p = _check_dev(ctx, dev, "pvcreate")
        if p is None:
            return 5
        if p["type"] != "8e":
            ctx.auto_help("la partition %s n'est pas de type 8e (Linux LVM). Ça marche quand même, mais l'examen "
                          "attend le type LVM : fdisk → t → 8e." % dev)
        m.lvm["pvs"][dev] = {"vg": "", "size": _pv_size_for(m, dev)}
        ctx.out('  Physical volume "%s" successfully created.' % dev)
    return 0


@command("pvs", "pvdisplay", "pvscan", root=True)
def c_pvs(ctx):
    m = ctx.m
    if ctx.name == "pvdisplay":
        for dev, pv in sorted(m.lvm["pvs"].items()):
            ctx.out('  --- Physical volume ---\n  PV Name               %s\n  VG Name               %s\n'
                    '  PV Size               %s\n  Allocatable           yes\n' % (dev, pv["vg"], _lvsize(pv["size"]).replace("g", " GiB")))
        return 0
    ctx.out("  PV         VG        Fmt  Attr PSize   PFree ")
    for dev, pv in sorted(m.lvm["pvs"].items()):
        if pv["vg"]:
            used = 0
            if dev == "/dev/sda2":
                free = 4 if m.vg_free(pv["vg"]) >= 4 else m.vg_free(pv["vg"])
            else:
                free = max(0, m.vg_free(pv["vg"]) - (4 if m.vg_free(pv["vg"]) > 4 else 0))
                free = min(free, pv["size"])
        else:
            free = pv["size"]
        ctx.out("  %-10s %-9s lvm2 a--  %7s %6s" % (dev, pv["vg"], _lvsize(pv["size"]), _lvsize(free) if free else "0 "))
    return 0


@command("vgs", "vgdisplay", "vgscan", root=True)
def c_vgs(ctx):
    m = ctx.m
    for vg in m.lvm["vgs"]:
        npv = sum(1 for pv in m.lvm["pvs"].values() if pv["vg"] == vg)
        nlv = sum(1 for k in m.lvm["lvs"] if k.split("/")[0] == vg)
        if ctx.name == "vgdisplay":
            free = m.vg_free(vg)
            ctx.out("  --- Volume group ---\n  VG Name               %s\n  Cur LV                %d\n  Cur PV                %d\n"
                    "  VG Size               %s\n  PE Size               4.00 MiB\n  Total PE              %d\n"
                    "  Free  PE / Size       %d / %s" % (vg, nlv, npv, _lvsize(m.vg_size(vg)).replace("g", " GiB"),
                                                       m.vg_size(vg) // 4, free // 4, ("%d.00 MiB" % free) if free < 1024 else _lvsize(free).replace("g", " GiB")))
        else:
            ctx.out("  VG        #PV #LV #SN Attr   VSize   VFree ")
            free = m.vg_free(vg)
            ctx.out("  %-9s %3d %3d   0 wz--n- %7s %s" % (vg, npv, nlv, _lvsize(m.vg_size(vg)),
                                                         ("%d.00m" % free) if 0 < free < 1024 else (_lvsize(free) if free else "   0 ")))
    return 0


@command("vgextend", root=True)
def c_vgextend(ctx):
    args = [a for a in ctx.args if not a.startswith("-")]
    if len(args) < 2:
        ctx.err("  Please enter volume group name and physical volume(s)")
        return 3
    vg, devs = args[0], args[1:]
    m = ctx.m
    if vg not in m.lvm["vgs"]:
        ctx.err('  Volume group "%s" not found\n  Cannot process volume group %s' % (vg, vg))
        if vg.startswith("/dev"):
            ctx.auto_help("vgextend prend d'abord le NOM du VG (ex. almalinux), puis la partition : vgextend almalinux /dev/sda3")
        return 5
    for dev in devs:
        pv = m.lvm["pvs"].get(dev)
        if pv and pv["vg"]:
            ctx.err('  Physical volume \'%s\' is already in volume group \'%s\'' % (dev, pv["vg"]))
            ctx.err('  Unable to add physical volume \'%s\' to volume group \'%s\'' % (dev, vg))
            return 5
        if not pv:
            p = _check_dev(ctx, dev, "vgextend")
            if p is None:
                return 5
            m.lvm["pvs"][dev] = {"vg": "", "size": _pv_size_for(m, dev)}
            ctx.out('  Physical volume "%s" successfully created.' % dev)
        m.lvm["pvs"][dev]["vg"] = vg
    ctx.out('  Volume group "%s" successfully extended' % vg)
    return 0


@command("lvs", "lvdisplay", "lvscan", root=True)
def c_lvs(ctx):
    m = ctx.m
    if ctx.name == "lvdisplay":
        for k, lv in sorted(m.lvm["lvs"].items()):
            ctx.out("  --- Logical volume ---\n  LV Path                /dev/%s\n  LV Name                %s\n"
                    "  VG Name                %s\n  LV Size                %s\n" % (k, k.split("/")[1], k.split("/")[0],
                                                                          _lvsize(lv["size"]).replace("g", " GiB")))
        return 0
    ctx.out("  LV   VG        Attr       LSize   Pool Origin Data%  Meta%  Move Log Cpy%Sync Convert")
    for k, lv in sorted(m.lvm["lvs"].items()):
        vg, name = k.split("/")
        ctx.out("  %-4s %-9s -wi-ao---- %7s" % (name, vg, _lvsize(lv["size"])))
    return 0


def grow_fs(ctx, key, quiet=False, tool=None):
    """Agrandit le système de fichiers du LV jusqu'à la taille du LV."""
    m = ctx.m
    lv = m.lvm["lvs"][key]
    dev = "/dev/mapper/" + key.replace("/", "-")
    if lv["fs"] == "ext4":
        if tool == "xfs_growfs":
            ctx.err("xfs_growfs: %s is not a mounted XFS filesystem" % dev)
            return 1
        if lv["fs_size"] == lv["size"]:
            ctx.out("resize2fs 1.47.1 (20-May-2024)\nThe filesystem is already %d (4k) blocks long.  Nothing to do!\n"
                    % (lv["size"] * 256))
            return 0
        lv["fs_size"] = lv["size"]
        ctx.out("resize2fs 1.47.1 (20-May-2024)\nFilesystem at %s is mounted on /home; on-line resizing required\n"
                "old_desc_blocks = 1, new_desc_blocks = 1\nThe filesystem on %s is now %d (4k) blocks long.\n"
                % (dev, dev, lv["size"] * 256))
        return 0
    if lv["fs"] == "xfs":
        if tool == "resize2fs":
            ctx.err("resize2fs 1.47.1 (20-May-2024)\nresize2fs: Bad magic number in super-block while trying to open %s\n"
                    "Couldn't find valid filesystem superblock." % dev)
            ctx.auto_help("ce volume est en XFS : utilise « xfs_growfs <point de montage> » (ou lvextend -r).")
            return 1
        old = lv["fs_size"]
        lv["fs_size"] = lv["size"]
        ctx.out("meta-data=%s isize=512    agcount=4, agsize=786432 blks\ndata     =                       bsize=4096   blocks=%d, imaxpct=25\n"
                "data blocks changed from %d to %d" % (dev, old * 256, old * 256, lv["size"] * 256))
        return 0
    ctx.err("fsadm: Filesystem \"%s\" on device \"%s\" is not supported by this tool." % (lv["fs"], dev))
    return 1


@command("lvextend", "lvresize", root=True)
def c_lvextend(ctx):
    args = list(ctx.args)
    size = None
    extents = None
    resize = False
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-L", "--size") and i + 1 < len(args):
            size = args[i + 1]
            i += 2
            continue
        if a.startswith("-L") and len(a) > 2:
            size = a[2:]
        elif a in ("-l", "--extents") and i + 1 < len(args):
            extents = args[i + 1]
            i += 2
            continue
        elif a.startswith("-l") and len(a) > 2:
            extents = a[2:]
        elif a in ("-r", "--resizefs"):
            resize = True
        elif re.match(r"^-[a-zA-Z]+$", a):
            if "r" in a:
                resize = True
            if a.endswith("L") and i + 1 < len(args):
                size = args[i + 1]
                i += 1
        else:
            rest.append(a)
        i += 1
    m = ctx.m
    if not rest:
        ctx.err("  Please specify a logical volume path.")
        return 3
    key = m.lv_key(rest[0])
    if not key:
        ctx.err('  Volume group "%s" not found' % rest[0].split("/")[2] if rest[0].count("/") >= 3 else
                '  Failed to find logical volume "%s"' % rest[0])
        return 5
    lv = m.lvm["lvs"][key]
    vg = key.split("/")[0]
    free = m.vg_free(vg)
    if size is None and extents is None:
        ctx.err("  Please specify either size or extents but not both.")
        return 3
    if size is not None:
        mm = re.match(r"^(\+?)(\d+(?:\.\d+)?)([kKmMgGtT]?)$", size)
        if not mm:
            ctx.err('  Invalid argument for --size: %s' % size)
            return 3
        num = float(mm.group(2))
        mult = {"k": 1.0 / 1024, "m": 1, "g": 1024, "t": 1024 * 1024, "": 1}[mm.group(3).lower()]
        mb = int(num * mult)
        new = lv["size"] + mb if mm.group(1) else mb
    else:
        mm = re.match(r"^\+(\d+)%FREE$", extents, re.I)
        if mm:
            new = lv["size"] + (free * int(mm.group(1)) // 100) // 4 * 4
        elif re.match(r"^\+\d+$", extents):
            new = lv["size"] + int(extents[1:]) * 4
        else:
            ctx.err('  Invalid argument for --extents: %s' % extents)
            return 3
    new = (new + 3) // 4 * 4
    if new <= lv["size"]:
        ctx.err("  New size given (%d extents) not larger than existing size (%d extents)" % (new // 4, lv["size"] // 4))
        return 5
    need = new - lv["size"]
    if need > free:
        ctx.err("  Insufficient free space: %d extents needed, but only %d available" % (need // 4, free // 4))
        if free == 4 or free == 0:
            ctx.auto_help("le VG n'a pas assez de place : il faut d'abord ajouter une partition (fdisk → partprobe → "
                          "pvcreate → vgextend).")
        return 5
    old = lv["size"]
    lv["size"] = new
    ctx.out("  Size of logical volume %s changed from %s (%d extents) to %s (%d extents)." % (
        key, _lvsize(old).replace("g", " GiB"), old // 4, _lvsize(new).replace("g", " GiB"), new // 4))
    ctx.out("  Logical volume %s successfully resized." % key)
    if resize:
        grow_fs(ctx, key)
    else:
        ctx.auto_help("le volume logique est agrandi mais PAS le système de fichiers : df -h ne verra rien ! "
                      "Il fallait « -r » (ou maintenant : %s)." % ("resize2fs /dev/" + key if lv["fs"] == "ext4" else "xfs_growfs " + ({"almalinux/root": "/"}.get(key, "/home"))))
    return 0


@command("resize2fs", root=True)
def c_resize2fs(ctx):
    args = [a for a in ctx.args if not a.startswith("-")]
    if not args:
        ctx.err("Usage: resize2fs [-d debug_flags] [-f] [-F] [-M] [-P] [-p] device [-b|-s|new_size]")
        return 1
    key = ctx.m.lv_key(args[0])
    if not key:
        if args[0].startswith("/") and ctx.m.mounts.get(norm(args[0])):
            key = ctx.m.lv_key(ctx.m.mounts[norm(args[0])]["dev"])
    if not key:
        ctx.err("resize2fs 1.47.1 (20-May-2024)\nresize2fs: No such file or directory while trying to open %s" % args[0])
        return 1
    return grow_fs(ctx, key, tool="resize2fs")


@command("xfs_growfs", root=True)
def c_xfs_growfs(ctx):
    args = [a for a in ctx.args if not a.startswith("-")]
    if not args:
        ctx.err("Usage: xfs_growfs [options] mountpoint")
        return 1
    p = args[0]
    key = ctx.m.lv_key(p)
    if not key:
        info = ctx.m.mounts.get(norm(p, ctx.cwd))
        key = ctx.m.lv_key(info["dev"]) if info else None
    if not key:
        ctx.err("xfs_growfs: %s is not a mounted XFS filesystem" % p)
        return 1
    return grow_fs(ctx, key, tool="xfs_growfs")


@command("mkfs.ext4", "mkfs.xfs", "mkfs", root=True)
def c_mkfs(ctx):
    ctx.out("(simulateur) formatage simulé de %s : inutile pour l'examen (on étend un LV existant)." % " ".join(ctx.args))
    return 0


# ------------------------------------------------------------------ quotas
def _quota_mp(ctx, arg):
    p = norm(arg, ctx.cwd)
    if p.startswith("/dev/"):
        for mp, info in ctx.m.mounts.items():
            if info["dev"] == p or ctx.m.lv_key(info["dev"]) == ctx.m.lv_key(p):
                return mp
        return None
    return p if p in ctx.m.mounts else None


def _has_uquota(info):
    return "usrquota" in info["opts"] or "quota" in info["opts"]


@command("quotacheck", root=True)
def c_quotacheck(ctx):
    flags = "".join(a.lstrip("-") for a in ctx.args if a.startswith("-"))
    paths = [a for a in ctx.args if not a.startswith("-")]
    m = ctx.m
    if "a" in flags:
        paths = [mp for mp, i in m.mounts.items() if _has_uquota(i)]
        if not paths:
            ctx.err("quotacheck: Cannot find filesystem to check or filesystem not mounted with quota option.")
            return 1
    if not paths:
        ctx.err("quotacheck: Bad number of arguments.")
        return 1
    for p in paths:
        mp = _quota_mp(ctx, p)
        if not mp:
            ctx.err("quotacheck: Mountpoint (or device) %s not found or has no quota enabled." % p)
            ctx.err("quotacheck: Cannot find filesystem to check or filesystem not mounted with quota option.")
            return 1
        info = m.mounts[mp]
        if not _has_uquota(info):
            ctx.err("quotacheck: Cannot find filesystem to check or filesystem not mounted with quota option.")
            e = fstab_for(m, mp)
            if e and "usrquota" in e["opts"]:
                ctx.auto_help("usrquota est bien dans /etc/fstab, mais le système n'a pas été REMONTÉ : "
                              "« mount -o remount %s » d'abord." % mp)
            else:
                ctx.auto_help("il faut d'abord ajouter « usrquota » dans /etc/fstab pour %s, puis remonter." % mp)
            return 1
        if m.quota.get(mp, {}).get("on") and "f" not in flags:
            ctx.err("quotacheck: Quota for users is enabled on mountpoint %s so quotacheck might damage the file.\n"
                    "Please turn quotas off or use -f to force checking." % mp)
            return 1
        qfile = mp.rstrip("/") + "/aquota.user"
        if not m.fs.exists(qfile) and "c" not in flags:
            ctx.err("quotacheck: Cannot stat old user quota file %s: No such file or directory. Usage will not be subtracted." % qfile)
            ctx.auto_help("ajoute l'option -c pour CRÉER le fichier de quota : quotacheck -cum %s" % mp)
            return 1
        if "m" not in flags:
            ctx.err("quotacheck: Cannot remount filesystem mounted on %s read-only so counted values might not be right.\n"
                    "Please stop all programs writing to filesystem or use -m flag to force checking." % mp)
            ctx.auto_help("ajoute -m : quotacheck -cum %s" % mp)
            return 1
        if "u" not in flags and "g" in flags:
            ctx.out("(quotas groupe seulement)")
        m.fs.write(qfile, "quota-binary\n", None, mode=0o600, uid=0, gid=0)
        m.quota.setdefault(mp, {"on": False, "limits": {}})
        if "v" in flags:
            ctx.out("quotacheck: Scanning %s [%s] done\nquotacheck: Checked 12 directories and 24 files" % (info["dev"], mp))
    return 0


@command("quotaon", "quotaoff", root=True)
def c_quotaon(ctx):
    flags = "".join(a.lstrip("-") for a in ctx.args if a.startswith("-"))
    paths = [a for a in ctx.args if not a.startswith("-")]
    m = ctx.m
    on = ctx.name == "quotaon"
    if "p" in flags:
        for mp in (paths or [x for x in m.mounts]):
            mp2 = _quota_mp(ctx, mp)
            if not mp2:
                continue
            st = "on" if m.quota.get(mp2, {}).get("on") else "off"
            ctx.out("group quota on %s (%s) is off\nuser quota on %s (%s) is %s" % (mp2, m.mounts[mp2]["dev"], mp2,
                                                                                    m.mounts[mp2]["dev"], st))
        return 0
    if "a" in flags:
        paths = [mp for mp, i in m.mounts.items() if _has_uquota(i)]
    if not paths:
        ctx.err("%s: Bad number of arguments." % ctx.name)
        return 1
    for p in paths:
        mp = _quota_mp(ctx, p)
        if not mp:
            ctx.err("%s: Mountpoint (or device) %s not found or has no quota enabled." % (ctx.name, p))
            return 1
        info = m.mounts[mp]
        if not _has_uquota(info):
            ctx.err("%s: Mountpoint (or device) %s not found or has no quota enabled." % (ctx.name, p))
            return 1
        if on:
            if not m.fs.exists(mp.rstrip("/") + "/aquota.user"):
                ctx.err("quotaon: cannot find %s/aquota.user on %s [%s]" % (mp.rstrip("/"), info["dev"], mp))
                ctx.auto_help("lance d'abord « quotacheck -cum %s » pour créer le fichier de quota." % mp)
                return 1
            q = m.quota.setdefault(mp, {"on": False, "limits": {}})
            if q["on"]:
                ctx.err("quotaon: using %s/aquota.user on %s [%s]: Device or resource busy" % (mp.rstrip("/"), info["dev"], mp))
                return 1
            q["on"] = True
            if "v" in flags:
                ctx.out("%s [%s]: user quotas turned on" % (info["dev"], mp))
        else:
            q = m.quota.setdefault(mp, {"on": False, "limits": {}})
            q["on"] = False
            if "v" in flags:
                ctx.out("%s [%s]: user quotas turned off" % (info["dev"], mp))
    return 0


def parse_block_limit(v):
    """Limite de blocs : nombre (ko) ou avec suffixe K/M/G/T."""
    mm = re.match(r"^(\d+)([KkMmGgTt]?)$", v)
    if not mm:
        raise ValueError(v)
    n = int(mm.group(1))
    mult = {"": 1, "k": 1, "m": 1024, "g": 1024 * 1024, "t": 1024 ** 3}[mm.group(2).lower()]
    return n * mult


@command("setquota", root=True)
def c_setquota(ctx):
    args = list(ctx.args)
    kind = "u"
    clean = []
    for a in args:
        if a == "-u":
            kind = "u"
        elif a == "-g":
            kind = "g"
        elif a.startswith("-"):
            continue
        else:
            clean.append(a)
    if len(clean) != 6:
        ctx.err("setquota: Bad number of arguments.")
        ctx.auto_help("syntaxe : setquota -u UTILISATEUR soft_blocs hard_blocs soft_inodes hard_inodes /home "
                      "(6 éléments après -u)")
        return 1
    name, bs, bh, isoft, ih, fsys = clean
    m = ctx.m
    u = m.user(name) if kind == "u" else None
    if kind == "u" and not u:
        ctx.err("setquota: user %s does not exist." % name)
        return 1
    try:
        lims = [parse_block_limit(bs), parse_block_limit(bh), int(isoft), int(ih)]
    except ValueError:
        ctx.err("setquota: Bad block soft limit: %s" % bs)
        return 1
    mp = _quota_mp(ctx, fsys)
    if not mp or not _has_uquota(m.mounts[mp]):
        ctx.err("setquota: Mountpoint (or device) %s not found or has no quota enabled." % fsys)
        ctx.err("setquota: Not all specified mountpoints are using quota.")
        return 1
    if not m.fs.exists(mp.rstrip("/") + "/aquota.user"):
        ctx.err("setquota: Cannot initialize quota on %s: No such file or directory" % m.mounts[mp]["dev"])
        ctx.err("setquota: Quota file not found or has wrong format.")
        return 1
    q = m.quota.setdefault(mp, {"on": False, "limits": {}})
    if kind == "u":
        q["limits"][str(u["uid"])] = lims
    return 0


def _edq_text(m, mp, uid, name):
    lim = m.quota.get(mp, {}).get("limits", {}).get(str(uid), [0, 0, 0, 0])
    blocks, inodes = m.quota_usage(mp, uid)
    return ("Disk quotas for user %s (uid %d):\n"
            "  Filesystem                   blocks       soft       hard     inodes     soft     hard\n"
            "  %-26s %8d %10d %10d %10d %8d %8d\n") % (name, uid, m.mounts[mp]["dev"], blocks, lim[0], lim[1],
                                                      inodes, lim[2], lim[3])


@command("edquota", root=True)
def c_edquota(ctx):
    from .. import editor
    args = list(ctx.args)
    proto = None
    if "-p" in args:
        i = args.index("-p")
        proto = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    names = [a for a in args if not a.startswith("-") and not a.startswith("/")]
    if not names:
        ctx.err("edquota: No quota names specified.")
        return 1
    m = ctx.m
    mps = [mp for mp, i in m.mounts.items() if _has_uquota(i) and m.fs.exists(mp.rstrip("/") + "/aquota.user")]
    if not mps:
        ctx.err("edquota: No filesystems with quota detected.")
        ctx.auto_help("prépare d'abord les quotas : usrquota dans fstab → remount → quotacheck -cum → quotaon.")
        return 1
    mp = mps[0]
    if proto:
        pu = m.user(proto)
        if not pu:
            ctx.err("edquota: user %s does not exist." % proto)
            return 1
        lim = m.quota[mp]["limits"].get(str(pu["uid"]), [0, 0, 0, 0])
        for n in names:
            u = m.user(n)
            if u:
                m.quota[mp]["limits"][str(u["uid"])] = list(lim)
        return 0
    for n in names:
        u = m.user(n)
        if not u:
            ctx.err("edquota: user %s does not exist." % n)
            return 1
        text = _edq_text(m, mp, u["uid"], n)
        res = {}

        def on_save(t):
            for line in t.split("\n"):
                f = line.split()
                if len(f) == 7 and f[0].startswith("/dev"):
                    try:
                        res["lim"] = [int(f[2]), int(f[3]), int(f[5]), int(f[6])]
                    except ValueError:
                        return "Ligne invalide : les colonnes soft/hard doivent être des nombres."
                    return None
            return "Ligne du système de fichiers introuvable : modifie la ligne 3 avec « r 3 ... »."
        ctx.say("(astuce) modifie la ligne 3 : r 3 /dev/mapper/almalinux-home <blocs> <soft> <hard> <inodes> <soft> <hard>")
        editor.edit(ctx.sh, text, "/tmp//EdP.aXyZ12", on_save)
        if "lim" in res:
            m.quota.setdefault(mp, {"on": False, "limits": {}})["limits"][str(u["uid"])] = res["lim"]
    return 0


@command("repquota", root=True)
def c_repquota(ctx):
    paths = [a for a in ctx.args if not a.startswith("-")]
    m = ctx.m
    human = "-s" in ctx.args
    if "-a" in ctx.args or not paths:
        paths = [mp for mp, i in m.mounts.items() if _has_uquota(i)]
        if not paths:
            ctx.err("repquota: Mountpoint (or device) not found or has no quota enabled.")
            return 1
    for p in paths:
        mp = _quota_mp(ctx, p)
        if not mp or not _has_uquota(m.mounts[mp]) or not m.fs.exists(mp.rstrip("/") + "/aquota.user"):
            ctx.err("repquota: Mountpoint (or device) %s not found or has no quota enabled." % p)
            ctx.err("repquota: Not all specified mountpoints are using quota.")
            return 1
        q = m.quota.get(mp, {"on": False, "limits": {}})
        ctx.out("*** Report for user quotas on device %s" % m.mounts[mp]["dev"])
        ctx.out("Block grace time: 7days; Inode grace time: 7days")
        ctx.out("                        Block limits                File limits")
        ctx.out("User            used    soft    hard  grace    used  soft  hard  grace")
        ctx.out("----------------------------------------------------------------------")
        uids = set([0])
        for pth, n in m.fs.walk(mp):
            uids.add(n["u"])
        uids |= set(int(x) for x in q["limits"])
        for uid in sorted(uids):
            blocks, inodes = m.quota_usage(mp, uid)
            lim = q["limits"].get(str(uid), [0, 0, 0, 0])
            name = m.uname(uid)
            flag = ("+" if lim[1] and blocks > lim[1] else "-") + ("+" if lim[3] and inodes > lim[3] else "-")
            if human:
                ctx.out("%-10s%s %7s %7s %7s       %7d %5d %5d" % (name, flag, "%dK" % blocks, "%dM" % (lim[0] // 1024) if lim[0] else "0K",
                                                                "%dM" % (lim[1] // 1024) if lim[1] else "0K", inodes, lim[2], lim[3]))
            else:
                ctx.out("%-10s%s %7d %7d %7d       %7d %5d %5d" % (name, flag, blocks, lim[0], lim[1], inodes, lim[2], lim[3]))
        ctx.out("")
        if not q.get("on"):
            ctx.out("(attention : les quotas sont définis mais PAS activés : quotaon %s)" % mp) if ctx.sh.assist else None
    return 0


@command("quota")
def c_quota(ctx):
    names = [a for a in ctx.args if not a.startswith("-")] or [ctx.user]
    m = ctx.m
    for n in names:
        u = m.user(n)
        if not u:
            ctx.err("quota: user %s does not exist." % n)
            return 1
        mps = [mp for mp, i in m.mounts.items() if _has_uquota(i) and m.quota.get(mp, {}).get("on")]
        lim_any = False
        lines = []
        for mp in mps:
            lim = m.quota[mp]["limits"].get(str(u["uid"]))
            if not lim:
                continue
            lim_any = True
            blocks, inodes = m.quota_usage(mp, u["uid"])
            lines.append("%15s %7d %7d %7d %7s %7d %5d %5d" % (m.mounts[mp]["dev"], blocks, lim[0], lim[1], "", inodes, lim[2], lim[3]))
        if not lim_any:
            ctx.out("Disk quotas for user %s (uid %d): none" % (n, u["uid"]))
        else:
            ctx.out("Disk quotas for user %s (uid %d): " % (n, u["uid"]))
            ctx.out("     Filesystem  blocks   quota   limit   grace   files   quota   limit   grace")
            for l in lines:
                ctx.out(l)
    return 0
