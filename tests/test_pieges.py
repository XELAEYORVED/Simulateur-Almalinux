"""Les pièges classiques doivent être reproduits (et détectés par la correction)."""
import random
import unittest

from helpers import new_shell, run
from sim.missions import MISSIONS, generate_params, run_solution

FDISK = ["n", "p", "3", "", "+1G", "t", "3", "8e", "w"]


class TestPieges(unittest.TestCase):
    def setUp(self):
        self.sh = new_shell()
        self.p = generate_params("GR1", random.Random(0), self.sh.m.today())

    def test_lvextend_sans_r(self):
        sh = self.sh
        before = run(sh, "df -h /home")
        run(sh, "fdisk /dev/sda", FDISK)
        run(sh, "partprobe")
        run(sh, "pvcreate /dev/sda3")
        run(sh, "vgextend almalinux /dev/sda3")
        out = run(sh, "lvextend -L +1G /dev/almalinux/home")
        self.assertIn("successfully resized", out)
        self.assertEqual(run(sh, "df -h /home"), before, "df -h ne doit PAS voir l'agrandissement sans -r")
        self.assertIn("6G", run(sh, "lsblk"))
        r = MISSIONS[10].check(sh.m, self.p, sh)
        self.assertEqual(r.status, "partiel")
        self.assertTrue(any("système de fichiers" in x for x in r.manquants()))
        self.assertTrue(any("-r" in h for h in sh.help_messages))
        run(sh, "resize2fs /dev/almalinux/home")
        self.assertNotEqual(run(sh, "df -h /home"), before)
        self.assertEqual(MISSIONS[10].check(sh.m, self.p, sh).status, "ok")

    def test_pvcreate_sans_partprobe(self):
        run(self.sh, "fdisk /dev/sda", FDISK)
        out = run(self.sh, "pvcreate /dev/sda3")
        self.assertIn("No device found", out)

    def test_alias_sans_source(self):
        sh = self.sh
        run(sh, "echo \"alias hello='cat /etc/fstab'\" >> ~/.bashrc")
        self.assertIn("command not found", run(sh, "hello"))
        r = MISSIONS[7].check(sh.m, self.p, sh)
        self.assertEqual(r.status, "partiel")
        run(sh, "source ~/.bashrc")
        self.assertIn("/etc/fstab", run(sh, "hello"))
        self.assertEqual(MISSIONS[7].check(sh.m, self.p, sh).status, "ok")

    def test_quotacheck_avant_remount(self):
        sh = self.sh
        run(sh, "sed -i 's|ext4    defaults|ext4    defaults,usrquota|' /etc/fstab")
        out = run(sh, "quotacheck -cum /home")
        self.assertIn("Cannot find filesystem", out)
        self.assertFalse(sh.m.fs.exists("/home/aquota.user"))
        run(sh, "mount -o remount /home")
        self.assertEqual(run(sh, "quotacheck -cum /home"), "")
        self.assertTrue(sh.m.fs.exists("/home/aquota.user"))

    def test_quota_bloque_vraiment(self):
        sh = self.sh
        run(sh, "useradd examuser")
        for c in ("sed -i 's|ext4    defaults|ext4    defaults,usrquota|' /etc/fstab", "mount -o remount /home",
                  "quotacheck -cum /home", "quotaon /home", "setquota -u examuser 0 0 0 10 /home"):
            run(sh, c)
        out = run(sh, "su - examuser -c 'touch f{1..20}'")
        self.assertIn("Disk quota exceeded", out)

    def test_confusion_E_M(self):
        sh = self.sh
        for u in ("user1", "user2", "examuser", "lastuser"):
            run(sh, "useradd %s" % u)
            run(sh, "passwd %s" % u, ["Exam2026!", "Exam2026!"])
        run(sh, "chage -M 1 lastuser")
        r = MISSIONS[1].check(sh.m, self.p, sh)
        self.assertEqual(r.status, "partiel")
        self.assertTrue(any("Confusion" in n for n in r.notes))

    def test_droits_autres_pas_a_zero(self):
        sh = self.sh
        run_solution(sh, MISSIONS[1], self.p)
        for c in ("mkdir /users", "groupadd eq", "gpasswd -M user1,user2 eq", "chgrp eq /users", "chmod 775 /users"):
            run(sh, c)
        r = MISSIONS[2].check(sh.m, self.p, sh)
        self.assertTrue(any("autres" in x for x in r.manquants()))

    def test_sticky_bit(self):
        sh = self.sh
        run(sh, "useradd a1")
        run(sh, "useradd a2")
        run(sh, "mkdir /exam")
        run(sh, "chmod 1777 /exam")
        self.assertIn("drwxrwxrwt", run(sh, "ls -ld /exam"))
        run(sh, "su - a1 -c 'touch /exam/fic'")
        out = run(sh, "su - a2 -c 'rm -f /exam/fic'")
        self.assertIn("Operation not permitted", out)
        self.assertTrue(sh.m.fs.exists("/exam/fic"))

    def test_fstab_casse_mode_urgence(self):
        sh = self.sh
        sh.no_reboot_confirm = True
        run(sh, "sed -i 's|ext4    defaults|ext4    defautls|' /etc/fstab")
        self.assertIn("option(s) inconnue(s)", run(sh, "mount -a"))
        out = run(sh, "reboot")
        self.assertIn("emergency mode", out)
        self.assertTrue(sh.m.boot["emergency"])
        self.assertIn("Read-only", run(sh, "touch /root/x"))
        run(sh, "mount -o remount,rw /")
        run(sh, "sed -i 's|defautls|defaults|' /etc/fstab")
        run(sh, "reboot")
        self.assertFalse(sh.m.boot["emergency"])

    def test_nfs_espace_avant_parenthese(self):
        sh = self.sh
        run(sh, "useradd user1")
        run(sh, "dnf install -y nfs-utils")
        run(sh, "mkdir /partage")
        run(sh, "echo '/partage toto (rw,all_squash,anonuid=1001,anongid=1001)' > /etc/exports")
        out = run(sh, "exportfs -ra")
        self.assertIn("No options for /partage toto", out)
        r = MISSIONS[6].check(sh.m, self.p, sh)
        self.assertTrue(any("TOUT LE MONDE" in x for x in r.manquants()))

    def test_exportfs_sans_paquet(self):
        self.assertIn("command not found", run(self.sh, "exportfs -v"))

    def test_service_reboot_iptables(self):
        sh = self.sh
        sh.no_reboot_confirm = True
        run_solution(sh, MISSIONS[11], self.p)
        run(sh, "iptables -F")
        run(sh, "iptables -P INPUT ACCEPT")
        run(sh, "reboot")
        self.assertIn("policy DROP", run(sh, "iptables -L -n"))
        self.assertIn("dpt:22", run(sh, "iptables -L -n"))

    def test_daemon_reload_oublie(self):
        sh = self.sh
        run_solution(sh, MISSIONS[11], self.p)
        run(sh, "sed -i 's|Description=.*|Description=modifie|' /etc/systemd/system/firewall.service")
        self.assertIn("daemon-reload", run(sh, "systemctl status firewall"))
        r = MISSIONS[11].check(sh.m, self.p, sh)
        self.assertEqual(r.status, "partiel")

    def test_cron_ligne_invalide_refusee(self):
        sh = self.sh
        sh.feed(["a 61 8-11 * * * free -m >> /tmp/mem", "wq", "r 1 */7 8-11 * * * free -m >> /tmp/mem", "wq"])
        sh.run_line("crontab -e")
        out = "".join(sh.out)
        self.assertIn("bad minute", out)
        self.assertIn("*/7", run(sh, "crontab -l"))

    def test_cron_8_12_signale(self):
        sh = self.sh
        d = sh.m.today()
        sh.feed(["a */7 8-12 %d %d * free -m >> /tmp/mem" % (d.day, d.month), "wq"])
        sh.run_line("crontab -e")
        r = MISSIONS[8].check(sh.m, self.p, sh)
        self.assertTrue(any("8-12" in x for x in r.manquants()))


