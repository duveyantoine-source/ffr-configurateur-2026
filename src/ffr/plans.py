"""Page de plan façon LogiKal : cartouche, élévation repérée, coupe horizontale et coupe(s) verticale(s) cotées.

Les coupes sont celles des plans LogiKal de la position type (data/plans.json, outils/plans_logikal.py) : dessin à
l'échelle avec interruptions dans les remplissages. Les cotes qui dépendent des dimensions sont effacées du dessin et
réécrites ici : leurs extrémités (mm, position type) sont recalées sur la position chiffrée comme les repères de coupe
(coupes._recaler : distance conservée près des profilés, proportionnelle au milieu des zones), la valeur affichée est
la distance recalée. Les cotes de profilés (< 200 mm) restent celles du dessin.
"""
from __future__ import annotations

import json
from functools import lru_cache
from xml.sax.saxutils import escape

from .coupes import _bornes_x, _bornes_y, _geo_reference, _recaler
from .observations import RACINE

FICHIER = RACINE / "data" / "plans.json"


@lru_cache(maxsize=1)
def donnees() -> dict:
    if not FICHIER.exists():
        return {}
    return json.loads(FICHIER.read_text(encoding="utf-8"))


def gabarit(p: dict) -> dict | None:
    return ((donnees().get(p["serie"]) or {}).get("gabarits") or {}).get(f"{p['serie']}|{p['sens']}|{p['figure']}")


def texte_cote(v: float) -> str:
    v = round(v, 1)
    return f"{v:.0f}" if abs(v - round(v)) < 0.05 else f"{v:.1f}".replace(".", ",")


def plan_position(calc: dict, g: dict | None = None) -> dict | None:
    """{"traits": [(ax, ay, bx, by, lettre)], "coupes": [...], "notes": [...]} ou None sans plan LogiKal."""
    from . import catalogue as cat
    from .elevation import geometrie
    p = calc["position"]
    gab = gabarit(p)
    if not gab:
        return None
    g = g or geometrie(calc)
    gr = _geo_reference(calc, gab)
    rx, cx = _bornes_x(gr), _bornes_x(g)
    ry, cy = _bornes_y(gr), _bornes_y(g)
    W, H = g["W"], g["H"]
    notes = []
    inverse = bool(p.get("din")) and p["din"] != cat.din_defaut(p["figure"])
    if inverse:
        # coupes dessinées en DIN catalogue : on recale sur la position vue en symétrique
        cx = [W - x for x in reversed(cx)]
        notes.append("DIN inversée par rapport au plan type : coupe horizontale à lire en symétrique "
                     "(côtés paumelles et serrure échangés), cotes recalculées pour la position.")
    if p.get("traverses"):
        notes.append("Traverses intermédiaires : non représentées sur les coupes verticales.")
    d = 0.03 * max(W, H)
    traits = []
    for r in gab["reperes"]:
        if r["sens"] == "v":                                   # trait vertical -> coupe verticale
            x = _recaler(r["coord"], rx, cx)
            x = W - x if inverse else x
            traits.append((x, -d, x, H + d, r["lettre"]))
        else:
            y = _recaler(r["coord"], ry, cy)
            traits.append((-d, y, W + d, y, r["lettre"]))
    coupes = []
    for c in gab["coupes"]:
        ref, cur = (rx, cx) if c["sens"] == "h" else (ry, cy)
        cotes = []
        for k in c["cotes"]:
            if k["r1"] is None:                     # cote du plan type non située : effacée, pas réécrite
                continue
            # extrémités à ±1 mm d'une borne (le plan type arrondit : 2036,5 pour 2037) : calées sur la borne
            r1, r2 = (min(ref, key=lambda b: abs(b - r)) if min(abs(b - r) for b in ref) <= 1.0 else r
                      for r in (k["r1"], k["r2"]))
            v = _recaler(r2, ref, cur) - _recaler(r1, ref, cur)
            cotes.append(dict(k, valeur=round(v, 1), txt=texte_cote(v)))
        coord = next((r["coord"] for r in gab["reperes"] if r["lettre"] in c["lettres"]), 0)
        coupes.append(dict(c, cotes=cotes, coord=coord))
    return {"traits": traits, "coupes": coupes, "notes": notes, "W_type": gab["W"], "H_type": gab["H"]}


# ------------------------------------------------------------------ dessin reportlab
def _ferrures_remplissages(calc):
    ferr, vit = {}, []
    for pcs in calc["champs"].values():
        for x in pcs:
            if x["cat"] == "ferrure":
                f = ferr.setdefault(x["ref"], [0, x["designation"]])
                f[0] += (x.get("qte") or 1) * (x.get("mult") or 1)
            elif x["cat"] == "vitrage":
                vit.append(x)
    return ferr, vit


