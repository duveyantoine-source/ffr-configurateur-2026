"""Export Excel de l'affaire.

Format provisoire en attendant le gabarit fourni par Antoine : une feuille par vue (affaire, positions, nomenclature,
besoin matière, débit). Pour adopter le format cible, adapter FEUILLES (nom de feuille -> colonnes -> extraction).
Les références sont des liens hypertexte Docu Portal.
"""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .config import lien_docuportal
from .position import lignes

ENTETE = PatternFill("solid", fgColor="003C75")
BLANC = Font(color="FFFFFF", bold=True)
LIEN = Font(color="1A0DF4", underline="single")


def _feuille(wb, nom, colonnes, rangs, col_ref=None):
    ws = wb.create_sheet(nom)
    ws.append(colonnes)
    for c in ws[1]:
        c.fill, c.font = ENTETE, BLANC
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rangs:
        ws.append(r)
        if col_ref is not None and r[col_ref]:
            cell = ws.cell(row=ws.max_row, column=col_ref + 1)
            cell.hyperlink = lien_docuportal(r[col_ref])
            cell.font = LIEN
    for i, col in enumerate(colonnes, 1):
        largeur = max([len(str(col))] + [len(str(r[i - 1])) for r in rangs if i - 1 < len(r) and r[i - 1] is not None])
        ws.column_dimensions[get_column_letter(i)].width = min(60, max(9, largeur + 2))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def classeur(affaire) -> bytes:
    pr = affaire["projet"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Affaire"
    for k, v in (("Affaire", pr["nom"]), ("Référence", pr.get("reference")), ("Client", pr.get("client")),
                 ("Chargé d'études", pr.get("charge_etudes")), ("Date", affaire["date"]),
                 ("Nombre de positions", len(affaire["calculs"])),
                 ("Total coût de revient HT", affaire["total_cout_revient"]), ("Total offre HT", affaire["total_offre"]),
                 ("Achat matière conditionnée HT", affaire["matiere"]["total"]),
                 ("Chiffrage main d'œuvre / coefficient / vitrage", "activé" if affaire.get("chiffrage_mo") else "désactivé")):
        ws.append([k, v])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 32, 40

    rangs = []
    for c in affaire["calculs"]:
        p, co = c["position"], c["cout"]
        rangs.append([p["repere"], p["quantite"], p["serie"], p["sens"], p["figure"], c["figure"]["libelle"],
                      p["W"], p["H"], p["Hv"], p["Wvs"], p["Wvf"], p["din"], p["paumelles"], p.get("pack"),
                      p["vitrage"]["epaisseur"], round(c["passage_libre"]["largeur"]), round(c["passage_libre"]["hauteur"]),
                      c["poids"]["total_kg"], co["heures"], co["cout_revient"], co["prix_unitaire"], co["prix_total"],
                      " | ".join(c["alertes"])])
    _feuille(wb, "Positions", ["Repère", "Qté", "Série", "Sens", "Figure", "Libellé", "L [mm]", "H [mm]",
                               "H vantail", "L vantail service", "L semi-fixe", "DIN", "Paumelles/vtl", "Pack",
                               "Vitrage [mm]", "PL largeur", "PL hauteur", "Poids [kg]", "Heures", "Coût de revient unit.",
                               "Prix de vente unit.", "Prix total", "Alertes"], rangs)

    rangs = []
    for c in affaire["calculs"]:
        for x in lignes(c):
            rangs.append([c["position"]["repere"], x["champ"], x.get("type_champ"), x["cat"], x.get("ref"),
                          x.get("designation"), x.get("longueur"), " - ".join(f"{a}" for a in (x.get("coupe") or [])),
                          x.get("orientation"), x.get("largeur"), x.get("hauteur"), x.get("metres"), x["qte_pos"],
                          x["qte_tot"]])
    _feuille(wb, "Nomenclature", ["Position", "Champ", "Type champ", "Catégorie", "Référence", "Désignation",
                                  "Longueur [mm]", "Coupe [°]", "Orientation", "Largeur [mm]", "Hauteur [mm]",
                                  "Mètres", "Qté / position", "Qté totale"], rangs, col_ref=4)

    rangs = []
    for sec, items in affaire["matiere"]["sections"].items():
        for x in items:
            rangs.append([sec, x["ref"], x["designation"], x["conditionnement"], x["necessaire"], x["achete"],
                          x["unite"], x["prix_unitaire"], x["total"]])
    _feuille(wb, "Besoin matière", ["Section", "Référence", "Désignation", "Conditionnement", "Nécessaire",
                                    "Acheté", "Unité", "Prix U HT", "Total HT"], rangs, col_ref=1)

    _feuille(wb, "Remises", ["Groupe de remise", "Nb articles", "Montant brut HT", "Remise %", "Montant net HT",
                             "Articles"],
             [[g["groupe"], g["nb_articles"], g["brut"], g["remise_pct"], g["net"], ", ".join(g["articles"])]
              for g in affaire.get("groupes_remise") or []])

    rangs = []
    for pf in affaire["debit"]["profils"]:
        for i, b in enumerate(pf["barres"], 1):
            for pc in b["pieces"]:
                rangs.append([pf["ref"], i, b["longueur_barre"], pc["longueur"],
                              " / ".join(str(a) for a in (pc.get("coupe") or [])), pc.get("orientation"),
                              pc["repere"], pc["champ"], b["chute"]])
    _feuille(wb, "Débit", ["Référence", "Barre n°", "Longueur barre", "Longueur pièce", "Coupe", "Orientation",
                           "Position", "Champ", "Chute barre"], rangs, col_ref=0)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
