"""Documents PDF de l'affaire : offre, besoin matière, bons d'atelier, débit optimisé, plans d'élévation,
parclosage Unico et parclosage Presto (composants regroupés par épaisseur de vitrage).

Chaque référence article est un lien cliquable vers sa page Docu Portal.
"""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate,
                                PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)

from reportlab.platypus import Image as ImageRL

from . import catalogue as cat
from .config import config, lien_docuportal
from .coupes import chemin_png, coupes_position
from .elevation import dessiner_pdf
from .observations import RACINE

BLEU = HexColor("#003c75")
BLEU_ACTION = HexColor("#1a0df4")
ENCRE = HexColor("#051939")
GRIS = HexColor("#dde2e9")
GRIS_CLAIR = HexColor("#f3f7fb")
LOGO = str(RACINE / "web" / "assets" / "logo-forster.png")

S = {
    "titre": ParagraphStyle("titre", fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=ENCRE, spaceAfter=4),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=BLEU, spaceBefore=8, spaceAfter=4),
    "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=ENCRE, spaceBefore=6, spaceAfter=2),
    "txt": ParagraphStyle("txt", fontName="Helvetica", fontSize=8.5, leading=11, textColor=ENCRE),
    "petit": ParagraphStyle("petit", fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=ENCRE),
    "petit_d": ParagraphStyle("petit_d", fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=ENCRE, alignment=TA_RIGHT),
    "nota": ParagraphStyle("nota", fontName="Helvetica", fontSize=8, leading=10.5, textColor=ENCRE, spaceAfter=4),
    "bleu": ParagraphStyle("bleu", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=BLEU, spaceAfter=6),
    "th": ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=colors.white),
    "th_d": ParagraphStyle("th_d", fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=colors.white, alignment=TA_RIGHT),
}
NOTA_FAB = ("NOTA : il vous appartient de vérifier les plans et les annotations de cette étude réalisée selon les "
            "informations reçues avant l'utilisation du bon d'atelier et du débit optimisé. "
            "La société Forster décline toute responsabilité en cas d'erreur de débit.")
NOTA_OFFRE = ("NOTA : il vous appartient de vérifier le contenu et la conformité aux règlementations en vigueur de cette "
              "offre réalisée selon les informations reçues. La société Forster décline toute responsabilité après "
              "vérification et validation de l'offre par le client.")
DISPO = ("La disponibilité du matériel ainsi que vos conditions tarifaires et de livraison sont à vérifier auprès de "
         "l'Attachée Commerciale Interne (ACI) Forster avant toute commande.")


# ------------------------------------------------------------------ utilitaires
def nb(x, d=2):
    if x is None or x == "":
        return ""
    s = f"{float(x):,.{d}f}".replace(",", " ").replace(".", ",")
    return s


def eur(x):
    return "—" if x is None else nb(x, 2)


def ref_lien(ref, style="petit"):
    if not ref:
        return Paragraph("", S[style])
    url = lien_docuportal(ref)
    return Paragraph(f'<a href="{escape(url)}" color="#1a0df4"><u>{escape(str(ref))}</u></a>', S[style])


