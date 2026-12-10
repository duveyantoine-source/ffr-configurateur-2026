"""Géométrie d'élévation (vue extérieure) d'une position, et rendus SVG, PDF (reportlab) et DXF.

Repère : mm, origine en bas à gauche du dormant (sol fini), y vers le haut.
Schéma de principe : largeurs de profils indicatives (50 mm dormant, 50 mm ouvrant).
"""
from __future__ import annotations

from . import catalogue as cat

FACE_DORMANT = 50.0
FACE_OUVRANT = 50.0


def _ids_champs(calc: dict) -> dict:
    """Champs du moteur (gabarit LogiKal) correspondant aux zones de l'élévation.

    Retourne {"porte": id, "lat": [id gauche, id droite] ou [id], "imp_porte": id, "imp_lat": [ids]}.
    Un champ « 1,3 » (fixes identiques, mult 2) couvre les deux zones symétriques.
    """
    p = calc["position"]
    gab = cat.gabarits().get(f"{p['serie']}|{p['sens']}|{p['figure']}", {"pieces": []})
    vit = {}
    for e in gab["pieces"]:
        if e["cat"] in ("vitrage_l", "vitrage_h") and "coefs" in e:
            vit.setdefault(e["champ"], {})[e["cat"]] = e["coefs"]
    out = {"porte": None, "lat": [], "imp_porte": None, "imp_lat": []}
    for cid in sorted(vit, key=lambda c: [int(x) for x in c.split(",")]):
        t = next(e["type_champ"] for e in gab["pieces"] if e["champ"] == cid)
        h, l = vit[cid].get("vitrage_h", {}), vit[cid].get("vitrage_l", {})
        if t == "porte":
            out["porte"] = cid
        elif h.get("H"):                 # imposte : au-dessus d'un fixe latéral (largeur en W) ou de la porte
            if l.get("W"):
                out["imp_lat"].append(cid)
            else:
                out["imp_porte"] = cid
        else:
            out["lat"].append(cid)
    return out


def _geo_traverses(calc: dict) -> dict:
    from .moteur import geometrie_traverse
    p = calc["position"]
    g = cat.gabarits().get(f"{p['serie']}|{p['sens']}|{p['figure']}")
    if not g:
        return {}
    cids = {e["champ"] for e in g["pieces"] if e["cat"] == "vitrage_h"}
    return {cid: geometrie_traverse(g, cid, p, p["serie"]) for cid in cids}