def _client(pr):
    c = pr.get("client")
    if isinstance(c, dict):
        return c.get("societe") or c.get("nom") or ""
    return c or ""


def dessiner_page(c, calc, affaire, x0, y0, W, H):
    """Une page de plan dans le rectangle (x0, y0, W, H) du canvas (points)."""
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Table, TableStyle

    from . import documents as D
    from .config import lien_docuportal
    from .elevation import dessiner_pdf

    p, pr = calc["position"], affaire["projet"]
    pl = plan_position(calc)
    ENCRE = D.ENCRE
    serie = f"FFR {p['serie'].capitalize()}"

    # ---- en-tête (haut gauche)
    c.setFillColor(ENCRE)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(x0, y0 + H - 4 * mm, f"Pos. {p['repere']}, Quantité : {p['quantite']}")
    c.setFont("Helvetica", 7.5)
    desc = calc["description"].split("\n")[0].strip().rstrip(".")
    for i, t in enumerate((f"Commande : {pr['nom']}", f"Série : {serie} — {desc}", "Vue extérieure")):
        c.drawString(x0, y0 + H - (8.5 + 3.6 * i) * mm, t)
    haut = y0 + H - 20 * mm                     # sous l'en-tête

    # ---- bas : liste ferrures / remplissages (gauche) + cartouche (droite)
    hb = 42 * mm
    wc = 112 * mm
    cart_x = x0 + W - wc
    # ---- zone centrale : élévation + coupe horizontale à gauche, coupes verticales à droite
    zone_y0 = y0 + hb + 4 * mm
    zone_h = haut - zone_y0
    # coupes horizontales empilées du bas vers le haut dans l'ordre des hauteurs de coupe (imposte au-dessus)
    hz = sorted((k for k in pl["coupes"] if k["sens"] == "h"), key=lambda k: k["coord"]) if pl else []
    vt = [k for k in pl["coupes"] if k["sens"] == "v"] if pl else []
    gap = 6 * mm
    # facteur commun pour toutes les coupes (même échelle, comme sur le plan type) : coupes horizontales sous
    # l'élévation, coupes verticales en colonne à droite, sur toute la hauteur utile
    lh = max((k["l_pt"] for k in hz), default=0)
    lv = sum(k["l_pt"] for k in vt)
    f = (W - gap * len(vt)) / (lh + lv) if lh + lv else 1.0
    if hz:
        f = min(f, zone_h * 0.6 / sum(k["h_pt"] for k in hz))
    if vt:
        f = min(f, zone_h / max(k["h_pt"] for k in vt))
    wr = lv * f + gap * len(vt)
    wl = W - wr
    h_hz = sum(k["h_pt"] for k in hz) * f + (3 * mm if hz else 0)
    # élévation
    ew, eh = wl, zone_h - h_hz - 6 * mm
    traits = [("trait_coupe", *t) for t in (pl["traits"] if pl else [])]
    sc = dessiner_pdf(c, calc, x0, haut - eh, ew, eh, extra=traits)
    c.setFillColor(ENCRE); c.setFont("Helvetica-Bold", 7)
    c.drawString(x0, haut - eh - 4 * mm, "ÉLÉVATION VUE EXTÉRIEURE")
    # coupes
    ech_coupes = None
    ybas = zone_y0
    for k in hz:
        _image_coupe(c, k, x0, ybas, f)
        ybas += k["h_pt"] * f
    xv = x0 + W - wr + gap
    for k in vt:
        _image_coupe(c, k, xv, haut - k["h_pt"] * f, f)
        xv += k["l_pt"] * f + gap
    pts = [k["pt_par_mm"] for k in (hz + vt) if k.get("pt_par_mm")]
    if pts:
        ech_coupes = 1 / (sorted(pts)[len(pts) // 2] * f / (72 / 25.4))

    # ---- ferrures / remplissages / notes
    ferr, vit = _ferrures_remplissages(calc)
    wlst = W - wc - 4 * mm
    notes = (pl["notes"] if pl else []) + [f"À vérifier : {a}" for a in calc.get("alertes") or []]
    # liste ajustée à la place disponible : corps 7,5 -> 6 pt, puis ferrures sur deux colonnes
    for taille, deux in ((7.5, False), (6.5, False), (6.5, True), (5.5, True), (5, True)):
        st = ParagraphStyle("pl", fontName="Helvetica", fontSize=taille, leading=taille * 1.22, textColor=ENCRE)
        lf = [Paragraph(f'{q:g}x <a href="{escape(lien_docuportal(r))}" color="#1a0df4">{escape(r)}</a> '
                        f"{escape(d or '')}", st) for r, (q, d) in ferr.items()] or [Paragraph("—", st)]
        lv = [Paragraph(f"{x.get('mult', 1)}x {escape(x['designation'])} — {D.nb(x['largeur'], 0)} x "
                        f"{D.nb(x['hauteur'], 0)} mm", st) for x in vit] or [Paragraph("—", st)]
        lv += [Paragraph("Nota : " + escape(n), st) for n in notes]
        tf = [Paragraph("<b>Ferrures</b>", st)]
        if deux:
            m = (len(lf) + 1) // 2
            cols, larg = [tf + lf[:m], [Paragraph("&nbsp;", st)] + lf[m:]], [0.34, 0.34, 0.32]
        else:
            cols, larg = [tf + lf], [0.55, 0.45]
        cols.append([Paragraph("<b>Remplissages</b>", st)] + lv)
        t = Table([cols], colWidths=[wlst * k for k in larg])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 0)]))
        _, th = t.wrapOn(c, wlst, hb)
        if th <= hb:
            break
    t.drawOn(c, x0, y0 + hb - th)

    # ---- cartouche
    _cartouche(c, cart_x, y0, wc, hb, calc, affaire, serie, sc, ech_coupes)