def ref_section(ref, taille=9 * mm, style="petit"):
    """Référence cliquable précédée de la petite image de section du profilé (comme les documents LogiKal)."""
    img = cat.image_section(ref)
    if not img:
        return ref_lien(ref, style)
    t = Table([[ImageRL(str(img), width=taille, height=taille), ref_lien(ref, style)]],
              colWidths=[taille + 1.5 * mm, None], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def P(txt, style="petit"):
    return Paragraph(escape(str(txt if txt is not None else "")).replace("\n", "<br/>"), S[style])


def tableau(entetes, lignes, largeurs, droites=(), zebra=True):
    th = [Paragraph(escape(h), S["th_d" if i in droites else "th"]) for i, h in enumerate(entetes)]
    data = [th] + lignes
    t = Table(data, colWidths=largeurs, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), BLEU), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LINEBELOW", (0, 1), (-1, -1), 0.25, GRIS)]
    if zebra:
        for i in range(2, len(data), 2):
            st.append(("BACKGROUND", (0, i), (-1, i), GRIS_CLAIR))
    for c in droites:
        st.append(("ALIGN", (c, 1), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(st))
    return t


class Elevation(Flowable):
    def __init__(self, calc, w, h, coupes=False):
        super().__init__()
        self.calc, self.width, self.height, self.coupes = calc, w, h, coupes

    def draw(self):
        dessiner_pdf(self.canv, self.calc, 0, 0, self.width, self.height, coupes=self.coupes)


def planche_coupes(calc, W, h_cellule, colonnes=4):
    """Coupes catalogue de la position, toutes à la même échelle, avec numéro et références (liens Docu Portal)."""
    cp = coupes_position(calc)
    lst = cp["liste"]
    out = [P("Coupes de principe issues du catalogue de coupe LogiKal (dessins à échelle commune) ; "
             "les numéros renvoient aux repères de l'élévation, « ’ » = vue symétrique.", "nota")]
    out += [P("Nota : " + n, "nota") for n in cp["notes"]]
    if not lst:
        return out
    cw = W / colonnes - 4 * mm
    hi = h_cellule - 12 * mm
    k = min(min(cw / (c["largeur_mm"] * mm), hi / (c["hauteur_mm"] * mm)) for c in lst)
    cellules = []
    for c in lst:
        img = chemin_png(c)
        titre = f"<b>Coupe {c['n']}</b>" + (f" — repères {c['n']} et {c['n']}’ (symétrique)" if c["symetrique"] and c["normale"]
                                             else f" — repère {c['n']}’ : vue symétrique de ce dessin" if c["symetrique"] else "")
        refs = " · ".join(f'<a href="{escape(lien_docuportal(r["ref"]))}" color="#1a0df4">{escape(r["ref"])}</a>' if r["ref"]
                          else escape(r["code"]) for r in c["refs"])
        dessin = (ImageRL(str(img), width=c["largeur_mm"] * mm * k, height=c["hauteur_mm"] * mm * k)
                  if img.exists() else P("(dessin non disponible)"))
        cellules.append([dessin, Paragraph(titre, S["petit"]), Paragraph(refs, S["petit"])])
    lignes = []
    for i in range(0, len(cellules), colonnes):
        rang = cellules[i:i + colonnes] + [["", "", ""]] * (colonnes - len(cellules[i:i + colonnes]))
        t = Table([[x[0] for x in rang], [x[1] for x in rang], [x[2] for x in rang]], colWidths=[W / colonnes] * colonnes,
                  rowHeights=[hi + 2 * mm, None, None])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, 0), "BOTTOM"), ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                               ("VALIGN", (0, 1), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("LINEBELOW", (0, -1), (-1, -1), 0.25, GRIS)]))
        lignes.append(KeepTogether([t, Spacer(1, 2 * mm)]))
    return out + lignes


class BarreDebit(Flowable):
    """Représentation d'une barre : pièces en bleu, chute en gris."""

    def __init__(self, barre, w, kerf):
        super().__init__()
        self.b, self.width, self.height, self.kerf = barre, w, 9 * mm, kerf

    def draw(self):
        c, L = self.canv, self.b["longueur_barre"]
        k = self.width / L
        c.setStrokeColor(ENCRE); c.setLineWidth(0.4)
        c.setFillColor(GRIS); c.rect(0, 0, self.width, 6 * mm, fill=1)
        x = 0.0
        for p in self.b["pieces"]:
            w = p["longueur"] * k
            c.setFillColor(HexColor("#cfe3f7")); c.rect(x, 0, w, 6 * mm, fill=1)
            c.setFillColor(ENCRE); c.setFont("Helvetica", 6)
            if w > 22:
                c.drawCentredString(x + w / 2, 3.6 * mm, f"{nb(p['longueur'], 1)}")
                c.drawCentredString(x + w / 2, 1.2 * mm, f"{p['repere']} {p.get('orientation') or ''}"[:max(3, int(w / 3.2))])
            x += w + self.kerf * k
        c.setFont("Helvetica", 6); c.setFillColor(ENCRE)
        if self.b["chute"] > 0:
            c.drawRightString(self.width - 2, 7 * mm, f"chute {nb(self.b['chute'], 0)} mm"
                              + (" (réutilisable)" if self.b["chute_reutilisable"] else ""))


class Document(BaseDocTemplate):
    def __init__(self, buf, titre, affaire, paysage=False):
        ps = landscape(A4) if paysage else A4
        super().__init__(buf, pagesize=ps, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=30 * mm,
                         bottomMargin=20 * mm, title=f"{titre} - {affaire['projet']['nom']}", author=config()["societe"])
        self.titre, self.affaire = titre, affaire
        fr = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate(id="p", frames=[fr], onPage=self._cadre, pagesize=ps)])

    def _cadre(self, c, doc):
        W, H = doc.pagesize
        pr = self.affaire["projet"]
        c.saveState()
        try:
            c.drawImage(LOGO, 15 * mm, H - 20 * mm, width=42 * mm, height=7.2 * mm, mask="auto")
        except Exception:
            c.setFont("Helvetica-Bold", 16); c.setFillColor(BLEU); c.drawString(15 * mm, H - 18 * mm, "forster")
        c.setFillColor(ENCRE); c.setFont("Helvetica-Bold", 12)
        c.drawString(65 * mm, H - 17 * mm, self.titre)
        c.setFont("Helvetica", 8)
        c.drawRightString(W - 15 * mm, H - 13 * mm, f"Date : {self.affaire['date']}")
        c.drawRightString(W - 15 * mm, H - 17 * mm, f"Affaire : {pr['nom']}")
        if pr.get("reference"):
            c.drawRightString(W - 15 * mm, H - 21 * mm, f"Référence : {pr['reference']}")
        c.setStrokeColor(BLEU); c.setLineWidth(0.8); c.line(15 * mm, H - 24 * mm, W - 15 * mm, H - 24 * mm)
        c.setStrokeColor(GRIS); c.setLineWidth(0.5); c.line(15 * mm, 14 * mm, W - 15 * mm, 14 * mm)
        c.setFont("Helvetica", 7); c.setFillColor(ENCRE)
        cfg = config()
        c.drawString(15 * mm, 10 * mm, f"soft FFR | {cfg['adresse']} | {cfg['site']}")
        c.drawString(15 * mm, 6.5 * mm, f"Document édité par : {cfg['societe']} le {self.affaire['date']} "
                                        f"sous la référence : {pr.get('reference') or pr['nom']}")
        c.drawRightString(W - 15 * mm, 6.5 * mm, f"Page {doc.page}")
        c.restoreState()


