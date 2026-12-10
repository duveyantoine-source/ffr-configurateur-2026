"""Coupes de principe d'une position, issues des catalogues de coupe LogiKal (data/coupes.json).

Les repères sont relevés sur l'élévation de la position type du catalogue (outils/coupes_catalogue.py), puis recalés
sur l'élévation de la position chiffrée : interpolation par morceaux entre les mêmes repères géométriques
(bords du dormant, zone porte, vantaux, imposte). Près d'un repère, la distance au repère est conservée
(les profilés ne s'étirent pas) ; au milieu d'une zone, la position est proportionnelle.

Les dessins sont ceux du catalogue (cotes standard, remplissage du catalogue) : les sections de profilés ne
dépendent pas des dimensions du châssis.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .observations import RACINE

FICHIER = RACINE / "data" / "coupes.json"


@lru_cache(maxsize=1)
def donnees() -> dict:
    if not FICHIER.exists():
        return {}
    return json.loads(FICHIER.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def article_coupe(code: str) -> dict:
    """Référence lue sur une coupe (« 533751 », « 32800 ») -> {code, ref article, désignation} (ref None si inconnue)."""
    from . import catalogue as cat
    c = code.zfill(6)
    pref = f"{c[:3]}.{c[3:]}"
    ref = next((k for k in cat.articles() if k.startswith(pref)), None)
    a = cat.articles().get(ref) if ref else (cat.article(c) or None)
    if a and not ref:
        ref = a.get("ref")
    return {"code": c, "ref": ref, "designation": (a or {}).get("designation")}


def _gabarit(p: dict):
    d = donnees().get(p["serie"]) or {}
    return d, (d.get("gabarits") or {}).get(f"{p['serie']}|{p['sens']}|{p['figure']}")


def _bornes_x(g: dict) -> list[float]:
    zp = g["zone_porte"]
    vs = g["vantaux"]
    xs = [0.0, zp["x"]]
    if vs:
        xs += [vs[0]["x"]] + [v["x"] + v["w"] for v in vs]
    xs += [zp["x"] + zp["w"], g["W"]]
    return xs


def _bornes_y(g: dict) -> list[float]:
    return [0.0, g["Hv"], g["zone_porte"]["h"], g["H"]]


def _recaler(v: float, ref: list[float], cur: list[float]) -> float:
    """Valeur v (repère catalogue, bornes ref) -> repère de la position (bornes cur, même structure)."""
    if v <= ref[0]:
        return cur[0] + (v - ref[0])
    if v >= ref[-1]:
        return cur[-1] + (v - ref[-1])
    for i in range(len(ref) - 1):
        a, b = ref[i], ref[i + 1]
        if not (a <= v <= b) or b <= a:
            continue
        ca, cb = cur[i], cur[i + 1]
        d0, d1 = v - a, b - v
        demi = (cb - ca) / 2
        if d0 <= d1 and d0 <= demi:
            return ca + d0                      # proche du bord bas / gauche : distance conservée
        if d1 < d0 and d1 <= demi:
            return cb - d1
        return ca + (cb - ca) * (d0 / (b - a))  # zone centrale : proportionnel
    return v


def _geo_reference(calc: dict, gab: dict) -> dict:
    """Géométrie de la position type du catalogue (cotes standard de la bibliothèque)."""
    from . import catalogue as cat
    from .elevation import geometrie
    p = calc["position"]
    b = next(x for x in cat.bibliotheque() if x["id"] == f"{p['serie']}|{p['sens']}|{p['figure']}")
    pr = dict(p, W=b["W"], H=b["H"], Hv=b["Hv"], Wvs=b["Wvs"], Wvf=b["Wvf"], din=cat.din_defaut(p["figure"]), traverses=[])
    return geometrie({"position": pr, "figure": calc["figure"], "passage_libre": calc["passage_libre"]})


def coupes_position(calc: dict, g: dict | None = None) -> dict:
    """{"reperes": [...], "liste": [...], "notes": [...]} pour la position calculée.

    reperes : n, prime, sens, a, b, label (mm, repère de l'élévation : origine bas gauche, vue extérieure).
    liste   : une entrée par coupe utilisée (n, svg, png, refs, symetrique, remplissage_mm).
    """
    from . import catalogue as cat
    from .elevation import geometrie
    p = calc["position"]
    d, gab = _gabarit(p)
    if not gab:
        return {"reperes": [], "liste": [], "notes": ["Pas de catalogue de coupe pour cette figure."]}
    g = g or geometrie(calc)
    gr = _geo_reference(calc, gab)
    rx, cx = _bornes_x(gr), _bornes_x(g)
    ry, cy = _bornes_y(gr), _bornes_y(g)
    pt = lambda q: [round(_recaler(q[0], rx, cx), 1), round(_recaler(q[1], ry, cy), 1)]  # noqa: E731
    reperes = [{"n": r["n"], "prime": r["prime"], "sens": r["sens"], "a": pt(r["a"]), "b": pt(r["b"]),
                "label": pt(r["label"])} for r in gab["reperes"]]
    liste = []
    for n in sorted({r["n"] for r in reperes}):
        c = d["coupes"][str(n)]
        liste.append({"n": n, "titre": f"Coupe {n}", "svg": c["svg"], "png": c["png"],
                      "refs": [article_coupe(r) for r in c["refs"]],
                      "remplissage_mm": c.get("remplissage_mm"), "largeur_mm": c["largeur_mm"], "hauteur_mm": c["hauteur_mm"],
                      "symetrique": any(r["prime"] for r in reperes if r["n"] == n),
                      "normale": any(not r["prime"] for r in reperes if r["n"] == n)})
    notes = []
    ep = (p.get("vitrage") or {}).get("epaisseur")
    ep_cat = sorted({e for c in liste for e in (c.get("remplissage_mm") or [])})
    if ep and ep_cat and any(abs(float(ep) - e) > 0.1 for e in ep_cat):
        notes.append(f"Coupes dessinées avec le remplissage du catalogue ({' / '.join(f'{e:g}' for e in ep_cat)} mm) ; "
                     f"remplissage retenu : {float(ep):g} mm (parclose et joints : voir la nomenclature).")
    if p.get("din") and p["din"] != cat.din_defaut(p["figure"]):
        notes.append("DIN inversée par rapport au catalogue : coupes de montants à lire en symétrique "
                     "(mêmes profilés, côtés paumelles et serrure échangés).")
    if p.get("traverses"):
        notes.append("Traverses intermédiaires ajoutées : pas de coupe au catalogue pour ces traverses.")
    return {"reperes": reperes, "liste": liste, "notes": notes}


def chemin_png(c: dict) -> Path:
    return RACINE / c["png"]
