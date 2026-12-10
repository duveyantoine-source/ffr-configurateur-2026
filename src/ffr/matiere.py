"""Besoin matière de l'affaire (cumul multi-châssis, conditionnements, prix) et coût de revient des positions."""
from __future__ import annotations

import math
from collections import defaultdict

from . import catalogue as cat
from .config import config, lien_docuportal
from .position import lignes


SANS_GROUPE = "sans groupe"


def groupe_remise(ref) -> str:
    """Groupe de remise de l'article (P02, P13...) ; « sans groupe » si inconnu."""
    return (cat.article(ref).get("groupe_remise") or "").strip() or SANS_GROUPE


def facteur_remise(ref, couts) -> float:
    """Prix net = prix tarif x facteur : remise matière globale puis remise du groupe de l'article."""
    glob = float(couts.get("remise_matiere_pct") or 0)
    grp = float((couts.get("remises_groupes") or {}).get(groupe_remise(ref)) or 0)
    return (1 - glob / 100) * (1 - grp / 100)


def _prix(ref, couts):
    a = cat.article(ref)
    p = a.get("prix")
    return (float(p) * facteur_remise(ref, couts) if p is not None else None), a


def optimiser_rouleaux(besoin_m: float, rouleaux: list[dict], remise: float):
    """remise : % appliqué au prix au mètre des rouleaux."""
    # Combinaison de rouleaux la moins chère couvrant le besoin (recherche exhaustive bornée).
    if not rouleaux:
        return None
    rl = [(r["ref"], float(r["metres"]), float(r["prix_m"]) * float(r["metres"]) * (1 - remise / 100))
          for r in rouleaux if r.get("metres")]
    best = None
    maxi = [int(math.ceil(besoin_m / m)) + 1 for _, m, _ in rl]

    def rec(i, couvert, cout, choix):
        nonlocal best
        if best and cout >= best[0]:
            return
        if couvert >= besoin_m - 1e-9:
            best = (cout, list(choix))
            return
        if i == len(rl):
            return
        ref, m, c = rl[i]
        for k in range(maxi[i] + 1):
            choix.append((ref, m, k))
            rec(i + 1, couvert + k * m, cout + k * c, choix)
            choix.pop()

    rec(0, 0.0, 0.0, [])
    cout, choix = best
    return {"cout": round(cout, 2), "rouleaux": [{"ref": r, "metres": m, "nombre": k} for r, m, k in choix if k],
            "metres_achetes": sum(m * k for _, m, k in choix)}