class TestShell(unittest.TestCase):
    def test_pipes_redirections(self):
        sh = new_shell()
        self.assertEqual(run(sh, "echo a > /tmp/f; echo b >> /tmp/f; cat /tmp/f | wc -l").strip(), "2")
        self.assertEqual(run(sh, "ls /nexistepas 2>/dev/null"), "")
        self.assertIn("command not found", run(sh, "lss"))
        self.assertEqual(run(sh, "cat /etc/passwd | grep ^root | cut -d: -f7").strip(), "/bin/bash")
        self.assertEqual(run(sh, "head -3 /etc/passwd | tail -n 1").split(":")[0], "daemon")
        self.assertEqual(run(sh, "echo {1..3}").strip(), "1 2 3")
        self.assertIn("/usr/bin/passwd", run(sh, "find / -perm -4000 2>/dev/null"))

    def test_prompt_su(self):
        sh = new_shell()
        self.assertEqual(sh.prompt(), "[root@alma ~]# ")
        run(sh, "useradd user1")
        run(sh, "su - user1")
        self.assertEqual(sh.prompt(), "[user1@alma ~]$ ")
        self.assertIn("Permission denied", run(sh, "cat /etc/shadow"))
        run(sh, "exit")
        self.assertEqual(sh.prompt(), "[root@alma ~]# ")

    def test_boot_ro(self):
        sh = new_shell()
        run(sh, "mount -o remount,ro /boot")
        self.assertIn("Read-only file system", run(sh, "touch /boot/x"))

    def test_nmcli_fichier_mis_a_jour(self):
        sh = new_shell()
        run(sh, 'nmcli con mod ens160 ipv4.method manual ipv4.addresses 192.168.0.1/24 ipv4.gateway 192.168.0.2 ipv4.dns "192.168.0.2 8.8.8.8"')
        c = run(sh, "cat /etc/NetworkManager/system-connections/ens160.nmconnection")
        self.assertIn("address1=192.168.0.1/24", c)
        self.assertIn("method=manual", c)
        self.assertNotIn("192.168.0.1", run(sh, "ip a"))
        run(sh, "nmcli con up ens160")
        self.assertIn("192.168.0.1/24", run(sh, "ip a"))
        self.assertIn("8.8.8.8", run(sh, "cat /etc/resolv.conf"))


if __name__ == "__main__":
    unittest.main()