def geometrie(calc: dict) -> dict:
    p, f = calc["position"], calc["figure"]
    W, H, Hv, Wvs, Wvf = p["W"], p["H"], p["Hv"], p["Wvs"], p["Wvf"]
    jeu = cat.JEU[p["serie"]]
    zone_w = min(W, Wvs + Wvf + jeu["w"])
    zone_h = min(H, Hv + jeu["h"]) if f["impostes"] else H
    n_lat = f["fixes_lateraux"]
    larg_fixe = (W - zone_w) / n_lat if n_lat else 0
    if n_lat == 2:
        x_porte = larg_fixe
    elif n_lat == 1 and f["fixe_cote"] == "gauche":
        x_porte = larg_fixe
    else:
        x_porte = 0.0
    champs = []   # remplissages (zones vitrées) : x, y, w, h, type
    # fixes latéraux
    xs = []
    if n_lat == 2:
        xs = [0.0, x_porte + zone_w]
    elif n_lat == 1:
        xs = [0.0] if f["fixe_cote"] == "gauche" else [zone_w]
    ids = _ids_champs(calc)
    for i, x in enumerate(xs):
        lat = ids["lat"]
        cid = (lat[i] if len(lat) == len(xs) else lat[0]) if lat else None
        champs.append({"type": "fixe", "x": x, "y": 0.0, "w": larg_fixe, "h": zone_h, "champ": cid})
    if f["impostes"]:
        # une imposte au-dessus de chaque colonne
        cols = [(x_porte, zone_w, ids["imp_porte"])] + [(x, larg_fixe, (ids["imp_lat"] or [None])[0]) for x in xs]
        for x, w, cid in sorted(cols, key=lambda c: c[0]):
            champs.append({"type": "imposte", "x": x, "y": zone_h, "w": w, "h": H - zone_h, "champ": cid})
    # vantaux
    gauche = p["din"] == "G"
    vantaux = []
    x0 = x_porte + (zone_w - Wvs - Wvf) / 2
    if Wvf:
        largeurs = [("service", Wvs), ("semi-fixe", Wvf)] if gauche else [("semi-fixe", Wvf), ("service", Wvs)]
    else:
        largeurs = [("service", Wvs)]
    x = x0
    for i, (role, w) in enumerate(largeurs):
        if Wvf:
            charn = "G" if i == 0 else "D"
        else:
            charn = "G" if gauche else "D"
        vantaux.append({"role": role, "x": x, "y": 0.0, "w": w, "h": Hv,
                        "charniere": charn, "champ": ids["porte"]})
        x += w
    traverses = []
    if f["impostes"]:
        traverses.append((0.0, zone_h, W, zone_h))
    for x in xs:
        bord = x + larg_fixe if x == 0.0 else x
        traverses.append((bord, 0.0, bord, zone_h if f["impostes"] else H))
    if f["impostes"]:
        for x in xs:
            bord = x + larg_fixe if x == 0.0 else x
            traverses.append((bord, zone_h, bord, H))
    fixes = [{"cote": "fixe_g" if x == 0.0 else "fixe_d", "x": x, "w": larg_fixe} for x in xs]
    return {"W": W, "H": H, "zone_porte": {"x": x_porte, "w": zone_w, "h": zone_h}, "champs": champs,
            "vantaux": vantaux, "traverses": traverses, "ouverture_vers_lecteur": p["sens"] == "ext",
            "pl": calc["passage_libre"], "Hv": Hv, "fixes": fixes,
            "imposte": (H - zone_h) if f["impostes"] else 0.0, "liens": set(p.get("liens") or []),
            "traverses_int": list(p.get("traverses") or []), "geo_traverse": _geo_traverses(calc)}


