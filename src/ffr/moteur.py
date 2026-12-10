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
    a_joint = {"533.751F.51", "533.752F.51", "533.753F.51", "032.800F.50", "032.803F.50", "032.805F.50"}
    return {"profils_a_joint": sum(x["longueur"] for x in pieces_champ if x["cat"] == "profile" and x["ref"] in a_joint),
            "somme_parcloses": sum(x["longueur"] for x in par),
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


# Traverse intermédiaire : profilé en T du dormant de la série (celui des impostes des gabarits LogiKal, orientation La)
PROFIL_TRAVERSE = {"unico": "533.752F.51", "presto": "032.803F.50"}
FACE_TRAVERSE = 50.0          # largeur vue du T 20/50
FACE_CADRE = 50.0             # largeur vue indicative des profilés de cadre (schéma d'élévation)
JEU_H = {"unico": 57.0, "presto": 50.0}   # hauteur vantail -> hauteur de la zone porte (gabarits)
MARGE_VITRAGE_MIN = 100.0     # hauteur mini d'un volume de vitrage scindé


def hauteur_champ(g, cid, p, serie):
    """Hauteur de la zone d'un champ vitré (mm), mesurée comme sur l'élévation : vantail, fixe latéral ou imposte."""
    pcs = [e for e in g["pieces"] if e["champ"] == cid]
    if not pcs:
        return None
    if pcs[0]["type_champ"] == "porte":
        return p["Hv"]
    vh = next((e for e in pcs if e["cat"] == "vitrage_h" and "coefs" in e), None)
    if vh and vh["coefs"]["H"]:
        return p["H"] - p["Hv"] - JEU_H[serie]       # imposte
    return p["Hv"] + JEU_H[serie]                    # fixe latéral (hauteur de la zone porte)


def geometrie_traverse(g, cid, p, serie):
    """(hauteur du champ, retrait du vitrage côté cadre, demi-jeu vitrage / axe de traverse) en mm, ou None."""
    Hc = hauteur_champ(g, cid, p, serie)
    vh = next((e for e in g["pieces"] if e["champ"] == cid and e["cat"] == "vitrage_h" and "coefs" in e), None)
    if not Hc or not vh:
        return None
    m = (Hc - round(_lin(vh, p))) / 2
    return Hc, m, max(5.0, m - (FACE_CADRE - FACE_TRAVERSE / 2))


def _appliquer_traverses(champs, traverses, g, p, serie, alertes):
    """Scinde le vitrage des champs portant une traverse horizontale intermédiaire.

    traverses : [{"champ": id, "cote": mm depuis le bas du champ (axe de la traverse)}].
    Par traverse et par vitrage du champ (chaque vantail d'un champ porte à 2 vantaux) : un profilé de traverse
    (longueur = clair de feuillure = longueur de la parclose horizontale), deux parcloses horizontales de plus ;
    les parcloses verticales et le vitrage sont recoupés par volume. Joints, boutons et douilles qui dépendent des
    parcloses / vitrages sont ensuite recalculés par les règles habituelles.
    """
    par = defaultdict(list)
    for t in traverses or ():
        par[str(t.get("champ"))].append(t.get("cote"))
    for cid, cotes in par.items():
        pcs = champs.get(cid)
        vits = [x for x in pcs or [] if x["cat"] == "vitrage"]
        Hc = hauteur_champ(g, cid, p, serie)
        if not vits or not Hc:
            alertes.append(f"traverse ignorée : champ {cid} sans remplissage")
            continue
        type_champ = next((x.get("type_champ") for x in pcs if x.get("type_champ")), None)
        h0 = vits[0]["hauteur"]
        m = (Hc - h0) / 2                                       # retrait du vitrage côté cadre
        jeu = max(5.0, m - (FACE_CADRE - FACE_TRAVERSE / 2))    # même prise en feuillure côté traverse
        lo, hi = m + jeu + MARGE_VITRAGE_MIN, Hc - m - jeu - MARGE_VITRAGE_MIN
        ok = []
        for c in cotes:
            c = Hc / 2 if c in (None, "") else float(c)
            if not lo <= c <= hi:
                alertes.append(f"traverse champ {cid} : cote {c:.0f} hors plage [{lo:.0f} ; {hi:.0f}] mm, ramenée")
                c = min(max(c, lo), hi)
            ok.append(c)
        ok.sort()
        bas, hauteurs = m, []
        for c in ok:
            hauteurs.append(round(c - jeu - bas))
            bas = c + jeu
        hauteurs.append(round(Hc - m - bas))
        neuf = []
        for x in pcs:
            if x["cat"] == "vitrage":
                for h in hauteurs:
                    neuf.append(dict(x, hauteur=h, surface=round(x["largeur"] * h / 1e6, 2), traverse=True))
            elif x["cat"] == "parclose" and x.get("orientation") in ("D", "G"):
                delta = x["longueur"] - h0
                for h in hauteurs:
                    neuf.append(dict(x, longueur=round(h + delta, 1), origine="traverse"))
            else:
                neuf.append(x)
        horiz = [x for x in pcs if x["cat"] == "parclose" and x.get("orientation") in ("B", "H")]
        for _ in ok:
            for x in horiz:
                neuf.append(dict(x, origine="traverse"))
            for x in horiz:
                if x.get("orientation") == "H":
                    neuf.append({"ref": PROFIL_TRAVERSE[serie], "desc": "traverse intermédiaire", "orientation": "T",
                                 "n": None, "coupe": [90, 90], "mult": x.get("mult", 1), "statut": "traverse",
                                 "type_champ": type_champ, "cat": "profile", "longueur": x["longueur"], "qte": 1,
                                 "origine": "traverse"})
        champs[cid] = neuf


def calculer(serie, sens, figure, W, H, Hv, Wvs, Wvf=0.0, paumelles=3, sans=(), traverses=()):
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
                alertes.append(f"pas de règle de calcul pour {e['ref']} ({cat}, champ {cid}) : pièce non chiffrée")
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
    if traverses:
        _appliquer_traverses(champs, traverses, g, p, serie, alertes)
    differes_douilles = []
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
        elif e.get("regle") == "douilles":
            differes_douilles.append((e, base))
        elif e.get("regle") == "boutons":
            lg = [x["longueur"] for x in champs[cid] if x["cat"] == "parclose"]
            champs[cid].append(dict(base, cat=cat, qte=_boutons(tables_b[serie], lg)))
        else:
            q = e["qte"]
            if e["ref"] == REF_PAUMELLE:
                q = q // 3 * paumelles
            champs[cid].append(dict(base, cat=cat, qte=q))
    # douilles d'écoulement : n = ceil((L - 160) / 500) + 1 par vitrage drainé, L = largeur vitrage - 40
    import math
    def n_douilles(larg):
        return max(1, math.ceil((larg - 40 - 160) / 500)) + 1
    types = {e["champ"]: e["type_champ"] for e in g["pieces"]}
    for e, base in differes_douilles:
        if e["portee"] == "vantaux":
            q = sum(n_douilles(x["largeur"]) for x in champs[e["champ"]] if x["cat"] == "vitrage")
        else:
            q = sum(n_douilles(x["largeur"]) * x.get("mult", 1) * (2 if "," in cid else 1)
                    for cid, pcs in champs.items() if types.get(cid) == "fixe"
                    for x in pcs if x["cat"] == "vitrage")
        champs[e["champ"]].append(dict(base, cat="accessoire", qte=q))
    return {"gabarit": f"{serie}|{sens}|{figure}", "params": p, "champs": dict(champs), "alertes": alertes}


# ---------------------------------------------------------------- contrôles
POIDS_VITRAGE_KG_M2 = 25.0   # provisoire, en attendant la liste des vitrages (≈ 10 mm de verre)


def _abaque(fh, fb):
    fig = json.loads((RACINE / "regles/figures.json").read_text())["contraintes"]["paumelles"]["abaque_kg"]
    FH, FB, C = fig["FH"], fig["FB"], fig["charges"]
    if not (FH[0] <= fh <= FH[-1] and FB[0] <= fb <= FB[-1]):
        if fh < FH[0] or fb < FB[0]:
            fh, fb = max(fh, FH[0]), max(fb, FB[0])   # plus petit que le tableau : valeur du coin, côté sécurité
        else:
            return None
    def interp(xs, x):
        for i in range(len(xs) - 1):
            if xs[i] <= x <= xs[i + 1]:
                return i, (x - xs[i]) / (xs[i + 1] - xs[i])
        return len(xs) - 2, 1.0
    i, ti = interp(FH, fh); j, tj = interp(FB, fb)
    c00, c01, c10, c11 = C[i][j], C[i][j + 1], C[i + 1][j], C[i + 1][j + 1]
    return (c00 * (1 - ti) * (1 - tj) + c01 * (1 - ti) * tj + c10 * ti * (1 - tj) + c11 * ti * tj)


def controles(res, paumelles=3, poids_vitrage_kg_m2=POIDS_VITRAGE_KG_M2):
    """Poids des vantaux / abaque paumelles, demi-périmètre des vitrages de fixes."""
    art = json.loads((RACINE / "data/articles.json").read_text())
    gab, _, _ = regles()
    types = {e["champ"]: e["type_champ"] for e in gab[res["gabarit"]]["pieces"]}
    p = res["params"]
    alertes = []
    for cid, pcs in res["champs"].items():
        if types.get(cid) == "porte":
            larg = [p["Wvs"]] + ([p["Wvf"]] if p["Wvf"] else [])
            kg = sum(x["longueur"] / 1000 * (art.get(x["ref"], {}).get("poids_kg_par_unite") or 0)
                     for x in pcs if x["cat"] in ("profile", "parclose"))
            kg += sum(x["largeur"] * x["hauteur"] / 1e6 * poids_vitrage_kg_m2 for x in pcs if x["cat"] == "vitrage")
            kg_vantail = kg / len(larg)
            for w in larg:
                lim = _abaque(p["Hv"], w)
                if lim is None:
                    alertes.append(f"vantail {w:.0f} x {p['Hv']:.0f} hors abaque paumelles (hauteur ≤ 3000, largeur ≤ 1400 mm)")
                elif kg_vantail > lim:
                    alertes.append(f"vantail ≈ {kg_vantail:.0f} kg > charge admissible {lim:.0f} kg (abaque paumelles 907.662)")
            if paumelles == 2:
                alertes.append("option 2 paumelles : charge admissible à confirmer (hypothèse retenue : abaque établi pour 2 paumelles)")
        if types.get(cid) == "fixe":
            for x in pcs:
                if x["cat"] == "vitrage" and x["largeur"] + x["hauteur"] > 5000:
                    alertes.append(f"fixe {cid} : demi-périmètre du vitrage (largeur + hauteur) {x['largeur'] + x['hauteur']:.0f} mm > 5000 mm")
    return alertes