def _image_coupe(c, k, x, y, f):
    """Coupe k (PNG, cotes effacées) au facteur f, coin bas gauche (x, y), et réécriture des cotes."""
    from reportlab.lib.colors import HexColor
    w, h = k["l_pt"] * f, k["h_pt"] * f
    img = RACINE / k["png"]
    if img.exists():
        c.drawImage(str(img), x, y, width=w, height=h, mask=None)
    c.setFillColor(HexColor("#051939"))
    for q in k["cotes"]:
        tx0, tt, tx1, tb = q["texte"]
        cx, cy = x + (tx0 + tx1) / 2 * f, y + h - (tt + tb) / 2 * f
        taille = max(3.2, q["taille"] * f)
        c.setFont("Helvetica", taille)
        c.saveState()
        c.translate(cx, cy)
        if q["rot"]:
            c.rotate(90)
        c.drawCentredString(0, -taille * 0.36, q["txt"])
        c.restoreState()


def _cartouche(c, x, y, w, h, calc, affaire, serie, sc, ech_coupes):
    from reportlab.lib.units import mm

    from . import documents as D
    p, pr = calc["position"], affaire["projet"]
    c.saveState()
    c.setStrokeColor(D.ENCRE); c.setLineWidth(0.6)
    c.rect(x, y, w, h)
    wl = 38 * mm                                   # colonne logo / série
    c.line(x + wl, y, x + wl, y + h)
    try:
        c.drawImage(D.LOGO, x + 3 * mm, y + h - 11 * mm, width=32 * mm, height=5.5 * mm, mask="auto")
    except Exception:
        c.setFont("Helvetica-Bold", 14); c.setFillColor(D.BLEU); c.drawString(x + 3 * mm, y + h - 10 * mm, "forster")
    c.setFillColor(D.ENCRE)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(x + 3 * mm, y + 10 * mm, serie)
    c.setFont("Helvetica", 5.5)
    c.drawString(x + 3 * mm, y + 5.5 * mm, "Plan de principe, à valider")
    c.drawString(x + 3 * mm, y + 3 * mm, "avant fabrication")
    ech_el = 1 / (sc / (72 / 25.4)) if sc else None
    lignes = [("Position", p["repere"]), ("Quantité", str(p["quantite"])), ("Date", affaire["date"]),
              ("Chargé d'études", pr.get("charge_etudes") or ""),
              ("Échelle élévation", f"1:{ech_el:.0f}" if ech_el else "—"),
              ("Échelle coupes", f"1:{ech_coupes:.1f}".replace(".", ",") if ech_coupes else "—"),
              ("Étude réalisée pour", _client(pr) or pr["nom"]), ("Affaire", pr.get("reference") or pr["nom"])]
    hl = h / len(lignes)
    for i, (k, v) in enumerate(lignes):
        yy = y + h - (i + 1) * hl
        if i:
            c.line(x + wl, yy + hl, x + w, yy + hl)
        c.setFont("Helvetica", 6); c.drawString(x + wl + 2 * mm, yy + hl * 0.32, k)
        c.setFont("Helvetica-Bold", 7.5)
        v = str(v)
        while v and c.stringWidth(v, "Helvetica-Bold", 7.5) > w - wl - 32 * mm:
            v = v[:-2] + "…" if len(v) > 2 else ""
        c.drawString(x + wl + 28 * mm, yy + hl * 0.3, v)
    c.restoreState()
