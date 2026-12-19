"""État complet de la fausse machine AlmaLinux (sérialisable en JSON)."""
import copy
import datetime
import hashlib
import random
import time

from .fs import FS, FSError, Cred, new_node, norm, size_of

HOSTNAME = "alma"
IFACE = "ens160"
EPOCH = datetime.date(1970, 1, 1)

# ---------------------------------------------------------------- contenu initial
PASSWD = """root:x:0:0:root:/root:/bin/bash
bin:x:1:1:bin:/bin:/sbin/nologin
daemon:x:2:2:daemon:/sbin:/sbin/nologin
adm:x:3:4:adm:/var/adm:/sbin/nologin
lp:x:4:7:lp:/var/spool/lpd:/sbin/nologin
sync:x:5:0:sync:/sbin:/bin/sync
shutdown:x:6:0:shutdown:/sbin:/sbin/shutdown
halt:x:7:0:halt:/sbin:/sbin/halt
mail:x:8:12:mail:/var/spool/mail:/sbin/nologin
operator:x:11:0:operator:/root:/sbin/nologin
games:x:12:100:games:/usr/games:/sbin/nologin
ftp:x:14:50:FTP User:/var/ftp:/sbin/nologin
nobody:x:65534:65534:Kernel Overflow User:/:/sbin/nologin
systemd-coredump:x:999:997:systemd Core Dumper:/:/sbin/nologin
dbus:x:81:81:System Message Bus:/:/sbin/nologin
tss:x:59:59:Account used for TPM access:/:/usr/sbin/nologin
sshd:x:74:74:Privilege-separated SSH:/usr/share/empty.sshd:/usr/sbin/nologin
chrony:x:998:996:chrony system user:/var/lib/chrony:/sbin/nologin
etudiant:x:1000:1000:etudiant:/home/etudiant:/bin/bash
"""

GROUP = """root:x:0:
bin:x:1:
daemon:x:2:
sys:x:3:
adm:x:4:
tty:x:5:
disk:x:6:
lp:x:7:
mem:x:8:
kmem:x:9:
wheel:x:10:etudiant
cdrom:x:11:
mail:x:12:
man:x:15:
dialout:x:18:
floppy:x:19:
games:x:20:
tape:x:33:
video:x:39:
ftp:x:50:
lock:x:54:
audio:x:63:
users:x:100:
nobody:x:65534:
utmp:x:22:
input:x:999:
systemd-journal:x:190:
systemd-coredump:x:997:
dbus:x:81:
tss:x:59:
sshd:x:74:
chrony:x:996:
etudiant:x:1000:
"""

SKEL_BASHRC = """# .bashrc

# Source global definitions
if [ -f /etc/bashrc ]; then
    . /etc/bashrc
fi

# User specific aliases and functions
"""

SKEL_PROFILE = """# .bash_profile

# Get the aliases and functions
if [ -f ~/.bashrc ]; then
    . ~/.bashrc
fi

# User specific environment and startup programs
"""

ROOT_BASHRC = """# .bashrc

# User specific aliases and functions

alias rm='rm -i'
alias cp='cp -i'
alias mv='mv -i'

# Source global definitions
if [ -f /etc/bashrc ]; then
    . /etc/bashrc
fi
"""

FSTAB = """
#
# /etc/fstab
# Created by anaconda on Mon Sep  1 09:12:44 2025
#
# Accessible filesystems, by reference, are maintained under '/dev/disk/'.
# See man pages fstab(5), findfs(8), mount(8) and/or blkid(8) for more info.
#
# After editing this file, run 'systemctl daemon-reload' to update systemd
# units generated from this file.
#
/dev/mapper/almalinux-root /                       xfs     defaults        0 0
UUID=6c1e8f3b-2d4a-4f5e-9b7c-1a2b3c4d5e6f /boot                   xfs     defaults        0 0
/dev/mapper/almalinux-home /home                   ext4    defaults        1 2
/dev/mapper/almalinux-swap none                    swap    defaults        0 0
"""

BOOT_UUID = "6c1e8f3b-2d4a-4f5e-9b7c-1a2b3c4d5e6f"