def _construire(titre, affaire, histoire, paysage=False):
    buf = io.BytesIO()
    Document(buf, titre, affaire, paysage).build(histoire)
    return buf.getvalue()


# ------------------------------------------------------------------ offre
def offre(affaire, interne=True):
    pr, cfg = affaire["projet"], config()
    h = [Spacer(1, 4 * mm), P(f"Compte client : {pr.get('client') or ''}", "txt"), Spacer(1, 3 * mm),
         Paragraph("VOS CONTACTS :", S["bleu"]),
         P(f"Chargé d'études : {pr.get('charge_etudes') or ''}\nACI (commandes) :\nResponsable de secteur :", "txt"),
         Spacer(1, 6 * mm), Paragraph("Offre de prix", S["titre"]), P(f"Affaire : {pr['nom']}", "txt"),
         Spacer(1, 4 * mm),
         Paragraph("Merci de prendre connaissance des annotations sur chaque plan PDF.", S["bleu"]),
         P("Cette offre prévoit la fourniture et la fabrication des châssis décrits ci-après selon les systèmes Forster.", "txt"),
         Spacer(1, 2 * mm),
         P("Cette offre ne prévoit pas :\n- la pose et les raccordements à la structure ;\n- les vitrages et panneaux "
           "composés sauf mention contraire ;\n- les finitions et traitement de surface ;\n- les divers renforts et "
           "raidisseurs si nécessaire.", "txt"),
         Spacer(1, 3 * mm), Paragraph(escape(DISPO), S["bleu"]), P(NOTA_OFFRE, "nota"),
         P("Toute la documentation technique est accessible sur le Docu Portal Forster : chaque référence de ce "
           "document est un lien direct vers sa fiche.", "nota"),
         P("Validité de l'offre : 1 mois\nCette offre est rédigée en euros hors taxes.", "txt"),
         Spacer(1, 3 * mm), Paragraph(escape(cfg["societe"]), S["bleu"]), PageBreak()]
    W = A4[0] - 30 * mm
    larg = [22 * mm, 14 * mm, 42 * mm, W - 22 * mm - 14 * mm - 42 * mm - 44 * mm, 22 * mm, 22 * mm]
    lignes = []
    for c in affaire["calculs"]:
        p = c["position"]
        desc = c["description"]
        lignes.append([P(p["repere"]), P(f"{p['quantite']} Pce"), Elevation(c, 40 * mm, 46 * mm),
                       Paragraph(escape(desc).replace("\n", "<br/>").replace("châssis", "<b>châssis", 1)
                                 .replace(".<br/>", ".</b><br/>", 1), S["petit"]),
                       P(eur(c["cout"]["prix_unitaire"]), "petit_d"), P(eur(c["cout"]["prix_total"]), "petit_d")])
    h.append(tableau(["Position", "Quantité", "Vue extérieure", "Description", "Prix [EUR]", "Total [EUR]"],
                     lignes, larg, droites=(4, 5)))
    tot = affaire["total_offre"]
    h += [Spacer(1, 4 * mm),
          Table([["Total HT", eur(tot) + " EUR"], ["TVA 20 %", eur(tot * 0.2) + " EUR"],
                 ["Total TTC", eur(tot * 1.2) + " EUR"]], colWidths=[40 * mm, 40 * mm], hAlign="RIGHT",
                style=TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
                                  ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("LINEABOVE", (0, 0), (-1, 0), 0.8, BLEU)]))]
    if interne:
        h += [PageBreak(), Paragraph("Analyse du coût de revient — document interne", S["titre"]),
              P((f"Taux horaire {eur(affaire['couts']['taux_horaire'])} EUR/h · coefficient de vente "
                 f"{nb(affaire['couts']['coef_vente'], 2)} · remise matière {nb(affaire['couts']['remise_matiere_pct'], 1)} % · "
                 if affaire.get("chiffrage_mo") else
                 "Chiffrage main d'œuvre / coefficient / vitrage désactivé (coût matière seul, coefficient 1) · ")
                + "profilés chiffrés au mètre net majoré du taux de chute du débit optimisé de l'affaire.", "nota")]
        grp = affaire.get("groupes_remise") or []
        if grp:
            h += [Paragraph("Remises par groupe d'articles", S["h3"]),
                  tableau(["Groupe", "Articles", "Brut [EUR]", "Remise", "Net [EUR]"],
                          [[P(g["groupe"]), P(g["nb_articles"], "petit_d"), P(eur(g["brut"]), "petit_d"),
                            P(f"{nb(g['remise_pct'], 1)} %", "petit_d"), P(eur(g["net"]), "petit_d")] for g in grp],
                          [30 * mm, 20 * mm, 30 * mm, 20 * mm, 30 * mm], droites=(1, 2, 3, 4)), Spacer(1, 3 * mm)]
        cles = ["profilés", "joints", "quincaillerie", "accessoires", "vitrage", "main d'œuvre"]
        lg = []
        for c in affaire["calculs"]:
            d = c["cout"]["detail"]
            lg.append([P(c["position"]["repere"]), P(c["position"]["quantite"], "petit_d")]
                      + [P(eur(d.get(k, 0)), "petit_d") for k in cles]
                      + [P(eur(c["cout"]["cout_revient"]), "petit_d"), P(eur(c["cout"]["prix_unitaire"]), "petit_d")])
        lg.append([P("Total affaire", "petit"), P("")] + [P("")] * len(cles)
                  + [P(eur(affaire["total_cout_revient"]), "petit_d"), P(eur(affaire["total_offre"]), "petit_d")])
        w = (W - 22 * mm - 10 * mm) / 8
        h.append(tableau(["Position", "Qté", "Profilés", "Joints", "Quinc.", "Access.", "Vitrage", "M.O.",
                          "Coût de revient unit.", "Prix de vente unit."], lg, [22 * mm, 10 * mm] + [w] * 8, droites=tuple(range(1, 10))))
        manq = sorted({r for c in affaire["calculs"] for r in c["cout"]["prix_manquants"]})
        if manq:
            h += [Spacer(1, 3 * mm), P("Prix manquants (comptés à 0) : " + ", ".join(manq), "nota")]
        h += [Spacer(1, 3 * mm), P(f"Achat matière conditionnée (besoin matière) : {eur(affaire['matiere']['total'])} EUR "
                                   f"— à comparer à la matière incluse dans les coûts de revient.", "nota")]
    return _construire("Offre de prix", affaire, h)