# ------------------------------------------------------------------ primitives communes
def primitives(g: dict):
    """Liste de primitives indépendantes du rendu : ('rect', x,y,w,h, style) / ('line', x1,y1,x2,y2, style) / ('text', x,y,txt,taille,ancre)."""
    W, H = g["W"], g["H"]
    out = [("rect", 0, 0, W, H, "dormant"), ("rect", FACE_DORMANT, FACE_DORMANT, W - 2 * FACE_DORMANT,
                                             H - 2 * FACE_DORMANT, "dormant_int")]
    for t in g["traverses"]:
        out.append(("line", *t, "traverse"))
    for c in g["champs"]:
        m = FACE_DORMANT / 2 + 10
        out.append(("rect", c["x"] + m, c["y"] + m, c["w"] - 2 * m, c["h"] - 2 * m, "verre"))
    for v in g["vantaux"]:
        out.append(("rect", v["x"], v["y"], v["w"], v["h"], "vantail"))
        out.append(("rect", v["x"] + FACE_OUVRANT, v["y"] + FACE_OUVRANT, v["w"] - 2 * FACE_OUVRANT,
                    v["h"] - 2 * FACE_OUVRANT, "verre"))
        style = "ouverture" if g["ouverture_vers_lecteur"] else "ouverture_tirets"
        if v["charniere"] == "G":
            a, b, c = (v["x"], v["y"]), (v["x"], v["y"] + v["h"]), (v["x"] + v["w"], v["y"] + v["h"] / 2)
        else:
            a, b, c = (v["x"] + v["w"], v["y"]), (v["x"] + v["w"], v["y"] + v["h"]), (v["x"], v["y"] + v["h"] / 2)
        out += [("line", *a, *c, style), ("line", *b, *c, style)]
        if v["role"] == "service":
            hx = v["x"] + v["w"] - 90 if v["charniere"] == "G" else v["x"] + 90
            out.append(("line", hx, 1050 - 60, hx, 1050 + 60, "poignee"))
    # traverses intermédiaires (cote = axe depuis le bas du champ) et zones survolables de l'éditeur
    zones = [(c["x"], c["y"], c["w"], c["h"], c["champ"], FACE_DORMANT / 2 + 10) for c in g["champs"]]
    zones += [(v["x"], v["y"], v["w"], v["h"], v["champ"], FACE_OUVRANT) for v in g["vantaux"]]
    trs = list(g.get("traverses_int") or [])
    for i, t in enumerate(trs):
        for x, y, w, h, cid, m in zones:
            if cid != t["champ"]:
                continue
            c = t["cote"] if t.get("cote") is not None else h / 2
            yy = y + min(max(c, 0), h)
            out.append(("rect", x + m, yy - 25, w - 2 * m, 50, "traverse_int", ("tr", i)))
    # chaîne de cotes verticale dans le vitrage des champs à traverses : bas du champ -> traverses -> haut
    for x, y, w, h, cid, m in zones:
        lst = sorted(((t["cote"] if t.get("cote") is not None else h / 2), i) for i, t in enumerate(trs)
                     if t["champ"] == cid)
        if not lst:
            continue
        xc = x + w - m - 70
        bas = 0.0
        for c, i in lst:                         # segment sous la traverse i : le modifier déplace la traverse i
            out += _cote_v(y + bas, y + c, xc, f"{c - bas:.0f}", (f"seg{i}b", c - bas, False))
            bas = c
        c, i = lst[-1]                           # dernier segment : le modifier déplace la traverse du haut
        out += _cote_v(y + c, y + h, xc, f"{h - c:.0f}", (f"seg{i}t", h - c, False))
    geo = g.get("geo_traverse") or {}
    for x, y, w, h, cid, m in zones:
        if cid:
            out.append(("zone", x, y, w, h, cid, h, geo.get(cid)))
    # cotes (la clé identifie la cote éditable sur l'élévation de l'éditeur de position)
    off = max(W, H) * 0.10
    lies = g.get("liens") or set()
    out += _cote_h(0, W, -off, f"{W:.0f}", ("W", W, False))
    out += _cote_v(0, H, W + off, f"{H:.0f}", ("H", H, False))
    if g.get("imposte"):
        zh = g["zone_porte"]["h"]
        out += _cote_v(zh, H, W + off * 0.5, f"{g['imposte']:.0f}", ("Himp", g["imposte"], False))
    for fx in g.get("fixes") or []:
        out += _cote_h(fx["x"], fx["x"] + fx["w"], -off * 0.40, f"{fx['w']:.0f}", (fx["cote"], fx["w"], False))
    if g["vantaux"]:
        x0 = g["vantaux"][0]["x"]
        out += _cote_v(0, g["Hv"], x0 - off * 0.6, f"{g['Hv']:.0f}", ("Hv", g["Hv"], "Hv" in lies))
        for v in g["vantaux"]:
            k = "Wvs" if v["role"] == "service" else "Wvf"
            out += _cote_h(v["x"], v["x"] + v["w"], -off * 0.40, f"{v['w']:.0f}", (k, v["w"], "Wv" in lies))
        pl = g["pl"]
        cx = sum(v["x"] + v["w"] / 2 for v in g["vantaux"]) / len(g["vantaux"])
        # texte PL au milieu du plus grand volume de vitrage du vantail (évite les traverses)
        cotes = sorted(t["cote"] if t.get("cote") is not None else g["Hv"] / 2 for t in g.get("traverses_int") or []
                       if t["champ"] == g["vantaux"][0]["champ"])
        bornes = [0.0] + cotes + [g["Hv"]]
        lo, hi = max(zip(bornes, bornes[1:]), key=lambda b: b[1] - b[0])
        ypl = g["Hv"] * 0.28 if not cotes else lo + (hi - lo) * 0.35
        out.append(("text", cx, ypl, f"PL {pl['largeur']:.0f}", 0.035, "end", ("PLl", pl["largeur"], False)))
        out.append(("text", cx, ypl, f" x {pl['hauteur']:.0f}", 0.035, "start", ("PLh", pl["hauteur"], False)))
    # repères de coupe (catalogue de coupe LogiKal recalé sur la position) : ligne de coupe + numéro cerclé
    for r in g.get("coupes") or []:
        out.append(("repere", *r["a"], *r["b"], *r["label"], f"{r['n']}{'’' if r['prime'] else ''}", r["n"]))
    return out