OS_RELEASE = """NAME="AlmaLinux"
VERSION="10.0 (Purple Lion)"
ID="almalinux"
ID_LIKE="rhel centos fedora"
VERSION_ID="10.0"
PLATFORM_ID="platform:el10"
PRETTY_NAME="AlmaLinux 10.0 (Purple Lion)"
"""

NM_DEFAULT = """[connection]
id=ens160
uuid=5fb06bd0-0bb0-7ffb-45f1-d6edd65f3e03
type=ethernet
autoconnect-priority=-999
interface-name=ens160

[ethernet]

[ipv4]
method=auto

[ipv6]
addr-gen-mode=eui64
method=auto

[proxy]
"""

UNITS = {
    "sshd.service": ("OpenSSH server daemon", "/usr/sbin/sshd -D", "multi-user.target", None),
    "crond.service": ("Command Scheduler", "/usr/sbin/crond -n", "multi-user.target", None),
    "NetworkManager.service": ("Network Manager", "/usr/sbin/NetworkManager --no-daemon", "multi-user.target", None),
    "firewalld.service": ("firewalld - dynamic firewall daemon", "/usr/sbin/firewalld --nofork --nopid", "multi-user.target", None),
    "chronyd.service": ("NTP client/server", "/usr/sbin/chronyd", "multi-user.target", None),
    "nfs-server.service": ("NFS server and services", "/usr/sbin/rpc.nfsd", "multi-user.target", "nfs-utils"),
    "rpcbind.service": ("RPC Bind", "/usr/bin/rpcbind -w -f", "multi-user.target", "nfs-utils"),
    "httpd.service": ("The Apache HTTP Server", "/usr/sbin/httpd -DFOREGROUND", "multi-user.target", "httpd"),
    "vsftpd.service": ("Vsftpd ftp daemon", "/usr/sbin/vsftpd /etc/vsftpd/vsftpd.conf", "multi-user.target", "vsftpd"),
}
DEFAULT_ENABLED = ["sshd.service", "crond.service", "NetworkManager.service", "firewalld.service", "chronyd.service"]

USR_BIN = ("bash sh ls cat cp mv rm mkdir rmdir touch echo pwd grep find head tail less more nano vi vim "
           "chmod chown chgrp id whoami groups date cal uname hostname free top vmstat ps df du lsblk "
           "nmcli ip ping ssh scp tar gzip wc sort uniq cut tee sed awk which man clear history alias "
           "dnf yum rpm systemctl journalctl stat ln file env sleep uptime w who last").split()
USR_SBIN = ("useradd userdel usermod groupadd groupdel fdisk partprobe pvcreate pvs pvdisplay vgextend "
            "vgs vgdisplay lvextend lvs lvdisplay resize2fs xfs_growfs mkfs.ext4 mkfs.xfs quotacheck quotaon quotaoff "
            "setquota edquota repquota iptables reboot shutdown poweroff blkid").split()
SUID_BINS = {"/usr/bin/passwd": 0o4755, "/usr/bin/su": 0o4755, "/usr/bin/sudo": 0o4111,
             "/usr/bin/mount": 0o4755, "/usr/bin/umount": 0o4755, "/usr/bin/chage": 0o4755,
             "/usr/bin/gpasswd": 0o4755, "/usr/bin/newgrp": 0o4755, "/usr/bin/crontab": 0o4755,
             "/usr/bin/pkexec": 0o4755, "/usr/bin/chfn": 0o4755, "/usr/bin/chsh": 0o4711,
             "/usr/sbin/unix_chkpwd": 0o4755, "/usr/sbin/pam_timestamp_check": 0o4755,
             "/usr/bin/fusermount3": 0o4755}
SGID_BINS = {"/usr/bin/write": 0o2755, "/usr/libexec/openssh/ssh-keysign": 0o2555}


def hash_password(pwd, salt=None):
    salt = salt or "".join(random.choice("abcdefghijklmnopqrstuvwxyzABCDEFGH0123456789./") for _ in range(16))
    return "$6$%s$%s" % (salt, hashlib.sha512((salt + pwd).encode()).hexdigest()[:86])


def check_password(pwd, hashed):
    if not hashed.startswith("$6$"):
        return False
    salt = hashed.split("$")[2]
    return hash_password(pwd, salt) == hashed


