"""Images de section des profilés : rendu PNG des contours DXF LogiKal (sources/dxf) -> web/assets/profils.

Usage :  python outils/sections_dxf.py
Les DXF ne contiennent que des LINE et ARC (contour de la section). Le rendu remplit la matière par parité
(pair / impair) des régions délimitées par le contour, comme les vignettes des documents LogiKal.
Produit web/assets/profils/<6 chiffres>.png et web/assets/profils/index.json {référence article: fichier}.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from ffr import catalogue as cat  # noqa: E402

TAILLE = 160          # px, côté du PNG final
SUR = 4               # suréchantillonnage
MARGE = 0.06
DEMI_EPAISSEUR_MAX_MM = 6.0   # au-delà, une région fermée est une chambre (non remplie)
ENCRE = (5, 25, 57, 255)
MATIERE = (168, 179, 194, 255)


def entites(chemin: Path):
    t = chemin.read_text(errors="replace").replace("\r", "").split("\n")
    paires = [(t[i].strip(), t[i + 1].strip()) for i in range(0, len(t) - 1, 2)]
    dans, cour, out = False, None, []
    for code, val in paires:
        if code == "2" and val == "ENTITIES":
            dans = True
            continue
        if not dans:
            continue
        if code == "0":
            if cour:
                out.append(cour)
            cour = {"type": val} if val in ("LINE", "ARC", "CIRCLE") else None
            if val == "ENDSEC":
                break
        elif cour is not None and code in ("10", "20", "11", "21", "40", "50", "51"):
            cour[code] = float(val)
    return out


def segments(ents):
    """Polylignes (listes de points) : lignes et arcs discrétisés."""
    out = []
    for e in ents:
        if e["type"] == "LINE":
            out.append([(e["10"], e["20"]), (e["11"], e["21"])])
        else:
            a0, a1 = (e.get("50", 0.0), e.get("51", 360.0))
            if a1 <= a0:
                a1 += 360
            n = max(4, int((a1 - a0) / 6))
            out.append([(e["10"] + e["40"] * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
                         e["20"] + e["40"] * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)])
    return out


def rendre(chemin: Path, sortie: Path):
    segs = segments(entites(chemin))
    xs = [x for s in segs for x, _ in s]; ys = [y for s in segs for _, y in s]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    S = TAILLE * SUR
    k = S * (1 - 2 * MARGE) / max(x1 - x0, y1 - y0)
    ox = (S - (x1 - x0) * k) / 2 - x0 * k
    oy = (S - (y1 - y0) * k) / 2 + y1 * k
    T = lambda p: (ox + p[0] * k, oy - p[1] * k)  # noqa: E731
    trait = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(trait)
    for s in segs:
        d.line([T(p) for p in s], fill=255, width=max(2, SUR))
    bord = np.array(trait) > 0
    # régions délimitées par le contour ; profondeur depuis l'extérieur -> parité = matière
    lab, n = ndimage.label(~bord)
    ext = lab[0, 0]
    voisins = {i: set() for i in range(1, n + 1)}
    dil = {i: ndimage.binary_dilation(lab == i, iterations=SUR + 2) for i in range(1, n + 1)}
    for i in range(1, n + 1):
        for j in range(i + 1, n + 1):
            if (dil[i] & dil[j]).any():
                voisins[i].add(j); voisins[j].add(i)
    prof, file = {ext: 0}, [ext]
    while file:
        i = file.pop(0)
        for j in voisins[i]:
            if j not in prof:
                prof[j] = prof[i] + 1
                file.append(j)
    img = np.zeros((S, S, 4), np.uint8)
    edt = ndimage.distance_transform_edt(~bord)
    for i, p in prof.items():
        # matière = régions de parité impaire et minces (parois) ; les chambres creuses (air, isolant) restent vides
        if p % 2 and edt[lab == i].max() / k <= DEMI_EPAISSEUR_MAX_MM:
            img[lab == i] = MATIERE
    img[bord] = ENCRE
    Image.fromarray(img, "RGBA").resize((TAILLE, TAILLE), Image.LANCZOS).save(sortie, optimize=True)


def main():
    dest = RACINE / "web" / "assets" / "profils"
    dest.mkdir(parents=True, exist_ok=True)
    index = {}
    for f in sorted((RACINE / "sources" / "dxf").glob("*.DXF")):
        chiffres = re.sub(r"\D", "", f.stem).zfill(6)
        nom = f"{chiffres}.png"
        rendre(f, dest / nom)
        refs = [k for k in cat.articles() if re.sub(r"\D", "", k)[:6] == chiffres and not k.startswith("FFR")]
        for ref in refs or [chiffres]:
            index[ref] = nom
        ref = ", ".join(refs) or "aucun article"
        print(f"{f.name} -> {nom} ({ref})")
    (dest / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
