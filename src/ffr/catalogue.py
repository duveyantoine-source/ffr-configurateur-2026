"""Données de référence : figures, séries, bibliothèque de positions, articles, packs, vitrages."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .observations import RACINE


def _json(chemin):
    return json.loads((RACINE / chemin).read_text(encoding="utf-8"))


@lru_cache
def figures():
    return _json("regles/figures.json")


@lru_cache
def gabarits():
    return _json("regles/gabarits.json")


@lru_cache
def articles():
    return _json("data/articles.json")


@lru_cache
def _index_sections():
    chemin = RACINE / "web/assets/profils/index.json"
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}


def image_section(ref: str | None):
    """Image PNG de la section du profilé (web/assets/profils, rendue depuis les DXF LogiKal) ou None."""
    if not ref:
        return None
    idx = _index_sections()
    nom = idx.get(ref) or idx.get(article(ref).get("ref") or "")
    if not nom:
        d = re.sub(r"\D", "", str(ref))[:6]
        nom = next((v for k, v in idx.items() if re.sub(r"\D", "", k)[:6] == d), None) if len(d) == 6 else None
    chemin = RACINE / "web/assets/profils" / nom if nom else None
    return chemin if chemin and chemin.exists() else None


@lru_cache
def packs():
    return _json("data/packs_quincaillerie.json")


@lru_cache
def vitrages():
    return _json("data/vitrages.json")


def _cle(ref: str) -> str:
    return re.sub(r"[^0-9A-Z]", "", str(ref).upper().replace("F.ND", "").replace("FND", "FND"))


@lru_cache
def _index_articles():
    idx = {}
    for k, v in articles().items():
        idx.setdefault(k, v)
        idx.setdefault(_cle(k), v)
        digits = re.sub(r"\D", "", k)
        if len(digits) == 6 and not k.startswith("FFR"):
            idx.setdefault(digits, v)
    return idx


def article(ref: str | None) -> dict:
    """Article par référence (tolère 907662 / 907.662F.ND)."""
    if not ref:
        return {}
    idx = _index_articles()
    if ref in idx:
        return idx[ref]
    if _cle(ref) in idx:
        return idx[_cle(ref)]
    d = re.sub(r"\D", "", ref)
    return idx.get(d[:6], {}) if len(d) >= 6 and not str(ref).upper().startswith("FFR") else {}


def ref_affichee(ref: str) -> str:
    """Référence canonique pour l'affichage et le lien Docu Portal (907662 -> 907.662F.ND si connue)."""
    a = article(ref)
    r = a.get("ref") or ref
    return r


# ------------------------------------------------------------------ séries / figures
SERIES = ("unico", "presto")
SENS = {"int": "Ouverture intérieure", "ext": "Ouverture extérieure"}
# jeu entre zone porte et vantaux (dormant), issu des liens des gabarits
JEU = {"unico": {"w": 90.0, "h": 57.0}, "presto": {"w": 80.0, "h": 50.0}}


def din_defaut(figure: str) -> str:
    return "D" if figure.endswith("b") else "G"


def info_figure(figure: str) -> dict:
    f = figures()["figures"][figure]
    base = figure.rstrip("b")
    sym = figure.endswith("b")
    n_fixes_lat = 2 if base in ("005", "006", "011", "012") else (1 if base in ("003", "004", "009", "010") else 0)
    impostes = base in ("002", "004", "006", "008", "010", "012")
    return {"code": figure, "libelle": f["libelle"], "nb_vantaux": f["nb_vantaux"],
            "fixes_lateraux": n_fixes_lat, "impostes": impostes,
            "fixe_cote": ("gauche" if sym else "droite") if n_fixes_lat == 1 else None}


def bibliotheque():
    """Positions types : une entrée par gabarit, cotes standard de l'export LogiKal."""
    out = []
    for k, g in gabarits().items():
        p = g["positions"][0]["params"]
        f = info_figure(g["figure"])
        out.append({"id": k, "serie": g["serie"], "sens": g["sens"], "figure": g["figure"],
                    "libelle": f["libelle"], "nb_vantaux": f["nb_vantaux"],
                    "W": p["W"], "H": p["H"], "Hv": p["Hv"], "Wvs": p["Wvs"], "Wvf": p["Wvf"],
                    "liens": g.get("liens", {})})
    ordre = {"unico": 0, "presto": 1}
    out.sort(key=lambda x: (ordre[x["serie"]], x["sens"], x["figure"]))
    return out