def besoin_matiere(calculs: list[dict], debit: dict, couts: dict) -> dict:
    alertes = []
    profils = []
    for d in debit["profils"]:
        pu, a = _prix(d["ref"], couts)
        if pu is None:
            alertes.append(f"prix manquant : {d['ref']}")
        total = (pu or 0) * d["metres_achetes"]
        profils.append({"ref": d["ref"], "groupe": groupe_remise(d["ref"]), "lien": lien_docuportal(d["ref"]), "designation": d["designation"],
                        "materiau": a.get("materiau", ""), "conditionnement": f"{d['nb_barres']} x {d['longueur_barre']/1000:g} m",
                        "necessaire": d["metres_necessaires"], "achete": d["metres_achetes"],
                        "unite": "m", "prix_unitaire": pu, "total": round(total, 2), "taux_chute": d["taux_chute"]})
    joints_m = defaultdict(float)
    pieces = defaultdict(float)
    cat_piece = {}
    vitrages = []
    for c in calculs:
        for x in lignes(c):
            if x["cat"] == "joint":
                joints_m[x["ref"]] += (x.get("metres") or 0) * (x.get("mult") or 1) * c["position"]["quantite"]
            elif x["cat"] in ("ferrure", "accessoire"):
                pieces[x["ref"]] += x["qte_tot"]
                cat_piece[x["ref"]] = x["cat"]
            elif x["cat"] == "vitrage":
                vitrages.append({"repere": c["position"]["repere"], "champ": x["champ"], "largeur": x["largeur"],
                                 "hauteur": x["hauteur"], "qte": x["qte_tot"], "designation": x["designation"],
                                 "surface": round(x["largeur"] * x["hauteur"] / 1e6 * x["qte_tot"], 2)})
    joints = []
    for ref, m in sorted(joints_m.items()):
        pu, a = _prix(ref, couts)
        opt = optimiser_rouleaux(m, a.get("rouleaux") or [], (1 - facteur_remise(ref, couts)) * 100)
        if opt:
            cond = " + ".join(f"{r['nombre']} x {r['metres']:g} m" for r in opt["rouleaux"])
            total, achete = opt["cout"], opt["metres_achetes"]
        else:
            col = float(a.get("colisage") or 0)
            n = math.ceil(m / col) if col > 1 else None
            cond = f"{n} x {col:g} m" if n else f"{m:.2f} m"
            achete = n * col if n else m
            total = (pu or 0) * achete
        if pu is None:
            alertes.append(f"prix manquant : {ref}")
        joints.append({"ref": ref, "groupe": groupe_remise(ref), "lien": lien_docuportal(ref), "designation": a.get("designation", ""),
                       "conditionnement": cond, "necessaire": round(m, 2), "achete": round(achete, 2), "unite": "m",
                       "prix_unitaire": pu, "total": round(total, 2)})
    quinc = {"ferrure": [], "accessoire": []}
    for ref, q in sorted(pieces.items()):
        pu, a = _prix(ref, couts)
        col = float(a.get("colisage") or 1) or 1
        if col > 1:
            uv = math.ceil(q / col)
            cond, achete = f"{uv} UV à {col:g} pce", uv * col
        else:
            cond, achete = f"{q:g} pce", q
        if pu is None:
            alertes.append(f"prix manquant : {ref}")
        quinc[cat_piece[ref]].append({"ref": ref, "groupe": groupe_remise(ref), "lien": lien_docuportal(ref), "designation": a.get("designation", ""),
                                      "conditionnement": cond, "necessaire": q, "achete": achete, "unite": "pce",
                                      "prix_unitaire": pu, "total": round((pu or 0) * achete, 2)})
    sections = {"Profilés": profils, "Joints": joints, "Ferrures": quinc["ferrure"], "Accessoires": quinc["accessoire"]}
    totaux = {k: round(sum(x["total"] for x in v), 2) for k, v in sections.items()}
    surf = round(sum(v["surface"] for v in vitrages), 2)
    v_eur = round(surf * float(couts.get("vitrage_eur_m2") or 0), 2)
    return {"sections": sections, "totaux": totaux, "total": round(sum(totaux.values()), 2),
            "vitrages": vitrages, "surface_vitrage": surf, "total_vitrage": v_eur,
            "alertes": sorted(set(alertes))}


ORDRE_POSTES = {"profilés": 0, "joints": 1, "quincaillerie": 2, "accessoires": 3}