# ------------------------------------------------------------------ besoin matière
def besoin_matiere(affaire):
    m = affaire["matiere"]
    W = A4[0] - 30 * mm
    h = [Paragraph("Besoin matière", S["titre"]), P(f"Nom affaire : {affaire['projet']['nom']}", "txt"),
         Spacer(1, 2 * mm), Paragraph(escape(DISPO), S["bleu"]), P(NOTA_OFFRE, "nota")]
    larg = [28 * mm, 34 * mm, W - 28 * mm - 34 * mm - 22 * mm * 3 - 18 * mm, 22 * mm, 18 * mm, 22 * mm, 22 * mm]
    for sec, items in m["sections"].items():
        if not items:
            continue
        lg = []
        for x in items:
            lg.append([P(x["conditionnement"]), ref_section(x["ref"], 11 * mm) if sec == "Profilés" else ref_lien(x["ref"]),
                       P(x["designation"]),
                       P(f"{nb(x['necessaire'], 2)} {x['unite']}", "petit_d"),
                       P(f"{nb(x.get('taux_chute', 0) * 100, 1)} %" if "taux_chute" in x else "", "petit_d"),
                       P(eur(x["prix_unitaire"]), "petit_d"), P(eur(x["total"]), "petit_d")])
        lg.append([P(""), P(""), P("Somme", "petit"), P(""), P(""), P(""), P(eur(m["totaux"][sec]), "petit_d")])
        h += [Paragraph(sec, S["h2"]),
              tableau(["Quantité / Unité", "Numéro", "Description", "Nécessaire", "Chute", "Prix U [EUR]", "Total [EUR]"],
                      lg, larg, droites=(3, 4, 5, 6))]
    h += [Spacer(1, 3 * mm), Table([["Total matière", eur(m["total"]) + " EUR"]], colWidths=[50 * mm, 40 * mm],
                                   hAlign="RIGHT", style=TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica-Bold", 9),
                                                                     ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                                                                     ("LINEABOVE", (0, 0), (-1, 0), 0.8, BLEU)]))]
    if m["vitrages"]:
        lg = [[P(v["repere"]), P(v["champ"]), P(v["qte"], "petit_d"), P(nb(v["largeur"], 0), "petit_d"),
               P(nb(v["hauteur"], 0), "petit_d"), P(nb(v["surface"], 2), "petit_d"), P(v["designation"])] for v in m["vitrages"]]
        h += [Paragraph("Remplissages", S["h2"]),
              tableau(["Position", "Champ", "Qté", "Largeur [mm]", "Hauteur [mm]", "Surface [m²]", "Description"], lg,
                      [24 * mm, 14 * mm, 12 * mm, 24 * mm, 24 * mm, 24 * mm, W - 122 * mm], droites=(2, 3, 4, 5)),
              P(f"Surface totale : {nb(m['surface_vitrage'], 2)} m²", "nota")]
    if m["alertes"]:
        h += [Paragraph("Points à vérifier", S["h2"])] + [P("• " + a, "nota") for a in m["alertes"]]
    return _construire("Besoin matière", affaire, h)


