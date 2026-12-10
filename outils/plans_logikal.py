"""Coupes horizontale et verticale des plans LogiKal (« Plans unico.pdf », « Plans presto.pdf ») -> data/plans.json
+ web/assets/plans/<série>/<sens>-<figure>-<lettres>.png

Usage :  python outils/plans_logikal.py [plans.pdf ...]
         (par défaut : sources/catalogue_coupe/Plans <série>.pdf, non versionnés comme tous les PDF)

Une page LogiKal par figure : élévation repérée (lettres A, B, C… aux deux bouts de chaque trait de coupe),
coupe horizontale sous l'élévation, coupe(s) verticale(s) à droite, avec interruptions dans les remplissages.
Pour chaque coupe :
  - image PNG (niveaux de gris) où les cotes qui dépendent des dimensions (≥ 200 mm) sont effacées ;
  - ces cotes : position du texte dans l'image, orientation, valeur standard et coordonnées réelles (mm) de leurs
    extrémités dans la position type, retrouvées en résolvant les chaînes de cotes (graphe des lignes d'attache) ;
  - échelle du dessin.
Le module src/ffr/plans.py recale ces extrémités sur la position chiffrée et réécrit les valeurs.
"""
from __future__ import annotations

import tempfile
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pdfplumber
from PIL import Image, ImageDraw

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from ffr import catalogue as cat  # noqa: E402

SORTIE_DATA = Path(os.environ.get("PLANS_JSON") or RACINE / "data" / "plans.json")
SORTIE_IMG = RACINE / "web" / "assets" / "plans"
DPI = 300
SEUIL_VARIABLE = 200.0      # mm : en dessous, cote de profilé (constante), laissée dans l'image
RE_NB = re.compile(r"^\d{1,4}([.,]\d)?$")
RE_LABEL = re.compile(r"^([A-Z])-\1$")


