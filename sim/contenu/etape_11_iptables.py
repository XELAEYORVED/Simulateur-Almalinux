from ._aide import tape, vu, contenu, ok_si


def _evaluate(m, port, proto="tcp"):
    from ..commands.systeme import evaluate
    return evaluate(m.iptables, {"proto": proto, "dport": port, "state": "NEW", "iface": "ens160", "src": "192.168.0.50"})


def _ex_script(m, ex):
    n = m.fs.get("/root/hello.sh")
    if not n:
        return "/root/hello.sh n'existe pas"
    if not contenu(m, "/root/hello.sh").startswith("#!/bin/bash"):
        return "la première ligne doit être #!/bin/bash"
    if not n["m"] & 0o100:
        return "le script n'est pas exécutable : chmod +x /root/hello.sh"
    return ok_si(tape(ex, r"(\./hello\.sh|/root/hello\.sh|bash\s+\S*hello\.sh)"), "lance le script : ./hello.sh")


def _ex_rules(m, ex):
    if m.iptables["policy"]["INPUT"] != "DROP":
        return "la politique INPUT doit être DROP (iptables -P INPUT DROP)"
    if _evaluate(m, 22) != "ACCEPT":
        return "le port 22 doit être accepté (iptables -A INPUT -p tcp --dport 22 -j ACCEPT)"
    return ok_si(_evaluate(m, 80) != "ACCEPT", "le port 80 ne doit pas être accepté")


def _ex_fw(m, ex):
    from ..shell import Shell
    n = m.fs.get("/root/fw.sh")
    if not n or not n["m"] & 0o100:
        return "/root/fw.sh doit exister et être exécutable"
    clone = m.clone()
    clone.iptables = clone.empty_iptables()
    sh = Shell(clone, write=lambda s: None, assist=False)
    sh.reset_sessions(quiet=True)
    sh.run_script("/root/fw.sh")
    from ..commands.systeme import evaluate
    res = {p: evaluate(clone.iptables, {"proto": "tcp", "dport": p, "state": "NEW", "iface": "ens160", "src": "1.2.3.4"}) for p in (22, 443, 80, 21)}
    est = evaluate(clone.iptables, {"proto": "tcp", "dport": 40000, "state": "ESTABLISHED", "iface": "ens160", "src": "1.2.3.4"})
    lo = evaluate(clone.iptables, {"proto": "tcp", "dport": 5432, "state": "NEW", "iface": "lo", "src": "127.0.0.1"})
    pb = []
    if res[22] != "ACCEPT" or res[443] != "ACCEPT":
        pb.append("22 et 443 doivent être acceptés")
    if res[80] == "ACCEPT" or res[21] == "ACCEPT":
        pb.append("80 et 21 doivent être bloqués (politique DROP)")
    if est != "ACCEPT":
        pb.append("les connexions ESTABLISHED,RELATED doivent être acceptées")
    if lo != "ACCEPT":
        pb.append("l'interface lo doit être acceptée (-i lo)")
    return True if not pb else "en exécutant fw.sh : " + " ; ".join(pb)