def _cote_h(x1, x2, y, txt, cle=None):
    """cle = (nom, valeur, liée) : rend la cote éditable dans l'éditeur (attributs data-* du SVG)."""
    return [("line", x1, y, x2, y, "cote"), ("line", x1, y - 25, x1, y + 25, "cote"),
            ("line", x2, y - 25, x2, y + 25, "cote"), ("text", (x1 + x2) / 2, y + 30, txt, 0.03, "middle", cle)]


def _cote_v(y1, y2, x, txt, cle=None):
    return [("line", x, y1, x, y2, "cote"), ("line", x - 25, y1, x + 25, y1, "cote"),
            ("line", x - 25, y2, x + 25, y2, "cote"), ("text_v", x - 30, (y1 + y2) / 2, txt, 0.03, "middle", cle)]


def _bornes(prims):
    xs, ys = [], []
    for pr in prims:
        if pr[0] in ("rect", "zone"):
            xs += [pr[1], pr[1] + pr[3]]; ys += [pr[2], pr[2] + pr[4]]
        elif pr[0] == "line":
            xs += [pr[1], pr[3]]; ys += [pr[2], pr[4]]
        elif pr[0] == "repere":
            xs += [pr[1], pr[3], pr[5]]; ys += [pr[2], pr[4], pr[6]]
        elif pr[0] == "trait_coupe":
            xs += [pr[1], pr[3]]; ys += [pr[2], pr[4]]
        else:
            xs.append(pr[1]); ys.append(pr[2])
    return min(xs), min(ys), max(xs), max(ys)


STYLES_SVG = {
    "dormant": 'fill="#dde2e9" stroke="#051939" stroke-width="{w}"',
    "dormant_int": 'fill="#ffffff" stroke="#051939" stroke-width="{w}"',
    "vantail": 'fill="#dde2e9" stroke="#051939" stroke-width="{w}"',
    "verre": 'fill="#cfe3f7" stroke="#003c75" stroke-width="{w2}"',
    "traverse": 'stroke="#051939" stroke-width="{t}"',
    "ouverture": 'stroke="#003c75" stroke-width="{w}"',
    "ouverture_tirets": 'stroke="#003c75" stroke-width="{w}" stroke-dasharray="{d}"',
    "poignee": 'stroke="#051939" stroke-width="{t}" stroke-linecap="round"',
    "cote": 'stroke="#5b6b82" stroke-width="{w2}"',
    "traverse_int": 'fill="#dde2e9" stroke="#051939" stroke-width="{w}"',
}


COULEUR_COUPE = "#368f8b"


def _avec_coupes(calc: dict, g: dict) -> dict:
    from .coupes import coupes_position
    g["coupes"] = coupes_position(calc, g)["reperes"]
    return g