# ------------------------------------------------------------------ bons d'atelier
TITRES_CHAMP = {"dormant": "Dormant", "porte": "Porte", "fixe": "Fixe"}


def bons_atelier(affaire):
    W = A4[0] - 30 * mm
    h = [P(NOTA_FAB, "nota")]
    for i, c in enumerate(affaire["calculs"]):
        p = c["position"]
        if i:
            h.append(PageBreak())
        info = Table([[Paragraph(f"<b>Position : {escape(p['repere'])}</b>", S["txt"]),
                       P("Vue extérieure", "txt")],
                      [P(f"Quantité : {p['quantite']} Pce", "txt"), P(f"Poids position : {nb(c['poids']['total_kg'], 1)} kg "
                                                                      f"({nb(c['poids']['remplissages_kg'], 1)} kg remplissages / "
                                                                      f"{nb(c['poids']['profiles_kg'], 1)} kg profilés)", "txt")],
                      [P(f"Série : {c['description'].splitlines()[1].replace('Système : ', '')}", "txt"),
                       P(f"Taille : {nb(p['W'], 0)} x {nb(p['H'], 0)} mm", "txt")],
                      [P(f"Figure : {p['figure']} — {c['figure']['libelle']}", "txt"),
                       P(f"Ouverture : {'intérieure' if p['sens'] == 'int' else 'extérieure'} DIN {p['din']} · "
                         f"PL {nb(c['passage_libre']['largeur'], 0)} x {nb(c['passage_libre']['hauteur'], 0)}", "txt")]],
                     colWidths=[W * 0.5, W * 0.5])
        info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        h += [Paragraph(f"Position {escape(p['repere'])}", S["h2"]), info, Spacer(1, 2 * mm),
              Elevation(c, W, 70 * mm, coupes=True), Spacer(1, 2 * mm)]
        for a in c["alertes"]:
            h.append(P("⚠ " + a, "nota"))
        h.append(CondPageBreak(60 * mm))
        h.append(Paragraph("Coupes", S["h3"]))
        h += planche_coupes(c, W, 58 * mm, colonnes=3)
        for cid, pcs in c["champs"].items():
            t = c["types_champs"].get(cid, "")
            mult = max((x.get("mult") or 1) for x in pcs) if pcs else 1
            h.append(CondPageBreak(30 * mm))
            h.append(Paragraph(f"{TITRES_CHAMP.get(t, t.capitalize())} — champ {cid}"
                               + (f" (× {mult})" if mult > 1 else ""), S["h3"]))
            prof = [x for x in pcs if x["cat"] in ("profile", "parclose")]
            if prof:
                lg = [[P(f"{x.get('qte', 1):g} Pce"), ref_section(x["ref"], 8 * mm), P(x["designation"]),
                       P(nb(x["longueur"], 1), "petit_d"),
                       P(" - ".join(f"{a}°" for a in (x.get("coupe") or [])), "petit"),
                       P(f"{x.get('orientation') or ''}/{x.get('n') or ''}".strip("/"), "petit")] for x in prof]
                h.append(tableau(["Quantité", "Numéro", "Description", "Longueur [mm]", "Coupe", "Orient. / N°"], lg,
                                 [16 * mm, 32 * mm, W - 16 * mm - 32 * mm - 24 * mm - 26 * mm - 20 * mm, 24 * mm, 26 * mm, 20 * mm],
                                 droites=(3,)))
            vit = [x for x in pcs if x["cat"] == "vitrage"]
            if vit:
                lg = [[P(f"{x.get('qte', 1):g} Pce"), P(nb(x["largeur"], 0), "petit_d"), P(nb(x["hauteur"], 0), "petit_d"),
                       P(nb(x["surface"], 2), "petit_d"), P(x["designation"])] for x in vit]
                h.append(tableau(["Vitrage", "Largeur [mm]", "Hauteur [mm]", "Surface [m²]", "Description"], lg,
                                 [16 * mm, 24 * mm, 24 * mm, 24 * mm, W - 88 * mm], droites=(1, 2, 3)))
            for catg, titre in (("ferrure", "Ferrure"), ("accessoire", "Accessoires")):
                lst = [x for x in pcs if x["cat"] == catg]
                if lst:
                    lg = [[P(f"{x.get('qte', 1):g} pce"), ref_lien(x["ref"]), P(x["designation"]),
                           P(x.get("origine", ""))] for x in lst]
                    h.append(tableau([titre, "Numéro", "Description", "Origine"], lg,
                                     [16 * mm, 26 * mm, W - 16 * mm - 26 * mm - 30 * mm, 30 * mm]))
            jts = [x for x in pcs if x["cat"] == "joint"]
            if jts:
                lg = [[P(f"{nb(x['metres'], 2)} m"), ref_lien(x["ref"]), P(x["designation"])] for x in jts]
                h.append(tableau(["Joints", "Numéro", "Description"], lg, [16 * mm, 26 * mm, W - 42 * mm]))
    return _construire("Bon d'atelier", affaire, h)