def parse_unit(content):
    """Fichier .service -> {section: {clé: [valeurs]}}"""
    sections = {}
    cur = None
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            cur = sections.setdefault(line[1:-1], {})
            continue
        if "=" in line and cur is not None:
            k, v = line.split("=", 1)
            cur.setdefault(k.strip(), []).append(v.strip())
    return sections


def parse_nmconnection(content):
    sections = {}
    cur = None
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            cur = sections.setdefault(line[1:-1], {})
            continue
        if "=" in line and cur is not None:
            k, v = line.split("=", 1)
            cur[k.strip()] = v.strip()
    return sections


def nm_ipv4_config(content):
    """Retourne la configuration IPv4 décrite par un fichier .nmconnection."""
    s = parse_nmconnection(content).get("ipv4", {})
    method = s.get("method", "auto")
    addresses = []
    gateway = s.get("gateway", "")
    for k in sorted(s.keys()):
        if k.startswith("address"):
            parts = s[k].split(",")
            addresses.append(parts[0].strip())
            if len(parts) > 1 and not gateway:
                gateway = parts[1].strip()
    dns = [d.strip() for d in s.get("dns", "").replace(",", ";").split(";") if d.strip()]
    return {"method": method, "addresses": addresses, "gateway": gateway, "dns": dns}