# ------------------------------------------------------------------ regroupement des tracés
def _groupes(objs, ecart=3.0):
    """Composantes connexes des boîtes englobantes (écart ≤ ecart pt)."""
    n = len(objs)
    par = list(range(n))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    cel = 20.0
    grille = defaultdict(list)
    for i, o in enumerate(objs):
        for cx in range(int((o["x0"] - ecart) // cel), int((o["x1"] + ecart) // cel) + 1):
            for cy in range(int((o["top"] - ecart) // cel), int((o["bottom"] + ecart) // cel) + 1):
                grille[(cx, cy)].append(i)
    for lst in grille.values():
        for k, a in enumerate(lst):
            A = objs[a]
            for b in lst[k + 1:]:
                B = objs[b]
                if A["x0"] - ecart <= B["x1"] and B["x0"] - ecart <= A["x1"] and A["top"] - ecart <= B["bottom"] \
                        and B["top"] - ecart <= A["bottom"]:
                    ra, rb = f(a), f(b)
                    if ra != rb:
                        par[ra] = rb
    gr = defaultdict(list)
    for i in range(n):
        gr[f(i)].append(objs[i])
    out = []
    for lst in gr.values():
        out.append({"objs": lst, "bbox": (min(o["x0"] for o in lst), min(o["top"] for o in lst),
                                          max(o["x1"] for o in lst), max(o["bottom"] for o in lst))})
    return sorted(out, key=lambda g: -len(g["objs"]))


def _dans(o, bb, m=1.0):
    return o["x0"] >= bb[0] - m and o["x1"] <= bb[2] + m and o["top"] >= bb[1] - m and o["bottom"] <= bb[3] + m


def _union(*bbs):
    return (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))


# ------------------------------------------------------------------ cotes
def _nombres(mots):
    out = []
    for i, w in enumerate(mots):
        t = w["text"] if w["upright"] else w["text"][::-1]       # texte tourné : caractères dans l'ordre inverse
        if not RE_NB.match(t):
            continue
        voisins = {mots[j]["text"] for j in (i - 1, i + 1) if 0 <= j < len(mots)}
        if "mm" in voisins:                                      # étiquette d'épaisseur de remplissage « 24 mm »
            continue
        out.append(dict(w, val=float(t.replace(",", ".")), txt=t))
    return out


def cotes_coupe(page, mots, bb, axe):
    """Cotes parallèles à l'axe de la coupe (h : horizontales, texte droit ; v : verticales, texte tourné).

    Retourne [{val, txt, a, b, texte}] : a < b coordonnées dessin (x pour h, top pour v) des extrémités.
    """
    ws = [w for w in _nombres(mots) if _dans(w, bb) and bool(w["upright"]) == (axe == "h")]
    lignes = [l for l in page.lines if _dans(l, bb)]
    if axe == "h":
        par = [l for l in lignes if abs(l["top"] - l["bottom"]) < 0.05]
        perp = [l for l in lignes if abs(l["x0"] - l["x1"]) < 0.05]
        P, A = (lambda l: l["top"]), (lambda l: (l["x0"], l["x1"]))
        Q, R = (lambda l: l["x0"]), (lambda l: (l["top"], l["bottom"]))
        C = lambda w: ((w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2, w["x0"], w["x1"])  # noqa: E731
        fl = [c for c in page.curves if _dans(c, bb) and (c["x1"] - c["x0"]) < 4 and (c["bottom"] - c["top"]) < 1.5]
        FA = lambda c: (c["x0"], c["x1"], (c["top"] + c["bottom"]) / 2)  # noqa: E731
    else:
        par = [l for l in lignes if abs(l["x0"] - l["x1"]) < 0.05]
        perp = [l for l in lignes if abs(l["top"] - l["bottom"]) < 0.05]
        P, A = (lambda l: l["x0"]), (lambda l: (l["top"], l["bottom"]))
        Q, R = (lambda l: l["top"]), (lambda l: (l["x0"], l["x1"]))
        C = lambda w: ((w["top"] + w["bottom"]) / 2, (w["x0"] + w["x1"]) / 2, w["top"], w["bottom"])  # noqa: E731
        fl = [c for c in page.curves if _dans(c, bb) and (c["bottom"] - c["top"]) < 4 and (c["x1"] - c["x0"]) < 1.5]
        FA = lambda c: (c["top"], c["bottom"], (c["x0"] + c["x1"]) / 2)  # noqa: E731
    out = []
    for w in ws:
        u, v, d0, d1 = C(w)
        rang = [l for l in par if abs(P(l) - v) < 0.6]
        if not rang:
            rang = [l for l in par if abs(P(l) - v) < 2.2]
            if not rang:
                continue
            vr = min(rang, key=lambda l: abs(P(l) - v))
            rang = [l for l in par if abs(P(l) - P(vr)) < 0.1]
        vr = sum(P(l) for l in rang) / len(rang)
        seg = sorted(A(l) for l in rang)
        gauche = [s for s in seg if d0 - 4 <= s[1] <= d0 + 0.6]
        droite = [s for s in seg if d1 - 0.6 <= s[0] <= d1 + 4]
        a = b = None
        if gauche and droite:                         # le texte interrompt la ligne de cote
            a, b = _prolonger(min(s[0] for s in gauche), seg, -1), _prolonger(max(s[1] for s in droite), seg, +1)
        else:
            cov = [s for s in seg if s[0] - 0.5 <= u <= s[1] + 0.5]
            if cov:
                a, b = _prolonger(min(s[0] for s in cov), seg, -1), _prolonger(max(s[1] for s in cov), seg, +1)
        att = sorted({round(Q(l), 2) for l in perp if R(l)[0] - 0.6 <= vr <= R(l)[1] + 0.6})

        def caler(e, sens):
            """Bout de ligne de cote -> ligne d'attache : la plus proche à 2 pt près (flèche entre les deux),
            sinon en suivant la flèche collée au bout."""
            proches = [x for x in att if abs(x - e) <= 2.0]
            if proches:
                return min(proches, key=lambda x: abs(x - e))
            for x0, x1, vv in map(FA, fl):
                if abs(vv - vr) < 0.6 and abs((x1 if sens < 0 else x0) - e) < 0.4:
                    return x0 if sens < 0 else x1
            return e
        if a is None:                                 # texte hors des lignes d'attache (petites cotes)
            iv = [(p, q) for p, q in zip(att, att[1:]) if p <= u <= q]
            if not iv:
                continue
            a, b = iv[0]
        else:
            a, b = caler(a, -1), caler(b, +1)
        if b - a < 0.3:
            continue
        out.append({"val": w["val"], "txt": w["txt"], "a": round(a, 2), "b": round(b, 2), "rang": round(vr, 2),
                    "texte": (w["x0"], w["top"], w["x1"], w["bottom"]), "taille": w["size"], "_u": u, "_att": att})
    # petites cotes (profilés, à l'échelle) : contrôle de longueur, sinon les deux lignes d'attache à la bonne
    # distance les plus proches du texte (texte sorti hors des attaches, ligne de cote prolongée par la voisine)
    k = sorted((c["b"] - c["a"]) / c["val"] for c in out if 20 <= c["val"] < SEUIL_VARIABLE)
    ech = k[len(k) // 2] if k else None
    bon = []
    for c in out:
        u, att = c.pop("_u"), c.pop("_att")
        if c["val"] <= 0:
            continue
        if ech and c["val"] < SEUIL_VARIABLE:
            L, tol = c["val"] * ech, max(0.8, 0.15 * c["val"] * ech)
            if abs(c["b"] - c["a"] - L) > tol:
                cand = [(p, q) for i, p in enumerate(att) for q in att[i + 1:] if abs(q - p - L) <= tol]
                if not cand:
                    continue
                p, q = min(cand, key=lambda pq: abs((pq[0] + pq[1]) / 2 - u))
                c["a"], c["b"] = p, q
        bon.append(c)
    return bon


def _prolonger(x, seg, sens):
    """Prolonge une extrémité de ligne de cote par les segments colinéaires jointifs."""
    change = True
    while change:
        change = False
        for s in seg:
            if sens < 0 and s[0] < x - 0.01 and abs(s[1] - x) < 0.3:
                x, change = s[0], True
            elif sens > 0 and s[1] > x + 0.01 and abs(s[0] - x) < 0.3:
                x, change = s[1], True
    return x


def resoudre(cotes, axe, total):
    """Coordonnées réelles (mm) des extrémités des cotes, ou None si la chaîne ne peut pas être située.

    Graphe : nœuds = lignes d'attache (coordonnée dessin, à 0,35 pt près), arêtes = cotes. Les chaînes qui contiennent
    la cote hors tout (ou, en vertical, qui partent du sol et atteignent la hauteur) sont situées : origine au bord
    gauche du dormant (h) ou au sol (v, y vers le haut alors que le dessin a top vers le bas). Une autre chaîne est
    située si une de ses lignes d'attache coïncide (à 1 pt près) avec une ligne d'une chaîne déjà située.
    Retourne ({coordonnée dessin: réel | None}, nombre d'incohérences).
    """
    xs = sorted({c[k] for c in cotes for k in ("a", "b")})
    canon, prec = {}, None
    for x in xs:
        canon[x] = canon[prec] if prec is not None and x - prec <= 0.35 else x
        prec = x
    adj = defaultdict(list)
    sgn = 1.0 if axe == "h" else -1.0
    for c in cotes:
        a, b = canon[c["a"]], canon[c["b"]]
        adj[a].append((b, sgn * c["val"]))
        adj[b].append((a, -sgn * c["val"]))
    pos, comp, inc = {}, {}, 0
    for k, depart in enumerate(sorted(adj, reverse=(axe == "v"))):
        if depart in pos:
            continue
        pos[depart], comp[depart] = 0.0, k
        pile = [depart]
        while pile:
            n = pile.pop()
            for m, v in adj[n]:
                if m not in pos:
                    pos[m], comp[m] = pos[n] + v, k
                    pile.append(m)
                elif abs(pos[m] - (pos[n] + v)) > 1.5:
                    inc += 1
    membres = defaultdict(list)
    for n, k in comp.items():
        membres[k].append(n)
    situees = {}
    for k, ns in membres.items():
        lo, hi = min(pos[n] for n in ns), max(pos[n] for n in ns)
        if abs(hi - lo - total) < 1.0:              # chaîne de la cote hors tout (ou sol -> haut)
            for n in ns:
                situees[n] = pos[n] - lo
    change = True
    while change and situees:
        change = False
        for k, ns in membres.items():
            if ns[0] in situees:
                continue
            ref = next(((n, m) for n in ns for m in situees if abs(n - m) <= 1.0), None)
            if ref:
                d = situees[ref[1]] - pos[ref[0]]
                for n in ns:
                    situees[n] = pos[n] + d
                change = True
    return {x: (round(situees[canon[x]], 1) if canon[x] in situees else None) for x in xs}, inc // 2


# ------------------------------------------------------------------ page
def traiter_page(pdf_path, page, num, cle, pos_type, dossier):
    W, H = page.width, page.height
    mots = page.extract_words(extra_attrs=["upright", "size"])
    geo = [o for o in page.lines + page.curves + page.rects
           if (o["x1"] - o["x0"]) < W * 0.5 and (o["bottom"] - o["top"]) < H * 0.6 and o["top"] > 60 and o["bottom"] < H * 0.86]
    groupes = [g for g in _groupes(geo) if len(g["objs"]) > 150]
    labels = [w for w in mots if RE_LABEL.match(w["text"])]
    simples = [w for w in mots if re.fullmatch(r"[A-Z]", w["text"])]
    # élévation : le groupe qui porte les lettres des traits de coupe
    def n_lettres(g):
        return sum(_dans(w, (g["bbox"][0] - 20, g["bbox"][1] - 20, g["bbox"][2] + 20, g["bbox"][3] + 20)) for w in simples)
    elev = min((g for g in groupes if n_lettres(g) >= 2),
               key=lambda g: (g["bbox"][2] - g["bbox"][0]) * (g["bbox"][3] - g["bbox"][1]))
    # coupes : chaque étiquette « X-X » est au coin haut gauche de sa coupe ; les coupes qui se touchent forment
    # un seul groupe, on répartit donc les tracés par quadrant (l'étiquette la plus à droite qui précède l'objet)
    def quadrant(o):
        cands = [lb for lb in labels if o["x0"] >= lb["x0"] - 3 and o["top"] >= lb["top"] - 3]
        return max(cands, key=lambda lb: (lb["x0"], lb["top"]))["text"] if cands else None
    zones = defaultdict(list)
    for g in groupes:
        if g is elev:
            continue
        qs = [quadrant(o) for o in g["objs"]]
        compte = defaultdict(int)
        for q in qs:
            compte[q] += 1
        maj = max(compte, key=compte.get)
        if maj and compte[maj] >= 0.9 * len(qs):      # groupe d'une seule coupe (quelques traits débordent)
            zones[maj] += g["objs"]
            continue
        for o, q in zip(g["objs"], qs):                # coupes jointives : réparties objet par objet
            if q:
                zones[q].append(o)
    sections = []
    for lb in labels:
        objs = zones.get(lb["text"])
        if not objs or len(objs) < 100:
            continue
        bbox = _union(*[(o["x0"], o["top"], o["x1"], o["bottom"]) for o in objs])
        sections.append({"g": {"bbox": bbox}, "lettres": [lb["text"][0]], "labels": [lb]})
    # ---- repères sur l'élévation : chaque lettre deux fois, aux bouts du trait de coupe
    eb = elev["bbox"]
    lettres = defaultdict(list)
    for w in mots:
        if re.fullmatch(r"[A-Z]", w["text"]) and _dans(w, (eb[0] - 20, eb[1] - 20, eb[2] + 20, eb[3] + 20)):
            lettres[w["text"]].append(((w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2))
    # cadre du dormant : tracés de l'élévation compris entre les lettres des traits de coupe (les lettres sont juste
    # à l'extérieur du dormant, les cotes plus loin) ; sans trait dans un sens, contours (courbes) de l'élévation
    toutes_l = {l for s in sections for l in s["lettres"]}
    pts_l = [pt for l, pts in lettres.items() if l in toutes_l for pt in pts]
    lim = [eb[0] - 1, eb[1] - 1, eb[2] + 1, eb[3] + 1]
    xs_l, ys_l = [pt[0] for pt in pts_l], [pt[1] for pt in pts_l]
    if xs_l and max(xs_l) - min(xs_l) > 40:
        lim[0], lim[2] = min(xs_l), max(xs_l)
    if ys_l and max(ys_l) - min(ys_l) > 40:
        lim[1], lim[3] = min(ys_l), max(ys_l)
    membres = [o for o in elev["objs"] if max(o["x1"] - o["x0"], o["bottom"] - o["top"]) > 30
               and _dans(o, lim, 0) and (lim[0] > eb[0] - 1 or o.get("object_type") != "line")]
    cadre = _union(*[(o["x0"], o["top"], o["x1"], o["bottom"]) for o in membres])
    rapport = ((cadre[2] - cadre[0]) / (cadre[3] - cadre[1])) / (pos_type["W"] / pos_type["H"])
    if abs(rapport - 1) > 0.03:
        print(f"  ! {cle} : cadre d'élévation douteux (rapport L/H {rapport:.3f})")
    reperes = []
    toutes = toutes_l
    for l, pts in lettres.items():
        if l not in toutes:
            continue
        # la lettre peut aussi être un texte de l'élévation (D, L, P…) : paire alignée la plus longue
        paires = [(p, q) for i, p in enumerate(pts) for q in pts[i + 1:]
                  if min(abs(p[0] - q[0]), abs(p[1] - q[1])) < 1.5 and max(abs(p[0] - q[0]), abs(p[1] - q[1])) > 40]
        if not paires:
            continue
        (xa, ya), (xb, yb) = max(paires, key=lambda pq: abs(pq[0][0] - pq[1][0]) + abs(pq[0][1] - pq[1][1]))
        vertical = abs(xa - xb) < abs(ya - yb)          # trait de coupe vertical -> coupe verticale
        if vertical:
            reperes.append({"lettre": l, "sens": "v", "coord": round((xa + xb) / 2 - cadre[0], 3) / (cadre[2] - cadre[0]) * pos_type["W"]})
        else:
            reperes.append({"lettre": l, "sens": "h", "coord": round(cadre[3] - (ya + yb) / 2, 3) / (cadre[3] - cadre[1]) * pos_type["H"]})
    for r in reperes:
        r["coord"] = round(r["coord"], 1)
    # ---- coupes
    sorties = []
    for s in sections:
        lettres_s = sorted(s["lettres"])
        sens = next((r["sens"] for r in reperes if r["lettre"] in lettres_s), None)
        if sens is None:
            raise ValueError(f"{cle} : coupe {lettres_s} sans repère sur l'élévation")
        axe = "h" if sens == "h" else "v"
        bb = _union(s["g"]["bbox"], *[(lb["x0"], lb["top"], lb["x1"], lb["bottom"]) for lb in s["labels"]])
        # textes du groupe (références, cotes) qui débordent du tracé
        txt = [w for w in mots if _dans(w, (bb[0] - 12, bb[1] - 3, bb[2] + 12, bb[3] + 3)) and not RE_LABEL.match(w["text"])
               and quadrant(w) == s["labels"][0]["text"] and w["size"] < 3.2]
        bb = _union(bb, *[(w["x0"], w["top"], w["x1"], w["bottom"]) for w in txt])
        bb = (bb[0] - 2, bb[1] - 2, bb[2] + 2, bb[3] + 2)
        # textes courants (liste de ferrures / remplissages) juste sous ou sur la coupe : hors du cadrage
        gros = [w for w in mots if w["size"] >= 3.2 and w["x1"] > bb[0] and w["x0"] < bb[2]]
        bas = [w["top"] for w in gros if bb[3] - 6 < w["top"] < bb[3] + 1]
        haut = [w["bottom"] for w in gros if bb[1] - 1 < w["bottom"] < bb[1] + 6]
        bb = (bb[0], max([bb[1]] + [h + 0.3 for h in haut]), bb[2], min([bb[3]] + [b - 0.3 for b in bas]))
        cotes = cotes_coupe(page, mots, bb, axe)
        tot = pos_type["W"] if axe == "h" else pos_type["H"]
        cotes = [c for c in cotes if c["val"] <= tot + 2]     # références d'articles lues comme des cotes
        pos, inc = resoudre(cotes, axe, tot)
        variables, perdues = [], 0
        for c in cotes:
            if c["val"] < SEUIL_VARIABLE:
                continue
            ra, rb = pos[c["a"]], pos[c["b"]]
            if ra is None or rb is None:
                perdues += 1                  # effacée sans pouvoir être recalculée : elle ne sera pas réécrite
                ra = rb = None
            x0, t0, x1, b0 = c["texte"]
            variables.append({"val": c["val"], "r1": None if ra is None else min(ra, rb),
                              "r2": None if ra is None else max(ra, rb),
                              "texte": [round(x0 - bb[0], 2), round(t0 - bb[1], 2), round(x1 - bb[0], 2), round(b0 - bb[1], 2)],
                              "rot": 0 if axe == "h" else 90, "taille": round(c["taille"], 2)})
        # échelle : cotes constantes (< 200 mm) ancrées, longueur dessin / valeur
        k = sorted((c["b"] - c["a"]) / c["val"] for c in cotes if 20 <= c["val"] < SEUIL_VARIABLE)
        pt_mm = k[len(k) // 2] if k else None
        nom = f"{cle.split('|')[1]}-{cle.split('|')[2]}-{''.join(lettres_s).lower()}"
        _image(pdf_path, num, bb, variables, dossier / f"{nom}.png")
        sorties.append({"lettres": lettres_s, "sens": sens, "png": f"web/assets/plans/{cle.split('|')[0]}/{nom}.png",
                        "l_pt": round(bb[2] - bb[0], 2), "h_pt": round(bb[3] - bb[1], 2),
                        "pt_par_mm": round(pt_mm, 4) if pt_mm else None, "cotes": variables,
                        "controle": {"cotes": len(cotes), "variables": len(variables), "incoherences": inc,
                                     "non_situees": perdues}})
    return {"page": num, "W": pos_type["W"], "H": pos_type["H"], "reperes": sorted(reperes, key=lambda r: r["lettre"]),
            "coupes": sorted(sorties, key=lambda s: s["lettres"])}


def _image(pdf_path, num, bb, variables, dest):
    k = DPI / 72
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-png", "-gray", "-r", str(DPI), "-f", str(num), "-l", str(num),
                        "-x", str(int(bb[0] * k)), "-y", str(int(bb[1] * k)), "-W", str(int((bb[2] - bb[0]) * k)),
                        "-H", str(int((bb[3] - bb[1]) * k)), "-singlefile", str(pdf_path), f"{tmp}/c"], check=True)
        im = Image.open(f"{tmp}/c.png").convert("L")
    d = ImageDraw.Draw(im)
    for c in variables:                      # valeurs effacées (réécrites à la génération du plan)
        x0, t0, x1, b0 = c["texte"]
        if c["rot"]:                         # soulignement « hors échelle » éventuel compris
            d.rectangle([(x0 - 0.2) * k, (t0 - 0.25) * k, (x1 + 0.8) * k, (b0 + 0.25) * k], fill=255)
        else:
            d.rectangle([(x0 - 0.25) * k, (t0 - 0.2) * k, (x1 + 0.25) * k, (b0 + 0.8) * k], fill=255)
    im = im.quantize(colors=16, dither=Image.Dither.NONE)
    im.save(dest, optimize=False)


def traiter(pdf_path: Path, serie: str, biblio: dict) -> dict:
    dossier = SORTIE_IMG / serie
    dossier.mkdir(parents=True, exist_ok=True)
    out = {"source": pdf_path.name, "gabarits": {}}
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            m = re.search(r"Pos\.\s*(Int|Ext)\s*(\d{3}b?)", page.extract_text() or "")
            if not m:
                continue
            cle = f"{serie}|{m.group(1).lower()}|{m.group(2)}"
            r = traiter_page(pdf_path, page, i, cle, biblio[cle], dossier)
            out["gabarits"][cle] = r
            ctl = " ; ".join(f"{''.join(c['lettres'])} {c['sens']} {c['controle']['variables']}/{c['controle']['cotes']} cotes"
                             + (f" ({c['controle']['incoherences']} incohérences)" if c['controle']['incoherences'] else "")
                             + (f" [{c['controle']['non_situees']} non situées]" if c['controle']['non_situees'] else "")
                             for c in r["coupes"])
            print(f"  {cle} p.{i} : {ctl}")
            page.flush_cache()
    return out


def main(args):
    pdfs = [Path(a) for a in args] or sorted((RACINE / "sources" / "catalogue_coupe").glob("Plans *.pdf"))
    if not pdfs:
        sys.exit("aucun plan : placer les PDF dans sources/catalogue_coupe/ ou les passer en argument")
    biblio = {b["id"]: b for b in cat.bibliotheque()}
    data = json.loads(SORTIE_DATA.read_text(encoding="utf-8")) if SORTIE_DATA.exists() else {}
    data["_note"] = ("Coupes horizontale / verticale des plans LogiKal (outils/plans_logikal.py). reperes : traits de coupe "
                     "de l'élévation (coord en mm, x depuis la gauche pour sens v, y depuis le bas pour sens h). cotes : "
                     "valeurs dépendant des dimensions, texte effacé de l'image (pt depuis le coin haut gauche), "
                     "extrémités réelles r1 < r2 en mm dans la position type.")
    for p in pdfs:
        serie = next(s for s in cat.SERIES if s in p.name.lower())
        print(f"{serie} : {p.name}")
        data[serie] = traiter(p, serie, biblio)
    SORTIE_DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