def svg(calc: dict, largeur_px: int | None = None, coupes: bool = False) -> str:
    """coupes=True : repères des coupes catalogue (cliquables dans l'éditeur : <g class="repere-coupe" data-coupe>)."""
    g = geometrie(calc)
    if coupes:
        _avec_coupes(calc, g)
    prims = primitives(g)
    x0, y0, x1, y1 = _bornes(prims)
    m = max(x1 - x0, y1 - y0) * 0.06
    x0 -= m; y0 -= m; x1 += m; y1 += m
    vw, vh = x1 - x0, y1 - y0
    s = max(vw, vh)
    w, w2, t, d = s * 0.0022, s * 0.0012, s * 0.006, s * 0.012
    els = []
    for pr in prims:
        if pr[0] == "rect":
            _, x, y, ww, hh, st = pr[:6]
            data = f' data-traverse="{pr[6][1]}"' if len(pr) > 6 else ""
            els.append(f'<rect x="{x:.1f}" y="{-(y + hh):.1f}" width="{max(ww,0):.1f}" height="{max(hh,0):.1f}" '
                       + STYLES_SVG[st].format(w=w, w2=w2, t=t, d=d) + data + "/>")
        elif pr[0] == "zone":
            _, x, y, ww, hh, cid, hc, geo = pr
            gt = f' data-marge="{geo[1]:.1f}" data-jeu="{geo[2]:.1f}"' if geo else ""
            els.append(f'<rect class="zone-champ" x="{x:.1f}" y="{-(y + hh):.1f}" width="{ww:.1f}" height="{hh:.1f}" '
                       f'fill="none" pointer-events="none" data-champ="{cid}" data-hauteur="{hc:.1f}"{gt}/>')
        elif pr[0] == "line":
            _, xa, ya, xb, yb, st = pr
            els.append(f'<line x1="{xa:.1f}" y1="{-ya:.1f}" x2="{xb:.1f}" y2="{-yb:.1f}" '
                       + STYLES_SVG[st].format(w=w, w2=w2, t=t, d=d) + "/>")
        elif pr[0] == "repere":
            _, xa, ya, xb, yb, lx, ly, txt, n = pr
            r, tk = s * 0.016, s * 0.012
            hz = abs(ya - yb) < abs(xa - xb)          # ligne de coupe horizontale : traits d'extrémité verticaux
            ticks = "".join(f'<line x1="{x - (0 if hz else tk):.1f}" y1="{-y - (tk if hz else 0):.1f}" '
                            f'x2="{x + (0 if hz else tk):.1f}" y2="{-y + (tk if hz else 0):.1f}" stroke-width="{t * 0.6:.1f}"/>'
                            for x, y in ((xa, ya), (xb, yb)))
            els.append(f'<g class="repere-coupe" data-coupe="{n}" stroke="{COULEUR_COUPE}" style="cursor:pointer">'
                       f'<title>Coupe {txt}</title>'
                       f'<line x1="{xa:.1f}" y1="{-ya:.1f}" x2="{xb:.1f}" y2="{-yb:.1f}" stroke-width="{w:.1f}" '
                       f'stroke-dasharray="{d * 1.4:.0f} {d * 0.5:.0f} {d * 0.15:.0f} {d * 0.5:.0f}"/>{ticks}'
                       f'<circle cx="{lx:.1f}" cy="{-ly:.1f}" r="{r:.1f}" fill="#ffffff" stroke-width="{w:.1f}"/>'
                       f'<text x="{lx:.1f}" y="{-ly + r * 0.42:.1f}" font-size="{r * 1.15:.0f}" text-anchor="middle" '
                       f'fill="{COULEUR_COUPE}" stroke="none" font-weight="600" '
                       f'font-family="Faktum, Arial, sans-serif">{txt}</text></g>')
        else:
            k, x, y, txt, taille, anc = pr[:6]
            cle = pr[6] if len(pr) > 6 else None
            fs = s * taille
            rot = f' transform="rotate(-90 {x:.1f} {-y:.1f})"' if k == "text_v" else ""
            data = (f' data-cote="{cle[0]}" data-valeur="{cle[1]:.2f}"' + (' data-liee="1"' if cle[2] else "")
                    if cle else "")
            els.append(f'<text x="{x:.1f}" y="{-y:.1f}" font-size="{fs:.0f}" text-anchor="{anc}" '
                       f'fill="#051939" font-family="Faktum, Arial, sans-serif"{rot}{data}>{txt}</text>')
    dim = f' width="{largeur_px}"' if largeur_px else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.1f} {-y1:.1f} {vw:.1f} {vh:.1f}"{dim}>'
            + "".join(els) + "</svg>")