ETAPE = {
    "num": 11,
    "titre": "Scripts bash + iptables",
    "missions": [11],
    "lecon": [
        """UN SCRIPT BASH = UNE LISTE DE COMMANDES DANS UN FICHIER

  /root/firewall.sh
  ┌──────────────────────────────────┐
  │ #!/bin/bash                      │ ← 1re ligne (« shebang ») : quel interpréteur utiliser
  │ # commentaire                    │
  │ iptables -F                      │ ← commandes exécutées dans l'ordre, ligne par ligne
  │ iptables -P INPUT DROP           │
  └──────────────────────────────────┘
  chmod +x /root/firewall.sh   → le rend exécutable (sinon : Permission denied)
  ./firewall.sh  ou  /root/firewall.sh   → l'exécuter   (bash firewall.sh marche même sans +x)""",
        """IPTABLES : LE PARE-FEU NOYAU

  Les paquets entrants passent dans la chaîne INPUT, règle par règle, de HAUT en BAS.
  La 1re règle qui correspond décide. Si aucune ne correspond → la POLITIQUE (policy) de la chaîne.

   paquet ──► [règle 1] ──► [règle 2] ──► ... ──► politique (ACCEPT ou DROP)

  iptables -F                                     vide toutes les règles (Flush)
  iptables -P INPUT DROP                          politique : tout refuser par défaut
  iptables -A INPUT -i lo -j ACCEPT               accepter l'interface locale (loopback)
  iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
                                                  accepter les RÉPONSES aux connexions déjà ouvertes
  iptables -A INPUT -p tcp --dport 22 -j ACCEPT   accepter SSH  (-A = ajouter à la fin)
  iptables -A INPUT -p tcp --dport 21 -j ACCEPT   accepter FTP
  iptables -L -n                                  lister (-n = numéros, pas de noms)

  ⚠️ --dport exige -p tcp avant.   ⚠️ Chaînes en MAJUSCULES (INPUT).
  ⚠️ Les règles sont perdues au reboot → script + service systemd (étape 10) = mission 11.""",
    ],
    "demo": [
        {"cmd": "iptables -L -n", "avant": "Les règles actuelles.", "apres": "Aucune règle, politique ACCEPT : tout passe."},
        {"cmd": "iptables -A INPUT -p tcp --dport 22 -j ACCEPT", "avant": "On autorise SSH.", "apres": ""},
        {"cmd": "iptables -P INPUT DROP", "avant": "On refuse tout le reste par défaut.", "apres": ""},
        {"cmd": "iptables -L -n", "avant": "Résultat :", "apres": "policy DROP + une règle ACCEPT pour dpt:22."},
        {"cmd": "iptables -F", "avant": "On vide les règles (la politique reste DROP !).", "apres": ""},
        {"cmd": "iptables -P INPUT ACCEPT", "avant": "On remet la politique par défaut.", "apres": ""},
    ],
    "exercices": [
        {"consigne": "Écris le script /root/hello.sh qui affiche « Bonjour » (avec la ligne #!/bin/bash), rends-le exécutable et lance-le.",
         "indices": ["nano /root/hello.sh : a #!/bin/bash, a echo Bonjour, wq", "chmod +x /root/hello.sh ; ./hello.sh (depuis /root)"],
         "solution": [("nano /root/hello.sh", ["a #!/bin/bash", "a echo Bonjour", "wq"]), "chmod +x /root/hello.sh", "/root/hello.sh"],
         "check": _ex_script, "explication": "Sans chmod +x : Permission denied."},
        {"consigne": "Directement dans le terminal : vide les règles, autorise uniquement SSH (22/tcp) en entrée, tout le reste refusé.",
         "indices": ["iptables -F ; iptables -A INPUT -p tcp --dport 22 -j ACCEPT ; iptables -P ...", "iptables -P INPUT DROP"],
         "solution": ["iptables -F", "iptables -A INPUT -p tcp --dport 22 -j ACCEPT", "iptables -P INPUT DROP", "iptables -L -n"],
         "check": _ex_rules, "explication": "La politique DROP s'applique à tout ce qu'aucune règle n'a accepté."},
        {"consigne": "Écris le script exécutable /root/fw.sh qui : vide les règles, met INPUT en DROP, accepte lo, les connexions ESTABLISHED,RELATED, et les ports 22 et 443 (tcp).",
         "indices": ["Une règle iptables par ligne, après #!/bin/bash.", "-i lo -j ACCEPT ; -m state --state ESTABLISHED,RELATED -j ACCEPT ; -p tcp --dport 22 / 443 -j ACCEPT"],
         "solution": [("nano /root/fw.sh", ["a #!/bin/bash", "a iptables -F", "a iptables -P INPUT DROP", "a iptables -A INPUT -i lo -j ACCEPT",
                                            "a iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT",
                                            "a iptables -A INPUT -p tcp --dport 22 -j ACCEPT", "a iptables -A INPUT -p tcp --dport 443 -j ACCEPT", "wq"]),
                      "chmod +x /root/fw.sh"],
         "check": _ex_fw, "explication": "Le simulateur exécute ton script et teste des paquets sur différents ports."},
    ],
    "libre": {"missions": [11]},
    "quiz": [
        {"q": "Quelle doit être la première ligne d'un script bash ?", "ok": [[r"#!\s*/bin/bash|#!/usr/bin/env bash|shebang"]], "reponse": "#!/bin/bash", "explication": ""},
        {"q": "Quelle commande rend un script exécutable ?", "ok": [[r"chmod\s+(\+x|u\+x|7|a\+x)"]], "reponse": "chmod +x script.sh", "explication": ""},
        {"q": "Quelle commande met la politique par défaut de INPUT à « refuser » ?", "ok": [[r"iptables\s+-P\s+INPUT\s+DROP"]], "reponse": "iptables -P INPUT DROP", "explication": ""},
        {"q": "Pourquoi accepter ESTABLISHED,RELATED ?", "ok": [[r"r[ée]pons|[ée]tabli|d[ée]j[aà]|retour|ouvert"]],
         "reponse": "pour laisser entrer les réponses aux connexions déjà établies", "explication": "Sinon la machine ne reçoit plus les réponses à ses propres requêtes."},
        {"q": "Pourquoi les règles iptables doivent-elles être dans un script lancé par un service ?", "ok": [[r"reboot|red[ée]marr|perdu|d[ée]marrage|boot"]],
         "reponse": "elles sont perdues au redémarrage", "explication": ""},
    ],
    "revoir": "#!/bin/bash + chmod +x, l'ordre des règles iptables, -P INPUT DROP, -p tcp --dport N -j ACCEPT, lo et ESTABLISHED.",
}
