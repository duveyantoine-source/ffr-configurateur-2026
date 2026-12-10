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
TARIF_COMPLEMENTAIRE = RACINE / "sources/tarif/Tarif si manquant FFR 062026.xlsx"


def compact(ref: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", str(ref)).upper()


def lire_tarif_complementaire():
    """Tarif 06/2026 pour les articles absents de la Masterlist (la Masterlist reste prioritaire)."""
    ws = openpyxl.load_workbook(TARIF_COMPLEMENTAIRE, read_only=True, data_only=True).worksheets[0]
    out = {}
    for r in list(ws.iter_rows(values_only=True))[1:]:
        if not r[2]:
            continue
        cle = compact(r[2])
        q = re.search(r"(\d+)", str(r[8] or ""))
        out[cle] = {"ref": str(r[0]).rsplit(".", 1)[0] if str(r[0]).count(".") >= 2 else str(r[0]),
                    "ref_revision": r[0], "designation": r[4], "prix": f(r[11]), "unite_prix": r[7],
                    "colisage": float(q.group(1)) if q else None, "type": r[5], "stock": r[6],
                    "groupe_remise": r[10], "longueur_barre_mm": None, "poids_kg_par_unite": None,
                    "statut": r[6], "source_prix": "tarif complémentaire 06/2026"}
    return out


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


def refs_parclosage():
    """Parcloses (alu, acier, inox), joints de vitrage et ponts de feuillure des tableaux data/parclosage.json."""
    pc = RACINE / "data/parclosage.json"
    if not pc.exists():
        return set()
    t = json.loads(pc.read_text())
    out = set()
    for s in ("unico", "presto"):
        st = t[s]
        out |= set(st["joints_ext"]) | {c["ref"] for c in st["colonnes_int"]}
        for p in st["parcloses"]:
            out |= {p[m] for m in ("alu", "acier", "inox") if p.get(m)} | set(p.get("acier_variantes", []))
            out |= set((p.get("pont_feuillure") or {}).values())
    return out


def refs_packs():
    pk = RACINE / "data/packs_quincaillerie.json"
    if not pk.exists():
        return set()
    out = set()
    for p in json.loads(pk.read_text()):
        for it in p["vantail_principal"] + p["vantail_secondaire"]:
            for r in re.split(r"\s*/\s*", it["ref"] or ""):
                if r:
                    out.add(r.strip())
    return out


def resoudre(ref, ml, ml_compact, tc):
    """Masterlist d'abord (référence exacte, compacte ou numéro catalogue), puis tarif complémentaire."""
    if ref in ml:
        return dict(ml[ref], source_prix="masterlist 2026")
    c = compact(ref)
    if re.fullmatch(r"\d{6}N", c):          # « 987019N » dans le fichier packs
        c = c[:-1]
    for cand in (c, c + "FND", c + "F"):
        if cand in ml_compact:
            return dict(ml[ml_compact[cand]], source_prix="masterlist 2026")
    for cand in (c, c + "FND"):
        if cand in tc:
            return dict(tc[cand])
    pref = [k for k in tc if k.startswith(c)]
    if len(pref) >= 1:
        return dict(tc[sorted(pref, key=len)[0]])
    return None


def construire():
    ml = lire_masterlist()
    ml_compact = {compact(k): k for k in ml}
    tc = lire_tarif_complementaire()
    articles, manquants = {}, []
    for ref in sorted(set(refs_utilisees()) | refs_packs() | refs_parclosage()):
        a = resoudre(ref, ml, ml_compact, tc)
        if not a:
            manquants.append(ref)
            continue
        if a["type"] == "Joint":
            racine = ref.split("F.")[0].replace(".", "")
            variantes = [{"ref": k, "metres": v["colisage"], "prix_m": v["prix"], "designation": v["designation"]}
                         for k, v in ml.items() if re.fullmatch(rf"{racine}_\d+", k)]
            a["rouleaux"] = sorted([{"ref": ref, "metres": a["colisage"], "prix_m": a["prix"]}] + variantes,
                                   key=lambda x: -x["metres"])
        a["ref_demandee"] = ref
        articles[ref] = a
    return articles, manquants


if __name__ == "__main__":
    a, m = construire()
    (RACINE / "data/articles.json").write_text(json.dumps(a, ensure_ascii=False, indent=1))
    from collections import Counter
    print(len(a), "articles ;", dict(Counter(v["source_prix"] for v in a.values())), "; introuvables :", m)