def cout_revient(calc: dict, couts: dict, taux_chute: dict[str, float]) -> dict:
    """Coût de revient unitaire d'une position : matière nette (+ chute moyenne de l'affaire) + vitrage + main d'œuvre."""
    pos = calc["position"]
    det = defaultdict(float)
    groupes = {}
    manquants = set()

    par_ref = {}

    def compter(ref, cle, quantite, unite="pce"):
        """Ajoute la ligne au détail (prix net), au récapitulatif par référence et au cumul de son groupe de remise."""
        a = cat.article(ref)
        brut = float(a["prix"]) * quantite if a.get("prix") is not None else 0.0
        net = brut * facteur_remise(ref, couts)
        det[cle] += net
        r = par_ref.setdefault(ref, {"ref": ref, "designation": a.get("designation") or "", "poste": cle,
                                     "unite": unite, "quantite": 0.0, "prix_tarif": a.get("prix"),
                                     "groupe": groupe_remise(ref), "remise_pct": round((1 - facteur_remise(ref, couts)) * 100, 2),
                                     "brut": 0.0, "total": 0.0})
        r["quantite"] += quantite; r["brut"] += brut; r["total"] += net
        g = groupes.setdefault(groupe_remise(ref), {"brut": 0.0, "net": 0.0, "refs": set()})
        g["brut"] += brut; g["net"] += net; g["refs"].add(ref)
        return a.get("prix")

    for x in lignes(calc):
        q = x["qte_pos"]
        pu = 0.0
        if x["cat"] in ("profile", "parclose"):
            t = taux_chute.get(x["ref"], 0.1)
            pu = compter(x["ref"], "profilés", x["longueur"] / 1000 * q / max(1e-6, 1 - t), "m")
        elif x["cat"] == "joint":
            pu = compter(x["ref"], "joints", (x.get("metres") or 0) * (x.get("mult") or 1), "m")
        elif x["cat"] in ("ferrure", "accessoire"):
            pu = compter(x["ref"], "quincaillerie" if x["cat"] == "ferrure" else "accessoires", q)
        elif x["cat"] == "vitrage":
            pu = 0.0
            det["vitrage"] += x["largeur"] * x["hauteur"] / 1e6 * q * float(couts.get("vitrage_eur_m2") or 0)
        if x["cat"] != "vitrage" and pu is None:
            manquants.add(x["ref"])
    f = calc["figure"]
    n_fixes = sum(1 for t in calc["types_champs"].values() if t == "fixe")
    h = (float(couts.get("heures_base_position") or 0) + f["nb_vantaux"] * float(couts.get("heures_par_vantail") or 0)
         + n_fixes * float(couts.get("heures_par_champ_fixe") or 0))
    det["main d'œuvre"] = h * float(couts.get("taux_horaire") or 0)
    cr = sum(det.values())
    pv = cr * float(couts.get("coef_vente") or 1)
    return {"detail": {k: round(v, 2) for k, v in det.items()}, "heures": round(h, 2),
            "cout_revient": round(cr, 2), "prix_unitaire": round(pv, 2), "prix_total": round(pv * pos["quantite"], 2),
            "prix_manquants": sorted(manquants),
            "lignes": sorted(({**r, "quantite": round(r["quantite"], 3), "brut": round(r["brut"], 2),
                               "total": round(r["total"], 2)} for r in par_ref.values()),
                             key=lambda r: (ORDRE_POSTES.get(r["poste"], 9), -r["total"])),
            "groupes": {g: {"brut": round(v["brut"], 2), "net": round(v["net"], 2), "refs": sorted(v["refs"])}
                        for g, v in sorted(groupes.items())}}


def description_position(calc: dict) -> str:
    p, f = calc["position"], calc["figure"]
    serie = cat.figures()["series"][p["serie"]]["libelle"]
    ouv = "Int." if p["sens"] == "int" else "Ext."
    vt = "1 vantail ouvrant" if f["nb_vantaux"] == 1 else "2 vantaux ouvrants"
    pk = cat.pack(p["pack"]) if p.get("pack") not in (None, "", "standard") else None
    q = f"Quincaillerie : {pk['titre']}" if pk else "Quincaillerie : standard"
    nb_vit = sum(1 for pcs in calc["champs"].values() for x in pcs if x["cat"] == "vitrage")
    return (f"châssis {p['W']:.0f} mm x {p['H']:.0f} mm, {f['libelle'].lower()}.\n"
            f"Système : {serie}\nPorte {vt} vers {ouv} DIN {p['din']}, {p['paumelles']} paumelles par vantail\n"
            f"{q}\nRemplissage : {nb_vit} x {p['vitrage'].get('description') or 'vitrage'} {p['vitrage']['epaisseur']:g} mm")