def dessiner_pdf(c, calc: dict, x: float, y: float, w: float, h: float, coupes: bool = False, extra=None):
    """Dessine l'élévation dans le rectangle (x, y, w, h) d'un canvas reportlab (points) ; renvoie l'échelle (pt/mm).

    extra : primitives ajoutées (ex. ("trait_coupe", ax, ay, bx, by, lettre) des plans LogiKal).
    """
    from reportlab.lib.colors import HexColor
    g = geometrie(calc)
    if coupes:
        _avec_coupes(calc, g)
    prims = primitives(g)
    if extra:
        # traits de coupe : prolongés au-delà des cotes de l'élévation (lettres lisibles)
        bx0, by0, bx1, by1 = _bornes(prims)
        m = 0.025 * max(bx1 - bx0, by1 - by0)
        for e in extra:
            if e[0] == "trait_coupe":
                _, a, b, a2, b2, lettre = e
                e = (("trait_coupe", bx0 - m, b, bx1 + m, b2, lettre) if abs(b - b2) < abs(a - a2)
                     else ("trait_coupe", a, by0 - m, a2, by1 + m, lettre))
            prims.append(e)
    x0, y0, x1, y1 = _bornes(prims)
    sc = min(w / (x1 - x0), h / (y1 - y0))
    ox = x + (w - (x1 - x0) * sc) / 2 - x0 * sc
    oy = y + (h - (y1 - y0) * sc) / 2 - y0 * sc
    T = lambda a, b: (ox + a * sc, oy + b * sc)   # noqa: E731
    col = {"dormant": ("#dde2e9", "#051939"), "dormant_int": ("#ffffff", "#051939"),
           "vantail": ("#dde2e9", "#051939"), "verre": ("#cfe3f7", "#003c75"), "traverse_int": ("#dde2e9", "#051939")}
    for pr in prims:
        if pr[0] == "zone":
            continue
        if pr[0] == "rect":
            _, a, b, ww, hh, st = pr[:6]
            fill, stroke = col[st]
            c.setFillColor(HexColor(fill)); c.setStrokeColor(HexColor(stroke)); c.setLineWidth(0.5)
            xa, ya = T(a, b)
            c.rect(xa, ya, ww * sc, hh * sc, fill=1, stroke=1)
        elif pr[0] == "line":
            _, a, b, a2, b2, st = pr
            c.setStrokeColor(HexColor("#5b6b82" if st == "cote" else "#003c75" if "ouverture" in st else "#051939"))
            c.setLineWidth({"traverse": 1.2, "poignee": 2, "cote": 0.3}.get(st, 0.5))
            c.setDash(3, 2) if st == "ouverture_tirets" else c.setDash()
            c.line(*T(a, b), *T(a2, b2))
            c.setDash()
        elif pr[0] == "trait_coupe":
            _, a, b, a2, b2, lettre = pr
            c.setStrokeColor(HexColor("#051939")); c.setLineWidth(0.5)
            c.setDash([6, 2, 1, 2])
            c.line(*T(a, b), *T(a2, b2))
            c.setDash()
            hz = abs(b - b2) < abs(a - a2)
            c.setFillColor(HexColor("#051939")); c.setFont("Helvetica-Bold", 8)
            for xx, yy, s_ in ((a, b, -1), (a2, b2, 1)):
                px, py = T(xx, yy)
                c.setLineWidth(1.4)
                if hz:                                  # trait horizontal : lettre au-delà de chaque bout
                    c.line(px, py, px, py + 5)
                    (c.drawRightString if s_ < 0 else c.drawString)(px + s_ * 2, py - 2.8, lettre)
                else:
                    c.line(px, py, px + 5, py)
                    c.drawCentredString(px, py + (2.5 if s_ > 0 else -9), lettre)
        elif pr[0] == "repere":
            _, a, b, a2, b2, lx, ly, txt, _n = pr
            c.setStrokeColor(HexColor(COULEUR_COUPE)); c.setLineWidth(0.6)
            c.setDash([4, 1.5, 0.6, 1.5])
            c.line(*T(a, b), *T(a2, b2))
            c.setDash()
            hz = abs(b - b2) < abs(a - a2)
            for xx, yy in ((a, b), (a2, b2)):
                px, py = T(xx, yy)
                c.setLineWidth(1.2)
                c.line(px, py - 3, px, py + 3) if hz else c.line(px - 3, py, px + 3, py)
            px, py = T(lx, ly)
            c.setLineWidth(0.6); c.setFillColor(HexColor("#ffffff"))
            c.circle(px, py, 5.2, fill=1, stroke=1)
            c.setFillColor(HexColor(COULEUR_COUPE)); c.setFont("Helvetica-Bold", 6.5)
            c.drawCentredString(px, py - 2.3, txt)
        else:
            k, a, b, txt, taille, anc = pr[:6]
            c.setFillColor(HexColor("#051939")); c.setFont("Helvetica", 7)
            xa, ya = T(a, b)
            if k == "text_v":
                c.saveState(); c.translate(xa, ya); c.rotate(90); c.drawCentredString(0, 0, txt); c.restoreState()
            elif anc == "end":
                c.drawRightString(xa, ya, txt)
            elif anc == "start":
                c.drawString(xa, ya, txt)
            else:
                c.drawCentredString(xa, ya, txt)
    return sc


