from ._aide import tape, vu, ok_si


def _cfg(m):
    return m.nm_config()


def _ex_ip(m, ex):
    c = _cfg(m)
    return ok_si(c["method"] == "manual" and "10.10.0.5/24" in c["addresses"],
                 "le profil doit être en ipv4.method manual avec ipv4.addresses 10.10.0.5/24 (trouvé : %s %s)" % (c["method"], c["addresses"]))


def _ex_gw_dns(m, ex):
    c = _cfg(m)
    if c["gateway"] != "10.10.0.254":
        return "passerelle attendue 10.10.0.254 (trouvé : %s)" % (c["gateway"] or "aucune")
    return ok_si(set(c["dns"]) == {"10.10.0.53", "1.1.1.1"}, "DNS attendus : 10.10.0.53 et 1.1.1.1 (trouvé : %s)" % c["dns"])


def _ex_up(m, ex):
    a = m.net["active"]
    return ok_si("10.10.0.5/24" in a.get("addresses", []), "la configuration n'est pas appliquée : nmcli con up ens160")


SETUP_IP = ["nmcli con mod ens160 ipv4.method manual ipv4.addresses 10.10.0.5/24"]

ETAPE = {
    "num": 9,
    "titre": "Réseau",
    "missions": [5],
    "lecon": [
        """LES 4 RÉGLAGES RÉSEAU (expliqués simplement)

  ADRESSE IP  192.168.0.1     l'adresse de la machine (comme un numéro de maison)
  MASQUE      /24             la taille du quartier : /24 = les 254 voisins 192.168.0.1 → .254
                              (oublier le /24 = /32 = la machine est seule au monde !)
  PASSERELLE  192.168.0.2     la « porte de sortie » vers les autres réseaux / Internet
  DNS         8.8.8.8         l'annuaire qui traduit google.com → une adresse IP

       [ ma machine 192.168.0.1/24 ] ──► passerelle 192.168.0.2 ──► Internet
                     │
                     └──► DNS : « google.com ? »  →  « 142.250.75.238 »

  NetworkManager garde un PROFIL par connexion, dans un fichier :
     /etc/NetworkManager/system-connections/ens160.nmconnection""",
        """NMCLI : MODIFIER PUIS APPLIQUER

  nmcli con show                         liste les connexions (le NOM : ens160)
  nmcli con mod ens160 \\
        ipv4.method manual \\              IP fixe (et non DHCP « auto »)
        ipv4.addresses 192.168.0.1/24 \\   adresse + masque
        ipv4.gateway 192.168.0.2 \\        passerelle
        ipv4.dns "192.168.0.1 8.8.8.8"     un ou plusieurs DNS (guillemets si plusieurs)
  nmcli con up ens160                    APPLIQUE (sans cette étape : seulement enregistré !)

  VÉRIFIER (preuves pour l'oral) :
    ip a                      l'adresse active        ip route   la passerelle (default via ...)
    cat /etc/resolv.conf      les DNS utilisés        nmcli con show ens160   tout le profil
    cat /etc/NetworkManager/system-connections/ens160.nmconnection   le fichier du profil""",
    ],
    "demo": [
        {"cmd": "nmcli con show", "avant": "Quel est le nom de la connexion ?", "apres": "ens160 : c'est ce nom qu'on donnera à nmcli con mod."},
        {"cmd": "ip a", "avant": "L'adresse actuelle (DHCP).", "apres": "inet 10.0.2.15/24 ... dynamic : adresse donnée par DHCP."},
        {"cmd": "cat /etc/NetworkManager/system-connections/ens160.nmconnection", "avant": "Le fichier du profil.", "apres": "method=auto = DHCP."},
        {"cmd": "cat /etc/resolv.conf", "avant": "Les DNS actuels.", "apres": ""},
    ],
    "exercices": [
        {"consigne": "Configure ens160 en IP fixe 10.10.0.5 avec un masque /24 (ne l'applique pas encore).",
         "indices": ["nmcli con mod ens160 ipv4.method ... ipv4.addresses ...", "nmcli con mod ens160 ipv4.method manual ipv4.addresses 10.10.0.5/24"],
         "solution": ["nmcli con mod ens160 ipv4.method manual ipv4.addresses 10.10.0.5/24"], "check": _ex_ip, "explication": ""},
        {"consigne": "Ajoute la passerelle 10.10.0.254 et les DNS 10.10.0.53 et 1.1.1.1.",
         "indices": ["ipv4.gateway et ipv4.dns", "nmcli con mod ens160 ipv4.gateway 10.10.0.254 ipv4.dns \"10.10.0.53 1.1.1.1\""],
         "setup": SETUP_IP, "solution": ["nmcli con mod ens160 ipv4.gateway 10.10.0.254 ipv4.dns \"10.10.0.53 1.1.1.1\""],
         "check": _ex_gw_dns, "explication": "Plusieurs DNS : entre guillemets, séparés par un espace."},
        {"consigne": "Applique la configuration puis prouve que l'adresse est active.",
         "indices": ["nmcli con up", "nmcli con up ens160 ; ip a"], "setup": SETUP_IP,
         "solution": ["nmcli con up ens160", "ip a"], "check": _ex_up, "explication": "con mod enregistre, con up applique."},
    ],
    "libre": {"missions": [5]},
    "quiz": [
        {"q": "Quelle commande applique une configuration modifiée avec nmcli con mod ?", "ok": [[r"nmcli\s+c\w*\s+up"]], "reponse": "nmcli con up ens160", "explication": ""},
        {"q": "Que se passe-t-il si on oublie /24 dans ipv4.addresses ?", "ok": [[r"/32|32|seul|masque"]], "reponse": "NetworkManager met /32 : la machine ne voit plus son réseau", "explication": ""},
        {"q": "À quoi sert un DNS ?", "ok": [[r"nom|traduit|r[ée]sou|annuaire"]], "reponse": "traduire un nom (google.com) en adresse IP", "explication": ""},
        {"q": "Quelle valeur de ipv4.method pour une IP fixe ?", "ok": [[r"manual"]], "reponse": "manual", "explication": "auto = DHCP"},
        {"q": "Quel fichier montre les DNS utilisés ?", "ok": [[r"resolv\.conf|resolv"]], "reponse": "/etc/resolv.conf", "explication": ""},
    ],
    "revoir": "nmcli con mod (method manual, addresses avec /24, gateway, dns) puis nmcli con up, et les preuves ip a / resolv.conf.",
}
