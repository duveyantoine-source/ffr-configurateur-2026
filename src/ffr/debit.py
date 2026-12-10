"""Débit optimisé multi-châssis (découpe 1D).

Barre utile = longueur barre - chute d'extrémité ; chaque pièce consomme sa longueur + trait de scie.
Heuristique : Best-Fit Decreasing, puis tentative de vider la barre la moins remplie en redistribuant
ses pièces (amélioration locale). Les chutes ≥ seuil réutilisable sont listées comme « chutes restantes ».
"""
from __future__ import annotations

from collections import defaultdict

from . import catalogue as cat
from .config import config


def _bfd(pieces, utile, kerf):
    barres = []   # [reste, [pièces]]
    for p in sorted(pieces, key=lambda x: -x["longueur"]):
        besoin = p["longueur"] + kerf
        if p["longueur"] > utile:
            barres.append([0.0, [dict(p, hors_barre=True)]])
            continue
        best, best_reste = None, None
        for b in barres:
            r = b[0] - besoin
            if r >= -kerf + 1e-9 and (best_reste is None or r < best_reste):   # dernier trait peut tomber dans la chute
                best, best_reste = b, r
        if best is None:
            barres.append([utile - besoin, [p]])
        else:
            best[0] -= besoin
            best[1].append(p)
    return barres


def _ameliorer(barres, utile, kerf):
    """Essaie de supprimer la barre la plus vide en replaçant ses pièces ailleurs."""
    changed = True
    while changed and len(barres) > 1:
        changed = False
        barres.sort(key=lambda b: -b[0])
        cible = barres[0]
        autres = [list(b) for b in barres[1:]]
        autres = [[b[0], list(b[1])] for b in autres]
        ok = True
        for p in sorted(cible[1], key=lambda x: -x["longueur"]):
            besoin = p["longueur"] + kerf
            cand = [b for b in autres if b[0] - besoin >= -kerf + 1e-9]
            if not cand:
                ok = False
                break
            b = min(cand, key=lambda b: b[0] - besoin)
            b[0] -= besoin
            b[1].append(p)
        if ok:
            barres[:] = autres
            changed = True
    return barres


def optimiser(pieces: list[dict], params: dict | None = None) -> dict:
    """pieces : [{ref, longueur, coupe, orientation, repere, champ, designation}] (une entrée par pièce physique)."""
    prm = {**config()["debit"], **(params or {})}
    kerf, ext, reut = prm["trait_scie"], prm["chute_extremite"], prm["chute_reutilisable"]
    par_ref = defaultdict(list)
    for p in pieces:
        par_ref[p["ref"]].append(p)
    out = []
    for ref, pcs in sorted(par_ref.items()):
        a = cat.article(ref)
        L = float(a.get("longueur_barre_mm") or 6000.0)
        utile = L - ext
        barres = _ameliorer(_bfd(pcs, utile, kerf), utile, kerf)
        liste = []
        for reste, contenu in sorted(barres, key=lambda b: b[0]):
            contenu.sort(key=lambda x: -x["longueur"])
            chute = max(0.0, reste + kerf) if contenu else utile
            liste.append({"longueur_barre": L, "pieces": contenu, "chute": round(chute, 1),
                          "chute_reutilisable": chute >= reut, "hors_barre": any(c.get("hors_barre") for c in contenu)})
        net = sum(p["longueur"] for p in pcs)
        brut = len(liste) * L
        out.append({"ref": ref, "designation": a.get("designation", pcs[0].get("designation", "")),
                    "longueur_barre": L, "nb_barres": len(liste), "nb_pieces": len(pcs),
                    "metres_necessaires": round(net / 1000, 2), "metres_achetes": round(brut / 1000, 2),
                    "taux_chute": round(1 - net / brut, 4) if brut else 0.0,
                    "chutes_restantes": sorted([b["chute"] for b in liste if b["chute_reutilisable"]], reverse=True),
                    "barres": liste})
    return {"params": prm, "profils": out}


def pieces_a_debiter(calculs: list[dict]) -> list[dict]:
    """Développe les profilés / parcloses de toutes les positions (quantité de position × mult)."""
    out = []
    for c in calculs:
        pos = c["position"]
        for cid, pcs in c["champs"].items():
            for x in pcs:
                if x["cat"] not in ("profile", "parclose"):
                    continue
                n = int(round((x.get("qte") or 1) * (x.get("mult") or 1) * pos["quantite"]))
                for _ in range(n):
                    out.append({"ref": x["ref"], "longueur": x["longueur"], "coupe": x.get("coupe"),
                                "orientation": x.get("orientation"), "n": x.get("n"), "repere": pos["repere"],
                                "champ": cid, "designation": x.get("designation", "")})
    return out