def dxf(calcs: list[dict]) -> str:
    """DXF R12 ASCII : une élévation par position, côte à côte, calques DORMANT/VANTAIL/VITRAGE/COTES/COUPES/TEXTE."""
    ents = []

    def line(x1, y1, x2, y2, layer):
        ents.append(f"0\nLINE\n8\n{layer}\n10\n{x1:.2f}\n20\n{y1:.2f}\n30\n0\n11\n{x2:.2f}\n21\n{y2:.2f}\n31\n0")

    def text(x, y, h, s, layer="TEXTE", rot=0, align=1):
        ents.append(f"0\nTEXT\n8\n{layer}\n10\n{x:.2f}\n20\n{y:.2f}\n30\n0\n40\n{h:.1f}\n1\n{s}\n50\n{rot}\n72\n{align}\n11\n{x:.2f}\n21\n{y:.2f}\n31\n0")

    calque = {"dormant": "DORMANT", "dormant_int": "DORMANT", "vantail": "VANTAIL", "verre": "VITRAGE",
              "traverse": "DORMANT", "ouverture": "OUVERTURE", "ouverture_tirets": "OUVERTURE",
              "poignee": "VANTAIL", "cote": "COTES", "traverse_int": "TRAVERSE"}
    dx = 0.0
    for calc in calcs:
        g = _avec_coupes(calc, geometrie(calc))
        prims = primitives(g)
        x0, y0, x1, y1 = _bornes(prims)
        ox = dx - x0
        for pr in prims:
            if pr[0] == "zone":
                continue
            if pr[0] == "rect":
                _, a, b, w, h, st = pr[:6]
                L = calque[st]
                a += ox
                line(a, b, a + w, b, L); line(a + w, b, a + w, b + h, L)
                line(a + w, b + h, a, b + h, L); line(a, b + h, a, b, L)
            elif pr[0] == "line":
                _, a, b, a2, b2, st = pr
                line(a + ox, b, a2 + ox, b2, calque[st])
            elif pr[0] == "repere":
                _, a, b, a2, b2, lx, ly, txt, _n = pr
                line(a + ox, b, a2 + ox, b2, "COUPES")
                text(lx + ox, ly, 60, txt.replace("’", "'"), "COUPES")
            else:
                k, a, b, txt, taille, anc = pr[:6]
                text(a + ox, b, 40, txt, "COTES", 90 if k == "text_v" else 0, {"start": 0, "end": 2}.get(anc, 1))
        p = calc["position"]
        text(dx + (x1 - x0) / 2, y1 + 150, 80, f"{p['repere']} - {p['serie']} {p['sens']} {p['figure']} - Qte {p['quantite']}")
        dx += (x1 - x0) + 1000
    return ("0\nSECTION\n2\nENTITIES\n"
            + "\n".join(ents) + "\n0\nENDSEC\n0\nEOF\n")