def packs_compatibles(serie: str, nb_vantaux: int, classement: str | None = None,
                      antipanique: bool | None = None, verrouillage: str | None = None,
                      controle_acces: str | None = None):
    out = []
    for p in packs():
        c = p["criteres"]
        if serie.capitalize() not in c.get("Série", []):
            continue
        if classement and classement not in c.get("Classement", []):
            continue
        if antipanique is not None:
            sorties = c.get("Type de sortie", [])
            ok = (any(not s.startswith("Sans") for s in sorties) if antipanique
                  else any(s.startswith("Sans") for s in sorties))
            if not ok:
                continue
        if verrouillage and verrouillage not in c.get("Type de verrouillage", []):
            continue
        if controle_acces and controle_acces not in c.get("Contrôle d'acces", []):
            continue
        if nb_vantaux == 2 and not p.get("vantail_secondaire"):
            continue
        out.append({"id": p["id"], "titre": p["titre"], "criteres": c, "descriptif": p.get("descriptif", [])})
    return out


def pack(pid: str):
    for p in packs():
        if p["id"] == pid:
            return p
    return None


def parclosage():
    return _json("data/parclosage.json")


def solutions_parclosage(serie: str, epaisseur: float, matiere: str | None = None) -> list[dict]:
    """Combinaisons parclose + joint extérieur + joint intérieur donnant l'épaisseur de verre demandée
    (tableaux Forster de vitrage à sec, data/parclosage.json), de la plus conseillée à la moins conseillée."""
    t = parclosage()
    st = t[serie]
    matiere = matiere or t["matiere_defaut"]
    ep = float(epaisseur)
    pref = st["preference"]
    out = []
    for pc in st["parcloses"]:
        ref = pc.get(matiere)
        if not ref:
            continue
        for jext, ys in pc["y"].items():
            for col, y in zip(st["colonnes_int"], ys):
                if y is None or abs(float(y) - ep) > 0.5:
                    continue
                out.append({"parclose": ref, "matiere": matiere, "b": pc["b"], "joint_ext": jext,
                            "a1": st["joints_ext"][jext], "joint_int": col["ref"], "a2": col["a2"], "y": y,
                            "ecart": round(ep - float(y), 2),
                            "pont_feuillure": (pc.get("pont_feuillure") or {}).get("defaut"),
                            "trusquinage_mm": pc["trusquinage_mm"],
                            "variantes": pc.get("acier_variantes", []) if matiere == "acier" else [],
                            "statut": pc["alu_statut"] if matiere == "alu" else "tableau Forster"})
    out.sort(key=lambda o: (abs(o["ecart"]), o["joint_ext"] != pref["joint_ext"], o["joint_int"] != pref["joint_int"],
                            -o["b"], -o["a2"]))
    vus, uniques = set(), []
    for o in out:
        k = (o["parclose"], o["joint_ext"], o["joint_int"])
        if k not in vus:
            vus.add(k)
            uniques.append(o)
    return uniques


def plage_parclosage(serie: str) -> tuple[int, int]:
    ys = [y for pc in parclosage()[serie]["parcloses"] for v in pc["y"].values() for y in v if y is not None]
    return min(ys), max(ys)


def options_vitrage(serie: str):
    v = vitrages()[serie]
    t = parclosage()
    lo, hi = plage_parclosage(serie)
    st = t[serie]
    refs = lambda m: sorted({pc[m] for pc in st["parcloses"] if pc.get(m)} | {r for pc in st["parcloses"] for r in (pc.get("acier_variantes") or []) if m == "acier"})
    return {"defaut": v["defaut"], "epaisseurs": list(range(lo, hi + 1)),
            "lignes": v["lignes"], "roles": v["roles"],
            "matieres": t["matieres"], "matiere_defaut": t["matiere_defaut"],
            "alternatives": {"parclose": sorted(set(refs("alu") + refs("acier") + refs("inox"))),
                             "parclose_par_matiere": {m: refs(m) for m in t["matieres"]},
                             "joint_int": sorted({c["ref"] for c in st["colonnes_int"]}),
                             "joint_ext": sorted(st["joints_ext"])}}
