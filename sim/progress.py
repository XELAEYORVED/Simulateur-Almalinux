"""Sauvegarde de la progression et de la session en cours (JSON)."""
import datetime
import json
import os

BASE = os.environ.get("SIMULATEUR_DATA") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sauvegarde")


def _path(name):
    return os.path.join(BASE, name)


def _load(name, default):
    try:
        with open(_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(name, data):
    os.makedirs(BASE, exist_ok=True)
    tmp = _path(name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, _path(name))


class Progress(object):
    def __init__(self, data=None, persist=True):
        self.persist = persist
        self.data = data if data is not None else (_load("progression.json", {}) if persist else {})
        for k, v in (("roadmap", {}), ("debloque", False), ("roadmap_ok", False), ("examens", []), ("erreurs", []),
                     ("erreurs_par_etape", {}), ("oral", []), ("missions", {})):
            self.data.setdefault(k, v)

    def save(self):
        if self.persist:
            _save("progression.json", self.data)

    # ------------------------------------------------------------ roadmap
    def step(self, n):
        return self.data["roadmap"].get(str(n), {"valide": False, "score": 0, "tentatives": 0})

    def validated(self, n):
        return self.step(n).get("valide", False)

    def unlocked(self, n):
        return n == 0 or self.data["debloque"] or self.validated(n - 1)

    def record_step(self, n, score, ok):
        s = self.step(n)
        s["tentatives"] = s.get("tentatives", 0) + 1
        s["score"] = max(s.get("score", 0), score)
        s["valide"] = s.get("valide", False) or ok
        self.data["roadmap"][str(n)] = s
        if n == 13 and ok:
            self.data["roadmap_ok"] = True
        self.save()

    # ------------------------------------------------------------ erreurs
    def add_error(self, contexte, question, ta_reponse, bonne_reponse, explication="", etape=None):
        self.data["erreurs"].append({"date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "contexte": contexte,
                                     "question": question, "ta_reponse": ta_reponse, "bonne_reponse": bonne_reponse,
                                     "explication": explication, "etape": etape})
        if etape is not None:
            k = str(etape)
            self.data["erreurs_par_etape"][k] = self.data["erreurs_par_etape"].get(k, 0) + 1
        self.data["erreurs"] = self.data["erreurs"][-300:]
        self.save()

    def record_exam(self, entry):
        self.data["examens"].append(entry)
        self.save()

    def record_mission(self, num, score):
        h = self.data["missions"].setdefault(str(num), [])
        h.append(round(score, 2))
        self.save()


# ------------------------------------------------------------------ session
def save_session(data):
    _save("session.json", data)


def load_session():
    return _load("session.json", None)


def clear_session():
    try:
        os.remove(_path("session.json"))
    except OSError:
        pass
