"""Base articles du configurateur, extraite de la Masterlist FR (prix 2026).

Sortie : data/articles.json — pour chaque référence utilisée par les règles :
désignation, prix, unité, colisage, longueur de barre, poids, statut, et conditionnements
de joints disponibles (rouleaux) pour l'optimisation du chiffrage.
"""
from __future__ import annotations

import json
import re

import openpyxl

from .observations import RACINE

MASTERLIST = RACINE / "sources/masterlist/Masterlist_FR_2026-12-04_designations_finales.xlsx"


def f(x):
    try:
        return float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return None


def lire_masterlist():
    ws = openpyxl.load_workbook(MASTERLIST, read_only=True, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    out = {}
    for r in rows[3:]:
        if not r[1]:
            continue
        ref = str(r[1]).strip()
        out[ref] = {"catalogue": str(r[0]).strip(), "ref": ref, "designation": r[3], "prix": f(r[4]),
                    "unite_prix": r[7], "colisage": f(r[5]), "type": r[6], "groupe_remise": r[8],
                    "longueur_barre_mm": f(r[9]) or None, "poids_kg_par_unite": f(r[23]),
                    "statut": r[27], "materiau": r[29]}
    return out


def refs_utilisees():
    gab = json.loads((RACINE / "regles/gabarits.json").read_text())
    return sorted({l["ref"] for g in gab.values() for l in g["pieces"] if l.get("ref")})


def construire():
    ml = lire_masterlist()
    articles, manquants = {}, []
    for ref in refs_utilisees():
        a = ml.get(ref)
        if not a:
            manquants.append(ref)
            continue
        a = dict(a)
        if a["type"] == "Joint":
            racine = ref.split("F.")[0].replace(".", "")
            variantes = [{"ref": k, "metres": v["colisage"], "prix_m": v["prix"], "designation": v["designation"]}
                         for k, v in ml.items() if re.fullmatch(rf"{racine}_\d+", k)]
            a["rouleaux"] = sorted([{"ref": ref, "metres": a["colisage"], "prix_m": a["prix"]}] + variantes,
                                   key=lambda x: -x["metres"])
        articles[ref] = a
    return articles, manquants


if __name__ == "__main__":
    a, m = construire()
    (RACINE / "data/articles.json").write_text(json.dumps(a, ensure_ascii=False, indent=1))
    print(len(a), "articles ; absents de la Masterlist :", m)
    for k, v in a.items():
        print(k, v["designation"], v["prix"], v["unite_prix"], v["colisage"], v["longueur_barre_mm"], v["poids_kg_par_unite"], v["statut"], v.get("rouleaux", ""))