class Machine(object):
    def __init__(self, data=None):
        self.fixed_today = None
        if data:
            self.load(data)
        else:
            self.reset()

    # ------------------------------------------------------------ état
    def reset(self):
        self.fs = FS()
        self.packages = ["bash", "coreutils", "util-linux", "lvm2", "e2fsprogs", "xfsprogs", "quota",
                         "iptables-nft", "NetworkManager", "cronie", "systemd", "openssh-server",
                         "nano", "vim-minimal", "firewalld", "chrony", "dnf", "shadow-utils", "procps-ng"]
        self.mounts = {
            "/": {"dev": "/dev/mapper/almalinux-root", "fstype": "xfs", "opts": ["rw", "relatime"]},
            "/boot": {"dev": "/dev/sda1", "fstype": "xfs", "opts": ["rw", "relatime"]},
            "/home": {"dev": "/dev/mapper/almalinux-home", "fstype": "ext4", "opts": ["rw", "relatime"]},
        }
        self.fstab_mtime = 0.0
        self.disk = {"sda": {"sectors": 62914560, "id": "0x6b1f6a8c",
                             "parts": [{"n": 1, "start": 2048, "end": 2099199, "type": "83", "boot": True},
                                       {"n": 2, "start": 2099200, "end": 41943039, "type": "8e", "boot": False}],
                             "kernel": [1, 2]}}
        self.lvm = {"pvs": {"/dev/sda2": {"vg": "almalinux", "size": 19452}},
                    "vgs": ["almalinux"],
                    "lvs": {"almalinux/root": {"size": 12288, "fs": "xfs", "fs_size": 12288},
                            "almalinux/swap": {"size": 2048, "fs": "swap", "fs_size": 2048},
                            "almalinux/home": {"size": 5112, "fs": "ext4", "fs_size": 5112}}}
        self.net = {"active": {"method": "auto", "addresses": ["10.0.2.15/24"], "gateway": "10.0.2.2",
                               "dns": ["10.0.2.3"]},
                    "up": True, "mac": "00:0c:29:4a:7b:21"}
        self.iptables = self.empty_iptables()
        self.systemd = {"active": {}, "since": {}, "result": {}, "loaded": {}, "default": "graphical.target"}
        self.nfs = {"exported": []}
        self.quota = {}
        self.boot = {"emergency": False, "reason": "", "count": 0}
        self.cron_installed = {}
        self._build_fs()
        self._install_hooks()

    @staticmethod
    def empty_iptables():
        return {"policy": {"INPUT": "ACCEPT", "FORWARD": "ACCEPT", "OUTPUT": "ACCEPT"},
                "rules": {"INPUT": [], "FORWARD": [], "OUTPUT": []}}

    def to_dict(self):
        return {"fs": self.fs.root, "packages": self.packages, "mounts": self.mounts,
                "fstab_mtime": self.fstab_mtime, "disk": self.disk, "lvm": self.lvm, "net": self.net,
                "iptables": self.iptables, "systemd": self.systemd, "nfs": self.nfs, "quota": self.quota,
                "boot": self.boot, "fixed_today": self.fixed_today}

    def load(self, d):
        d = copy.deepcopy(d)
        self.fs = FS(d["fs"])
        for k in ("packages", "mounts", "fstab_mtime", "disk", "lvm", "net", "iptables", "systemd",
                  "nfs", "quota", "boot"):
            setattr(self, k, d[k])
        self.fixed_today = d.get("fixed_today")
        self._install_hooks()

    def clone(self):
        return Machine(self.to_dict())

    def _install_hooks(self):
        self.fs.readonly_hook = self._is_readonly
        self.fs.quota_hook = self._quota_hook

    # ------------------------------------------------------------ dates
    def today(self):
        if self.fixed_today:
            return datetime.date.fromisoformat(self.fixed_today)
        return datetime.date.today()

    def days_today(self):
        return (self.today() - EPOCH).days

    @staticmethod
    def days_to_date(days):
        return EPOCH + datetime.timedelta(days=int(days))

    # ------------------------------------------------------------ construction du FS
    def _f(self, path, content="", mode=0o644, uid=0, gid=0):
        d = path.rsplit("/", 1)[0] or "/"
        self.fs.mkdir(d, parents=True, mode=0o755)
        self.fs.write(path, content, mode=mode, uid=uid, gid=gid)
        n = self.fs.get(path)
        n["m"] = mode
        return n

    def _d(self, path, mode=0o755, uid=0, gid=0):
        if not self.fs.exists(path):
            self.fs.mkdir(path, parents=True, mode=mode)
        n = self.fs.get(path)
        n["m"] = mode
        n["u"] = uid
        n["g"] = gid
        return n

    def _build_fs(self):
        fs = self.fs
        for d, m in (("/usr/bin", 0o755), ("/usr/sbin", 0o755), ("/usr/lib/systemd/system", 0o755),
                     ("/usr/libexec/openssh", 0o755), ("/usr/share/doc", 0o755), ("/boot/grub2", 0o700),
                     ("/dev/mapper", 0o755), ("/dev/almalinux", 0o755), ("/etc/skel", 0o755),
                     ("/etc/NetworkManager/system-connections", 0o700), ("/etc/systemd/system", 0o755),
                     ("/etc/cron.d", 0o755), ("/etc/sysconfig", 0o755), ("/home", 0o755), ("/root", 0o550),
                     ("/tmp", 0o1777), ("/var/tmp", 0o1777), ("/var/log", 0o755), ("/var/spool/cron", 0o700),
                     ("/var/spool/mail", 0o775), ("/mnt", 0o755), ("/opt", 0o755), ("/srv", 0o755),
                     ("/media", 0o755), ("/run", 0o755), ("/proc", 0o555), ("/sys", 0o555),
                     ("/var/lib/nfs", 0o755), ("/usr/local/bin", 0o755)):
            self._d(d, m)
        fs.get("/")["m"] = 0o555
        fs.symlink("usr/bin", "/bin")
        fs.symlink("usr/sbin", "/sbin")
        fs.symlink("usr/lib", "/lib")
        for b in USR_BIN:
            self._f("/usr/bin/" + b, "#!binaire ELF simulé\n", 0o755)
        for b in USR_SBIN:
            self._f("/usr/sbin/" + b, "#!binaire ELF simulé\n", 0o755)
        for p, m in list(SUID_BINS.items()) + list(SGID_BINS.items()):
            self._f(p, "#!binaire ELF simulé\n", m)
        # /boot
        self._f("/boot/vmlinuz-6.12.0-55.el10.x86_64", "noyau\n", 0o755)
        self._f("/boot/initramfs-6.12.0-55.el10.x86_64.img", "initramfs\n", 0o600)
        self._f("/boot/grub2/grub.cfg", "# GRUB2\n", 0o600)
        self._f("/boot/config-6.12.0-55.el10.x86_64", "CONFIG_EXT4_FS=y\n", 0o644)
        # /dev
        for dev in ("sda", "sda1", "sda2", "sr0", "dm-0", "dm-1", "dm-2"):
            fs.root["k"]["dev"]["k"][dev] = new_node("b", 0o660, 0, 6)
        fs.root["k"]["dev"]["k"]["null"] = new_node("b", 0o666, 0, 0)
        for lv, dm in (("root", "dm-0"), ("swap", "dm-1"), ("home", "dm-2")):
            fs.symlink("../" + dm, "/dev/mapper/almalinux-" + lv)
            fs.symlink("../" + dm, "/dev/almalinux/" + lv)
        # /etc
        self._f("/etc/passwd", PASSWD, 0o644)
        self._f("/etc/group", GROUP, 0o644)
        shadow = []
        today = self.days_today()
        for line in PASSWD.strip().splitlines():
            name = line.split(":")[0]
            pw = "*" if name not in ("root", "etudiant") else hash_password("alma")
            if name in ("root", "etudiant"):
                shadow.append("%s:%s:%d:0:99999:7:::" % (name, pw, today - 30))
            else:
                shadow.append("%s:*:%d:::::" % (name, today - 30))
        self._f("/etc/shadow", "\n".join(shadow) + "\n", 0o000)
        gshadow = "\n".join("%s:!::%s" % (l.split(":")[0], l.split(":")[3]) for l in GROUP.strip().splitlines())
        self._f("/etc/gshadow", gshadow + "\n", 0o000)
        self._f("/etc/fstab", FSTAB, 0o644)
        self._f("/etc/hostname", HOSTNAME + "\n")
        self._f("/etc/hosts", "127.0.0.1   localhost localhost.localdomain\n::1         localhost localhost.localdomain\n")
        self._f("/etc/os-release", OS_RELEASE)
        self._f("/etc/almalinux-release", "AlmaLinux release 10.0 (Purple Lion)\n")
        self._f("/etc/resolv.conf", "# Generated by NetworkManager\nnameserver 10.0.2.3\n")
        self._f("/etc/exports", "")
        self._f("/etc/bashrc", "# /etc/bashrc\n# Fonctions et alias globaux\n")
        self._f("/etc/profile", "# /etc/profile\n")
        self._f("/etc/crontab", "SHELL=/bin/bash\nPATH=/sbin:/bin:/usr/sbin:/usr/bin\nMAILTO=root\n\n"
                "# Example of job definition:\n# .---------------- minute (0 - 59)\n"
                "# |  .------------- hour (0 - 23)\n# |  |  .---------- day of month (1 - 31)\n"
                "# |  |  |  .------- month (1 - 12) OR jan,feb,mar,apr ...\n"
                "# |  |  |  |  .---- day of week (0 - 6) (Sunday=0 or 7) OR sun,mon,tue,wed,thu,fri,sat\n"
                "# |  |  |  |  |\n# *  *  *  *  * user-name  command to be executed\n")
        self._f("/etc/login.defs", "PASS_MAX_DAYS\t99999\nPASS_MIN_DAYS\t0\nPASS_WARN_AGE\t7\nUID_MIN\t\t1000\nCREATE_HOME\tyes\n")
        self._f("/etc/default/useradd", "GROUP=100\nHOME=/home\nINACTIVE=-1\nEXPIRE=\nSHELL=/bin/bash\nSKEL=/etc/skel\nCREATE_MAIL_SPOOL=yes\n")
        self._f("/etc/skel/.bashrc", SKEL_BASHRC)
        self._f("/etc/skel/.bash_profile", SKEL_PROFILE)
        self._f("/etc/skel/.bash_logout", "# ~/.bash_logout\n")
        self._f("/etc/NetworkManager/system-connections/%s.nmconnection" % IFACE, NM_DEFAULT, 0o600)
        self._f("/etc/sudoers", "root\tALL=(ALL)\tALL\n%wheel\tALL=(ALL)\tALL\n", 0o440)
        # unités systemd
        for name, (desc, exe, wanted, pkg) in UNITS.items():
            if pkg is None:
                self._write_builtin_unit(name)
        for name in DEFAULT_ENABLED:
            wanted = UNITS[name][2]
            self._d("/etc/systemd/system/%s.wants" % wanted)
            fs.symlink("/usr/lib/systemd/system/" + name, "/etc/systemd/system/%s.wants/%s" % (wanted, name))
            self.systemd["active"][name] = "active"
            self.systemd["since"][name] = time.time() - 3600
        # /root
        self._f("/root/.bashrc", ROOT_BASHRC)
        self._f("/root/.bash_profile", SKEL_PROFILE)
        self._f("/root/.bash_logout", "# ~/.bash_logout\n")
        self._f("/root/anaconda-ks.cfg", "# Kickstart généré par anaconda\n", 0o600)
        # utilisateur existant
        self._d("/home/etudiant", 0o700, 1000, 1000)
        for f in (".bashrc", ".bash_profile", ".bash_logout"):
            self._f("/home/etudiant/" + f, self.fs.read("/etc/skel/" + f), 0o644, 1000, 1000)
        # /proc
        self._f("/proc/meminfo", "MemTotal:        3735472 kB\nMemFree:         2412200 kB\nMemAvailable:    3101324 kB\n", 0o444)
        self._f("/proc/cpuinfo", "processor\t: 0\nmodel name\t: Intel(R) Core(TM) i7 CPU @ 2.60GHz\ncpu cores\t: 2\n", 0o444)
        self._f("/proc/stat", "cpu  4705 0 3243 1373825 563 0 151 0 0 0\n", 0o444)
        self._f("/var/log/messages", "Dec  1 08:00:01 alma systemd[1]: Started Session 1 of User root.\n", 0o600)
        self._f("/var/log/secure", "", 0o600)

    def _write_builtin_unit(self, name):
        desc, exe, wanted, pkg = UNITS[name]
        content = "[Unit]\nDescription=%s\nAfter=network.target\n\n[Service]\nExecStart=%s\n\n[Install]\nWantedBy=%s\n" % (desc, exe, wanted)
        self._f("/usr/lib/systemd/system/" + name, content)

    # ------------------------------------------------------------ utilisateurs
    def _table(self, path, nfields):
        try:
            content = self.fs.read(path)
        except FSError:
            return []
        rows = []
        for line in content.splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split(":")
            parts += [""] * (nfields - len(parts))
            rows.append(parts)
        return rows

    def _save_table(self, path, rows):
        node = self.fs.get(path)
        self.fs.write(path, "\n".join(":".join(r) for r in rows) + "\n")
        if node is not None:
            pass

    def users(self):
        return [{"name": r[0], "uid": int(r[2] or 0), "gid": int(r[3] or 0), "gecos": r[4], "home": r[5],
                 "shell": r[6]} for r in self._table("/etc/passwd", 7)]

    def groups(self):
        return [{"name": r[0], "gid": int(r[2] or 0), "members": [m for m in r[3].split(",") if m]}
                for r in self._table("/etc/group", 4)]

    def shadow(self):
        return {r[0]: r for r in self._table("/etc/shadow", 9)}

    def save_shadow(self, sh):
        order = [u["name"] for u in self.users()]
        rows = [sh[n] for n in order if n in sh] + [r for n, r in sh.items() if n not in order]
        self._save_table("/etc/shadow", rows)

    def user(self, name):
        for u in self.users():
            if u["name"] == name:
                return u
        return None

    def user_by_uid(self, uid):
        for u in self.users():
            if u["uid"] == uid:
                return u
        return None

    def group(self, name):
        for g in self.groups():
            if g["name"] == name:
                return g
        return None

    def group_by_gid(self, gid):
        for g in self.groups():
            if g["gid"] == gid:
                return g
        return None

    def uname(self, uid):
        u = self.user_by_uid(uid)
        return u["name"] if u else str(uid)

    def gname(self, gid):
        g = self.group_by_gid(gid)
        return g["name"] if g else str(gid)

    def user_gids(self, name):
        u = self.user(name)
        if not u:
            return []
        gids = [u["gid"]]
        for g in self.groups():
            if name in g["members"] and g["gid"] not in gids:
                gids.append(g["gid"])
        return gids

    def cred(self, name):
        u = self.user(name)
        if u is None:
            return Cred(0, [0])
        return Cred(u["uid"], self.user_gids(name))

    def write_users(self, users):
        rows = [[u["name"], "x", str(u["uid"]), str(u["gid"]), u["gecos"], u["home"], u["shell"]] for u in users]
        self._save_table("/etc/passwd", rows)

    def write_groups(self, groups):
        rows = [[g["name"], "x", str(g["gid"]), ",".join(g["members"])] for g in groups]
        self._save_table("/etc/group", rows)
        gs = [[g["name"], "!", "", ",".join(g["members"])] for g in groups]
        self._save_table("/etc/gshadow", gs)

    def next_id(self, kind):
        used = [u["uid"] for u in self.users()] if kind == "uid" else [g["gid"] for g in self.groups()]
        n = 1000
        while n in used:
            n += 1
        return n

    # ------------------------------------------------------------ montages / quotas
    def mount_of(self, path):
        path = norm(path)
        best = "/"
        for mp in self.mounts:
            if path == mp or path.startswith(mp.rstrip("/") + "/"):
                if len(mp) > len(best):
                    best = mp
        return best

    def _is_readonly(self, path):
        mp = self.mount_of(path)
        info = self.mounts.get(mp)
        return bool(info and "ro" in info["opts"])

    def quota_usage(self, mp, uid):
        blocks = 0
        inodes = 0
        for p, n in self.fs.walk(mp):
            if self.mount_of(p) != mp:
                continue
            if n["u"] == uid:
                inodes += 1
                blocks += max(4, ((size_of(n) + 4095) // 4096) * 4) if n["t"] in ("f", "d") else 0
        return blocks, inodes

    def _quota_hook(self, path, uid, new_inode):
        if uid == 0:
            return
        mp = self.mount_of(path)
        q = self.quota.get(mp)
        if not q or not q.get("on"):
            return
        lim = q.get("limits", {}).get(str(uid))
        if not lim:
            return
        bs, bh, isoft, ih = lim
        blocks, inodes = self.quota_usage(mp, uid)
        if ih and inodes + 1 > ih:
            raise FSError("Disk quota exceeded")
        if bh and blocks + 4 > bh:
            raise FSError("Disk quota exceeded")

    # ------------------------------------------------------------ systemd
    def unit_path(self, name):
        for d in ("/etc/systemd/system/", "/usr/lib/systemd/system/"):
            if self.fs.isfile(d + name):
                return d + name
        return None

    def unit_enabled_targets(self, name):
        """Liste des cibles .wants où l'unité est activée."""
        res = []
        etc = self.fs.get("/etc/systemd/system")
        if not etc:
            return res
        for d, node in etc["k"].items():
            if d.endswith(".wants") and node["t"] == "d" and name in node["k"]:
                res.append(d[:-6])
        return res

    # ------------------------------------------------------------ disques
    @staticmethod
    def part_mb(p):
        return (p["end"] - p["start"] + 1) * 512 // (1024 * 1024)

    def part_by_dev(self, dev):
        dev = dev.replace("/dev/", "")
        for disk, d in self.disk.items():
            for p in d["parts"]:
                if dev == "%s%d" % (disk, p["n"]):
                    return disk, p
        return None, None

    def vg_size(self, vg):
        return sum(pv["size"] for pv in self.lvm["pvs"].values() if pv["vg"] == vg)

    def vg_free(self, vg):
        used = sum(lv["size"] for k, lv in self.lvm["lvs"].items() if k.split("/")[0] == vg)
        return self.vg_size(vg) - used

    def lv_key(self, arg):
        """/dev/almalinux/home, /dev/mapper/almalinux-home, almalinux/home -> 'almalinux/home'"""
        a = arg
        if a.startswith("/dev/mapper/"):
            a = a[len("/dev/mapper/"):]
            if "-" in a:
                vg, lv = a.split("-", 1)
                a = vg + "/" + lv
        elif a.startswith("/dev/"):
            a = a[5:]
        return a if a in self.lvm["lvs"] else None

    # ------------------------------------------------------------ réseau
    def nm_file(self):
        return "/etc/NetworkManager/system-connections/%s.nmconnection" % IFACE

    def nm_config(self):
        try:
            return nm_ipv4_config(self.fs.read(self.nm_file()))
        except FSError:
            return {"method": "auto", "addresses": [], "gateway": "", "dns": []}

    def apply_network(self):
        cfg = self.nm_config()
        if cfg["method"] == "auto":
            cfg = {"method": "auto", "addresses": ["10.0.2.15/24"], "gateway": "10.0.2.2", "dns": ["10.0.2.3"]}
        self.net["active"] = cfg
        self.net["up"] = True
        lines = ["# Generated by NetworkManager"] + ["nameserver " + d for d in cfg["dns"]]
        self.fs.write("/etc/resolv.conf", "\n".join(lines) + "\n")
