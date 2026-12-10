"""Transforme les positions LogiKal extraites en observations par gabarit et par emplacement de pièce.

Gabarit (template) = (série, sens, figure)  ex. ("unico", "int", "004b")
Paramètres d'une position :
  W, H   : largeur / hauteur hors tout du châssis
  Hv     : hauteur du vantail
  Wv     : largeur totale des vantaux (1 ou 2)
  Wvs    : largeur du vantail de service (le plus large ; 1 vantail : = Wv)
  Wvf    : largeur du vantail semi-fixe (le plus étroit ; 1 vantail : 0)
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SOURCES = {
    "unico": ["bons_unico.json", "bons_unico_avec_cote_spé.json"],
    "presto": ["bons_presto.json", "bons_presto_avec_cote_spé.json", "bons_presto_int_spé.json"],
}
RE_NOM = re.compile(r"^(Int|Ext) (\d{3}b?)")
NORMALISATION = {"985.301F.ND": "975.301F.ND"}  # joint de battue omnia (décision 10/12/2026)


def gabarit(serie: str, nom: str) -> tuple[str, str, str]:
    m = RE_NOM.match(nom)
    if not m:
        raise ValueError(nom)
    return serie, m.group(1).lower(), m.group(2)


def parametres(pos: dict) -> dict:
    vantaux = [v for c in pos["champs"] if c["type"] == "porte" for v in c["vantaux"]]
    larg = sorted((v["largeur"] for v in vantaux), reverse=True)
    # LogiKal arrondit la taille de vantail affichée (1002,5 -> 1 003) : on prend la longueur
    # exacte de la traverse haute du vantail quand elle existe
    hauts = sorted((p["longueur"] for c in pos["champs"] if c["type"] == "porte" for p in c["pieces"]
                    if p["cat"] == "profile" and p.get("orientation") == "H"
                    for _ in range(p["qte"])), reverse=True)
    if len(hauts) == len(larg) and all(abs(a - b) <= 1 for a, b in zip(hauts, larg)):
        larg = hauts
    return {
        "W": pos["largeur"], "H": pos["hauteur"],
        "Hv": vantaux[0]["hauteur"],
        "Wv": sum(larg),
        "Wvs": larg[0],
        "Wvf": larg[1] if len(larg) > 1 else 0.0,
        "nb_vantaux": len(larg),
    }


def emplacements(pos: dict) -> list[tuple[tuple, dict]]:
    """Liste (clé d'emplacement, pièce normalisée) pour une position."""
    sortie = []
    for ch in pos["champs"]:
        cid, ctype = ch["id"], ch["type"]
        groupes = defaultdict(list)
        for p in ch["pieces"]:
            if p.get("ref") in NORMALISATION:
                p = dict(p, ref=NORMALISATION[p["ref"]])
            cat = p["cat"]
            if cat in ("profile", "parclose"):
                for _ in range(p["qte"]):
                    if p.get("n") is not None:
                        k = (cat, p["ref"], p["orientation"], p["n"])
                    else:
                        k = (cat, p["ref"], p["orientation"])
                    groupes[k].append(p)
            elif cat == "vitrage":
                for _ in range(p["qte"]):
                    groupes[("vitrage",)].append(p)
            elif cat == "joint":
                groupes[("joint", p["ref"])].append(p)
            else:
                groupes[(cat, p["ref"])].append(p)
        for k, items in groupes.items():
            if k[0] in ("profile", "parclose"):
                items = sorted(items, key=lambda x: x["longueur"])
                for i, it in enumerate(items):
                    sortie.append(((cid, ctype) + k + (i,), dict(it, valeur=it["longueur"])))
            elif k[0] == "vitrage":
                items = sorted(items, key=lambda x: (x["largeur"], x["hauteur"]))
                for i, it in enumerate(items):
                    sortie.append(((cid, ctype, "vitrage_l", i), dict(it, valeur=it["largeur"])))
                    sortie.append(((cid, ctype, "vitrage_h", i), dict(it, valeur=it["hauteur"])))
            elif k[0] == "joint":
                tot = sum(it["metres"] for it in items)
                sortie.append(((cid, ctype) + k, dict(items[0], valeur=round(tot * 1000, 1))))
            else:
                tot = sum(it["qte"] for it in items)
                sortie.append(((cid, ctype) + k, dict(items[0], valeur=tot)))
    return sortie


def charger() -> dict:
    """{gabarit: [ {nom, params, slots: {clé: pièce}} ]}"""
    res = defaultdict(list)
    for serie, fichiers in SOURCES.items():
        for f in fichiers:
            for pos in json.loads((RACINE / "data/extrait" / f).read_text()):
                g = gabarit(serie, pos["nom"])
                res[g].append({"nom": pos["nom"], "source": f, "params": parametres(pos),
                               "position": pos, "slots": dict(emplacements(pos))})
    return res


if __name__ == "__main__":
    d = charger()
    for g, lst in sorted(d.items()):
        print(g, [(x["nom"], x["params"]["W"], x["params"]["H"], x["params"]["Wvs"], x["params"]["Hv"]) for x in lst])