# ------------------------------------------------------------------ débit optimisé
def debit(affaire):
    d = affaire["debit"]
    prm = d["params"]
    W = A4[0] - 30 * mm
    h = [P(NOTA_FAB, "nota"), Paragraph("Chutes restantes", S["h2"])]
    lg = []
    for pr in d["profils"]:
        from collections import Counter
        for L, n in sorted(Counter(pr["chutes_restantes"]).items(), reverse=True):
            lg.append([ref_lien(pr["ref"]), P(pr["designation"]), P(n, "petit_d"), P(nb(L, 0), "petit_d")])
    h.append(tableau(["Numéro", "Description", "Quantité", "Longueur [mm]"], lg or [[P("—"), P(""), P(""), P("")]],
                     [30 * mm, W - 30 * mm - 40 * mm, 18 * mm, 22 * mm], droites=(2, 3)))
    h.append(Paragraph("Synthèse", S["h2"]))
    lg = [[ref_section(pr["ref"], 8 * mm), P(pr["designation"]), P(f"{pr['nb_barres']} x {pr['longueur_barre']:.0f}", "petit_d"),
           P(pr["nb_pieces"], "petit_d"), P(nb(pr["metres_necessaires"], 2), "petit_d"),
           P(f"{nb(pr['taux_chute'] * 100, 1)} %", "petit_d")] for pr in d["profils"]]
    h.append(tableau(["Numéro", "Description", "Barres", "Pièces", "Nécessaire [m]", "Chutes"], lg,
                     [32 * mm, W - 32 * mm - 26 * mm - 14 * mm - 24 * mm - 16 * mm, 26 * mm, 14 * mm, 24 * mm, 16 * mm],
                     droites=(2, 3, 4, 5)))
    for pr in d["profils"]:
        titre = Paragraph(f'forster <a href="{escape(lien_docuportal(pr["ref"]))}" color="#1a0df4"><u>{escape(pr["ref"])}</u></a>'
                          f" — {escape(pr['designation'])}", S["h2"])
        img = cat.image_section(pr["ref"])
        if img:
            titre = Table([[ImageRL(str(img), width=16 * mm, height=16 * mm), titre]], colWidths=[19 * mm, W - 19 * mm],
                          style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        h += [PageBreak(), titre,
              P(f"{pr['nb_barres']} Pce à {pr['longueur_barre']:.0f} mm · chutes {nb(pr['taux_chute'] * 100, 1)} % · "
                f"chutes utilisables ≥ {prm['chute_reutilisable']:.0f} mm · épaisseur lame de scie {prm['trait_scie']:g} mm · "
                f"chute d'extrémité {prm['chute_extremite']:g} mm", "nota")]
        # regroupe les barres identiques
        groupes = []
        for b in pr["barres"]:
            sig = tuple((p["longueur"], p["repere"], p.get("orientation")) for p in b["pieces"])
            for g in groupes:
                if g[0] == sig:
                    g[1] += 1
                    break
            else:
                groupes.append([sig, 1, b])
        for sig, n, b in groupes:
            lg = [[P(""), P(p.get("orientation") or ""), P(nb(p["longueur"], 1), "petit_d"),
                   P(" / ".join(f"{a}°" for a in (p.get("coupe") or []))), P(f"{p['repere']} (champ {p['champ']})")]
                  for p in b["pieces"]]
            bloc = [P(f"{n} barres identiques" if n > 1 else "1 barre", "h3"),
                    BarreDebit(b, W, prm["trait_scie"]), Spacer(1, 1 * mm),
                    tableau(["", "Orientation", "Longueur [mm]", "Coupe", "Position / champ"], lg,
                            [8 * mm, 24 * mm, 26 * mm, 30 * mm, W - 88 * mm], droites=(2,), zebra=False),
                    Spacer(1, 3 * mm)]
            h.append(KeepTogether(bloc))
    return _construire("Débit optimisé", affaire, h)


# ------------------------------------------------------------------ plans
def plans(affaire):
    Wp, Hp = landscape(A4)
    W = Wp - 30 * mm
    h = []
    for i, c in enumerate(affaire["calculs"]):
        p = c["position"]
        if i:
            h.append(PageBreak())
        ferr = {}
        for pcs in c["champs"].values():
            for x in pcs:
                if x["cat"] == "ferrure":
                    k = x["ref"]
                    ferr.setdefault(k, [0, x["designation"]])
                    ferr[k][0] += (x.get("qte") or 1) * (x.get("mult") or 1)
        vit = [x for pcs in c["champs"].values() for x in pcs if x["cat"] == "vitrage"]
        droite = [Paragraph(f"Pos. {escape(p['repere'])}, quantité : {p['quantite']}", S["h2"]),
                  P(f"Commande : {affaire['projet']['nom']}", "txt"),
                  P(c["description"], "petit"), Spacer(1, 3 * mm), Paragraph("Ferrures", S["h3"])]
        droite += [Table([[P(f"{q:g}x"), ref_lien(r), P(d)] for r, (q, d) in ferr.items()] or [[P("—")]],
                         colWidths=[10 * mm, 24 * mm, 56 * mm],
                         style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1),
                                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))]
        droite += [Paragraph("Remplissages", S["h3"])] + [
            P(f"{x.get('mult', 1)}x {x['designation']} — {nb(x['largeur'], 0)} x {nb(x['hauteur'], 0)} mm, "
              f"{nb(x['surface'], 2)} m²") for x in vit]
        if c["alertes"]:
            droite += [Paragraph("À vérifier", S["h3"])] + [P("⚠ " + a) for a in c["alertes"]]
        t = Table([[Elevation(c, W - 95 * mm, Hp - 60 * mm, coupes=True), droite]], colWidths=[W - 92 * mm, 92 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        h += [t, P("ÉLÉVATION VUE EXTÉRIEURE — schéma de principe, cotes hors tout dormant en mm ; "
                   "repères de coupe : voir page suivante", "petit")]
        if coupes_position(c)["liste"]:
            h += [PageBreak(), Paragraph(f"Pos. {escape(p['repere'])} — coupes", S["h2"])]
            h += planche_coupes(c, W, (Hp - 75 * mm) / 2, colonnes=4)
    return _construire("Plans — élévations", affaire, h, paysage=True)


# ------------------------------------------------------------------ parclosage (une série par PDF)
BOUTONS_PARCLOSE = ("906.579F.ND",)


def _refs_parclosage(c):
    """Composants de parclosage de la position : parclose, joints de vitrage et pont de feuillure retenus
    (tableaux Forster data/parclosage.json ou choix manuel) + boutons de fixation des parcloses."""
    ret = (c.get("parclosage") or {}).get("retenue") or {}
    refs = set(BOUTONS_PARCLOSE) | {ret.get(k) for k in ("parclose", "joint_int", "joint_ext", "pont_feuillure") if ret.get(k)}
    roles = cat.vitrages()[c["position"]["serie"]]["roles"]
    return refs | set(roles.values())   # références standard conservées si l'épaisseur est hors tableau


def parclosage(affaire, serie):
    """Bon de parclosage d'une série, regroupé par épaisseur de vitrage : récapitulatif des composants
    (parcloses débitées, joints de vitrage, ponts de feuillure, boutons) puis détail par position et par champ."""
    W = A4[0] - 30 * mm
    calculs = [c for c in affaire["calculs"] if c["position"]["serie"] == serie]
    nom_serie = {"unico": "forster unico", "presto": "forster presto"}.get(serie, serie)
    h = [Paragraph(f"Parclosage {escape(nom_serie)}", S["titre"]), P(NOTA_FAB, "nota")]
    if not calculs:
        h.append(P(f"Aucune position {nom_serie} retenue pour les documents de cette affaire.", "txt"))
        return _construire(f"Parclosage {serie.capitalize()}", affaire, h)
    par_ep = {}
    for c in calculs:
        par_ep.setdefault(float(c["position"]["vitrage"]["epaisseur"]), []).append(c)
    h.append(P("Épaisseurs de vitrage de l'affaire : " + ", ".join(f"{e:g} mm" for e in sorted(par_ep))
               + ". Quantités = quantité par champ × nombre de champs identiques × quantité de la position.", "txt"))
    for k, ep in enumerate(sorted(par_ep)):
        if k:
            h.append(PageBreak())
        h.append(Paragraph(f"Vitrage {ep:g} mm", S["h2"]))
        rets = {}
        for c in par_ep[ep]:
            r = (c.get("parclosage") or {}).get("retenue") or {}
            if r.get("parclose"):
                cle = (r["parclose"], r.get("joint_ext"), r.get("joint_int"), r.get("pont_feuillure"))
                rets.setdefault(cle, []).append(c["position"]["repere"])
            else:
                h.append(P(f"⚠ {c['position']['repere']} : aucune parclose des tableaux Forster pour {ep:g} mm, "
                           "références de l'export standard conservées, à vérifier.", "nota"))
        for (pc, je, ji, pf), reps in rets.items():
            h.append(P(f"Parclose {pc} · joint extérieur {je} · joint intérieur {ji}"
                       + (f" · pont de feuillure {pf}" if pf else "") + f" — positions {', '.join(reps)}", "nota"))
        recap, coupes, detail = {}, {}, []
        for c in par_ep[ep]:
            p, q = c["position"], c["position"]["quantite"]
            refs = _refs_parclosage(c)
            for cid, pcs in c["champs"].items():
                vit = [x for x in pcs if x["cat"] == "vitrage"]
                comp = [x for x in pcs if x["cat"] == "parclose" or (x.get("ref") in refs and x["cat"] != "profile")]
                if not vit and not any(x["cat"] == "parclose" for x in comp):
                    continue
                mult = max((x.get("mult") or 1) for x in pcs) if pcs else 1
                for x in comp:
                    m = (x.get("mult") or 1) * q
                    r = recap.setdefault(x["ref"], {"designation": x.get("designation", ""), "pce": 0.0, "m": 0.0,
                                                    "cat": x["cat"]})
                    if x["cat"] == "parclose":
                        n = (x.get("qte") or 1) * m
                        r["pce"] += n
                        r["m"] += n * float(x["longueur"]) / 1000
                        cle = (x["ref"], float(x["longueur"]), tuple(x.get("coupe") or ()))
                        coupes[cle] = coupes.get(cle, 0) + n
                    elif x["cat"] == "joint":
                        r["m"] += (x.get("metres") or 0) * m
                    else:
                        r["pce"] += (x.get("qte") or 1) * m
                detail.append((p, cid, c["types_champs"].get(cid, ""), mult, vit, comp))
        lg = []
        for ref, r in sorted(recap.items(), key=lambda kv: ({"parclose": 0, "joint": 1}.get(kv[1]["cat"], 2), kv[0])):
            qte = (f"{r['pce']:g} pce · {nb(r['m'], 2)} m" if r["cat"] == "parclose"
                   else f"{nb(r['m'], 2)} m" if r["cat"] == "joint" else f"{r['pce']:g} pce")
            lg.append([ref_section(ref, 8 * mm) if r["cat"] == "parclose" else ref_lien(ref), P(r["designation"]),
                       P(qte, "petit_d")])
        h += [Paragraph("Récapitulatif des composants", S["h3"]),
              tableau(["Numéro", "Description", "Quantité"], lg, [36 * mm, W - 36 * mm - 36 * mm, 36 * mm], droites=(2,))]
        if coupes:
            lg = [[ref_lien(ref), P(nb(L, 1), "petit_d"), P(" - ".join(f"{a}°" for a in cp)), P(f"{n:g}", "petit_d")]
                  for (ref, L, cp), n in sorted(coupes.items(), key=lambda kv: (kv[0][0], -kv[0][1]))]
            h += [Paragraph("Liste de coupe des parcloses (toutes positions)", S["h3"]),
                  tableau(["Numéro", "Longueur [mm]", "Coupe", "Pièces"], lg, [36 * mm, 30 * mm, 30 * mm, 24 * mm],
                          droites=(1, 3))]
        h.append(Paragraph("Détail par position et par champ", S["h3"]))
        for p, cid, t, mult, vit, comp in detail:
            bloc = [Paragraph(f"<b>{escape(p['repere'])}</b> × {p['quantite']} — "
                                f"{escape(TITRES_CHAMP.get(t, t.capitalize()))} champ {escape(str(cid))}"
                                + (f" (× {mult})" if mult > 1 else ""), S["txt"])]
            lg = []
            for x in vit:
                lg.append([P(f"{x.get('qte', 1):g} Pce"), P("vitrage"), P(x["designation"]),
                           P(f"{nb(x['largeur'], 0)} x {nb(x['hauteur'], 0)}", "petit_d"), P("")])
            for x in comp:
                if x["cat"] == "parclose":
                    lg.append([P(f"{x.get('qte', 1):g} Pce"), ref_lien(x["ref"]), P(x["designation"]),
                               P(nb(x["longueur"], 1), "petit_d"),
                               P(" - ".join(f"{a}°" for a in (x.get("coupe") or [])) + f" {x.get('orientation') or ''}")])
                elif x["cat"] == "joint":
                    lg.append([P(f"{nb(x['metres'], 2)} m"), ref_lien(x["ref"]), P(x["designation"]), P(""), P("")])
                else:
                    lg.append([P(f"{x.get('qte', 1):g} pce"), ref_lien(x["ref"]), P(x["designation"]), P(""), P("")])
            bloc.append(tableau(["Quantité", "Numéro", "Description", "Long. / cotes [mm]", "Coupe / orient."], lg,
                                [18 * mm, 26 * mm, W - 18 * mm - 26 * mm - 30 * mm - 28 * mm, 30 * mm, 28 * mm],
                                droites=(3,)))
            h += [KeepTogether(bloc), Spacer(1, 2 * mm)]
    return _construire(f"Parclosage {serie.capitalize()}", affaire, h)


def parclosage_unico(affaire):
    return parclosage(affaire, "unico")


def parclosage_presto(affaire):
    return parclosage(affaire, "presto")


DOCUMENTS = {
    "offre": ("Offre", offre),
    "matiere": ("Besoin matiere", besoin_matiere),
    "bons": ("Bons d'atelier", bons_atelier),
    "debit": ("Debit optimise", debit),
    "plans": ("Plans", plans),
    "parclosage_unico": ("Parclosage Unico", parclosage_unico),
    "parclosage_presto": ("Parclosage Presto", parclosage_presto),
}
