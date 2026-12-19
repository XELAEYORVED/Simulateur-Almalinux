from ._aide import tape, vu, ok_si

FDISK = ["n", "p", "3", "", "+1G", "t", "3", "8e", "w"]


def _part(m, ex):
    p = [x for x in m.disk["sda"]["parts"] if x["n"] == 3]
    if not p:
        return "pas de partition sda3 (fdisk /dev/sda puis n...)"
    if p[0]["type"] != "8e":
        return "sda3 existe mais n'est pas de type Linux LVM (fdisk → t → 3 → 8e)"
    return ok_si(3 in m.disk["sda"]["kernel"], "le noyau ne voit pas sda3 : partprobe")


def _pv(m, ex):
    pv = m.lvm["pvs"].get("/dev/sda3")
    if not pv:
        return "/dev/sda3 n'est pas un PV (pvcreate /dev/sda3)"
    return ok_si(pv["vg"] == "almalinux", "le PV n'est pas dans le VG almalinux (vgextend almalinux /dev/sda3)")


def _lv(m, ex):
    lv = m.lvm["lvs"]["almalinux/home"]
    if lv["size"] < 5112 + 1020:
        return "le LV home n'a pas grossi (lvextend -L +1G /dev/almalinux/home)"
    return ok_si(lv["fs_size"] == lv["size"], "le LV a grossi mais PAS le système de fichiers : resize2fs /dev/almalinux/home (ou lvextend -r)")


ETAPE = {
    "num": 8,
    "titre": "Disques et LVM",
    "missions": [10],
    "lecon": [
        """LVM : DES DISQUES EN « LEGO »

   Disque /dev/sda (30 Go)
   ├── sda1  1 Go   → /boot (partition classique)
   ├── sda2  19 Go  ─┐
   └── sda3  1 Go   ─┤  PV = Physical Volume (une partition « donnée » à LVM)   pvcreate
                     ▼
              ┌─────────────────────┐
              │ VG almalinux        │  VG = Volume Group (le réservoir d'espace)   vgextend
              └─────────────────────┘
                 │       │       │
               root    swap    home      LV = Logical Volume (les « partitions » LVM)   lvextend
                 /     [SWAP]  /home     + un système de fichiers dessus (xfs / ext4)

  Agrandir /home = ajouter une partition au réservoir puis donner l'espace au LV home.""",
        """LA RECETTE (mission 10) — dans cet ordre

  lsblk                            voir disques, partitions, LV
  fdisk /dev/sda                   créer la partition (sur le DISQUE, pas sur sda2 !)
      n → p → 3 → Entrée → +1G → t → 3 → 8e → w
      (nouvelle, primaire, n°3, 1er secteur par défaut, taille +1G, type, partition 3, LVM, écrire)
  partprobe                        le noyau relit la table (sinon « device not found »)
  pvcreate /dev/sda3               la partition devient un PV
  vgextend almalinux /dev/sda3     le PV rejoint le VG (vgs : VFree augmente)
  lvextend -r -L +1G /dev/almalinux/home
           │   └── +1G = ajouter 1 Go (sans + : taille TOTALE de 1 Go → erreur)
           └── -r = resize : agrandit AUSSI le système de fichiers
  df -h /home                      PREUVE : la taille a augmenté

  ⚠️ Sans -r : lvs montre le LV agrandi, mais df -h ne change pas ! Rattrapage :
     resize2fs /dev/almalinux/home (ext4)   ou   xfs_growfs /point_de_montage (xfs)""",
    ],
    "demo": [
        {"cmd": "lsblk", "avant": "La structure actuelle du disque.", "apres": "sda fait 30G mais sda1+sda2 = 20G : il reste 10G libres."},
        {"cmd": "vgs", "avant": "Le réservoir almalinux.", "apres": "VFree presque 0 : il faut lui ajouter de l'espace."},
        {"cmd": "df -h /home", "avant": "La taille visible de /home.", "apres": "Retiens ce chiffre pour comparer à la fin."},
        {"cmd": "fdisk -l /dev/sda", "avant": "La table des partitions.", "apres": "Les partitions 1 et 2 ; Id 8e = Linux LVM."},
    ],
    "exercices": [
        {"consigne": "Crée une partition sda3 de 1 Go de type Linux LVM sur /dev/sda, et fais-la reconnaître par le noyau.",
         "indices": ["fdisk /dev/sda puis : n, p, 3, Entrée, +1G, t, 3, 8e, w", "Après fdisk : partprobe"],
         "solution": [("fdisk /dev/sda", FDISK), "partprobe"], "check": _part, "explication": "Sans partprobe, lsblk ne montre pas sda3."},
        {"consigne": "Transforme /dev/sda3 en volume physique et ajoute-le au VG almalinux.",
         "indices": ["pvcreate puis vgextend.", "pvcreate /dev/sda3 ; vgextend almalinux /dev/sda3"],
         "setup": [("fdisk /dev/sda", FDISK), "partprobe"], "solution": ["pvcreate /dev/sda3", "vgextend almalinux /dev/sda3"],
         "check": _pv, "explication": "vgs affiche maintenant 2 PV et ~1 Go libre."},
        {"consigne": "Ajoute 1 Go au LV home SANS l'option -r, regarde df -h, puis répare pour que df -h voie l'espace.",
         "indices": ["lvextend -L +1G /dev/almalinux/home ; df -h /home → rien n'a changé !", "/home est en ext4 : resize2fs /dev/almalinux/home"],
         "setup": [("fdisk /dev/sda", FDISK), "partprobe", "pvcreate /dev/sda3", "vgextend almalinux /dev/sda3"],
         "solution": ["lvextend -L +1G /dev/almalinux/home", "df -h /home", "resize2fs /dev/almalinux/home", "df -h /home"],
         "check": _lv, "explication": "C'est le piège classique : le contenant grossit, pas le contenu. -r fait les deux."},
    ],
    "libre": {"missions": [10]},
    "quiz": [
        {"q": "Que signifient PV, VG et LV ?", "ok": [[r"physi"], [r"group"], [r"logi"]], "reponse": "Physical Volume, Volume Group, Logical Volume", "explication": ""},
        {"q": "Pourquoi l'option -r dans lvextend ?", "ok": [[r"syst[eè]me de fichier|filesystem|fs|resize2fs|df"]],
         "reponse": "pour agrandir aussi le système de fichiers (sinon df -h ne voit rien)", "explication": ""},
        {"q": "Quel code de type de partition pour LVM dans fdisk ?", "ok": [[r"\b8e\b"]], "reponse": "8e", "explication": ""},
        {"q": "Quelle commande après fdisk pour que le noyau voie la partition ?", "ok": [[r"partprobe|partx"]], "reponse": "partprobe", "explication": ""},
        {"q": "Comment prouves-tu que /home a grandi ?", "ok": [[r"\bdf\b|lsblk|lvs"]], "reponse": "df -h /home", "explication": ""},
    ],
    "revoir": "la chaîne fdisk → partprobe → pvcreate → vgextend → lvextend -r, et le piège df -h sans -r.",
}
