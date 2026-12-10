"""Moteur de calcul : figure + cotes -> nomenclature de la position (bon d'atelier).

Entrées : série (unico|presto), sens (int|ext), figure ("001".."012", suffixe "b" = symétrique),
          W, H (hors tout dormant), Hv (hauteur vantail), Wvs (vantail de service), Wvf (semi-fixe, 0 si 1 vantail)
Options : paumelles par vantail (3 par défaut, 2 possible), quincaillerie oui/non par référence.
"""
from __future__ import annotations

import json
from collections import defaultdict
from functools import lru_cache

from .observations import RACINE

VARS = ["W", "H", "Hv", "Wvs", "Wvf"]
REF_PAUMELLE = "907.662F.ND"


@lru_cache
def regles():
    return (json.loads((RACINE / "regles/gabarits.json").read_text()),
            json.loads((RACINE / "regles/joints.json").read_text()),
            json.loads((RACINE / "regles/boutons.json").read_text()))


def _lin(e, p):
    return sum(e["coefs"][v] * p[v] for v in VARS) + e["constante"]


def _bases(pieces_champ, p):
    vs = [(p["Wvs"], p["Hv"])] + ([(p["Wvf"], p["Hv"])] if p["Wvf"] else [])
    par = [x for x in pieces_champ if x["cat"] == "parclose"]
    vit = [x for x in pieces_champ if x["cat"] == "vitrage"]
    U = sum(2 * h + w for w, h in vs)
    P = sum(2 * (w + h) for w, h in vs)
    return {"somme_parcloses": sum(x["longueur"] for x in par),
            "largeur_vitrages": sum(x["largeur"] for x in vit),
            "U_vantaux": U, "perimetre_vantaux": P, "largeur_vantaux": sum(w for w, _ in vs),
            "2Hv_plus_Wv": 2 * p["Hv"] + sum(w for w, _ in vs),
            "perimetre_vantaux_plus_2Hv_plus_Wv": P + 2 * p["Hv"] + sum(w for w, _ in vs)}


def _boutons(table, longueurs):
    tot = 0
    for l in longueurs:
        n = table["minimum"]
        for pal in table["paliers"]:
            if l >= pal["a_partir_de"]:
                n = pal["boutons"]
        tot += n
    return tot


def calculer(serie, sens, figure, W, H, Hv, Wvs, Wvf=0.0, paumelles=3, sans=()):
    """Retourne {"champs": {id: [pièces]}, "alertes": [...]}"""
    gab, joints, tables_b = regles()
    g = gab[f"{serie}|{sens}|{figure}"]
    p = {"W": W, "H": H, "Hv": Hv, "Wvs": Wvs, "Wvf": Wvf}
    nb_vantaux = 2 if Wvf else 1
    champs = defaultdict(list)
    alertes = []
    vit = defaultdict(dict)
    differes = []
    for e in g["pieces"]:
        cid, cat = e["champ"], e["cat"]
        base = {k: e.get(k) for k in ("ref", "desc", "orientation", "n", "coupe", "mult", "statut", "type_champ")}
        if cat in ("profile", "parclose"):
            if "coefs" not in e:
                alertes.append(f"règle absente : {cid} {cat} {e['ref']}")
                continue
            champs[cid].append(dict(base, cat=cat, longueur=round(_lin(e, p), 1), qte=1,
                                    **({"delardage_mm": e["delardage_mm"]} if e.get("delardage_mm") else {})))
        elif cat in ("vitrage_l", "vitrage_h"):
            idx = len([k for k in vit[cid]])
            vit[cid].setdefault(e["champ"], {})
            vit[cid].setdefault("_l", []); vit[cid].setdefault("_h", [])
            vit[cid]["_l" if cat == "vitrage_l" else "_h"].append(round(_lin(e, p)))
        else:
            differes.append((e, base))
    for cid, d in vit.items():
        for l, h in zip(d.get("_l", []), d.get("_h", [])):
            champs[cid].append({"cat": "vitrage", "largeur": l, "hauteur": h, "qte": 1,
                                "surface": round(l * h / 1e6, 2), "mult": 1})
    for e, base in differes:
        cid, cat = e["champ"], e["cat"]
        if e["ref"] in sans:
            continue
        if cat == "joint":
            if e.get("modele"):
                m = joints[e["modele"]]
                b = _bases(champs[cid], p)[m["base"]]
                lg = m["facteur"] * b + m["par_vantail"] * nb_vantaux + m["constante"]
            elif "coefs" in e:
                lg = _lin(e, p)
            else:
                lg = e["valeurs"][0]
                alertes.append(f"joint {e['ref']} champ {cid} : longueur reprise de l'export (pas de règle)")
            champs[cid].append(dict(base, cat="joint", metres=round(lg / 1000, 2)))
        elif e.get("regle") == "douilles_vantail":
            larg = [p["Wvs"]] + ([p["Wvf"]] if p["Wvf"] else [])
            champs[cid].append(dict(base, cat=cat, qte=sum(3 if w >= e["seuil_mm"] else 2 for w in larg)))
        elif e.get("regle") == "boutons":
            lg = [x["longueur"] for x in champs[cid] if x["cat"] == "parclose"]
            champs[cid].append(dict(base, cat=cat, qte=_boutons(tables_b[serie], lg)))
        else:
            q = e["qte"]
            if e["ref"] == REF_PAUMELLE:
                q = q // 3 * paumelles
            champs[cid].append(dict(base, cat=cat, qte=q))
    return {"gabarit": f"{serie}|{sens}|{figure}", "params": p, "champs": dict(champs), "alertes": alertes}
