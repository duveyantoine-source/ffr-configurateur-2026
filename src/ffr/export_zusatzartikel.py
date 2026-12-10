"""Export « Zusatzartikel » (articles additionnels, import LogiKal) — gabarit
sources/export/2020 - Import - EN - Zusatzartikel.xlsx.

Colonnes (feuille Tabelle1, ordre imposé) :
  A Article Number | B Lenght [mm] | C Quantity | D Per Meter | E Extension | F Colour
  G Formula (Element Width | Fixed Length | Bar) | H Location (Bottom, Top, Left, Right, Left+Right,
  Left+Right+Top, Free, Perimeter, Not Bottom, Not Top, Not Right, Not Left)
  I/J Primary Angles 1/2 | K/L Secondary Angles 1/2 | M Price
  N Formula 2 (Area) (Element Height | Fixed Height) | O Length 2 (Area) | P Assembly Name

Règles de remplissage (sortie moteur -> ligne) :
  profilé / parclose : longueur de coupe, Fixed Length, Location selon orientation, angles = coupe,
                       Per Meter = 1, prix au mètre
  joint              : Lenght = mètres × 1000, Quantity 1, Fixed Length, Per Meter = 1, prix au mètre
  accessoire/ferrure : Lenght 0, Quantity = quantité, Fixed Length, prix unitaire
  vitrage (option)   : article de surface : largeur en B (Fixed Length), hauteur en O (Fixed Height)
  Assembly Name      : repère de la position.
"""
from __future__ import annotations

import argparse
import json
from collections import OrderedDict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .moteur import calculer
from .observations import RACINE

ENTETES = ["Article Number", "Lenght [mm]", "Quantity", "Per Meter", "Extension", "Colour", "Formula",
           "Location", "Primary Angles 1", "Primary Angles 2", "Secondary Angles 1", "Secondary Angles 2",
           "Price", "Formula 2 (Area)", "Length 2 (Area)", "Assembly Name"]
FORMULES = ["Element Width", "Fixed Length", "Bar"]
LOCATIONS = ["Bottom", "Top", "Left", "Right", "Left+Right", "Left+Right+Top", "Free", "Perimeter",
             "Not Bottom", "Not Top", "Not Right", "Not Left"]
FORMULES_2 = ["Element Height", "Fixed Height"]
LOCATION_ORIENTATION = {"H": "Top", "B": "Bottom", "G": "Left", "D": "Right"}


def _articles():
    return json.loads((RACINE / "data/articles.json").read_text())


def _num_article(ref, art, format_ref):
    if format_ref == "catalogue" and art and art.get("catalogue"):
        return art["catalogue"]
    return ref


def lignes_position(res, repere, format_ref="ref", couleur=None, vitrages=False,
                    ref_vitrage="VITRAGE", regrouper=True):
    """Transforme le résultat de moteur.calculer en lignes Zusatzartikel (dicts clé = entête)."""
    arts = _articles()
    lignes = OrderedDict()

    def ajouter(cle, ligne, qte):
        if regrouper and cle in lignes:
            lignes[cle]["Quantity"] += qte
        else:
            ligne["Quantity"] = qte
            lignes[cle if regrouper else len(lignes)] = ligne

    for champ in res["champs"].values():
        for p in champ:
            mult = p.get("mult", 1) or 1
            if p["cat"] == "vitrage":
                if not vitrages:
                    continue
                l = {"Article Number": ref_vitrage, "Lenght [mm]": p["largeur"], "Formula": "Fixed Length",
                     "Location": "Free", "Formula 2 (Area)": "Fixed Height", "Length 2 (Area)": p["hauteur"],
                     "Colour": None, "Assembly Name": repere}
                ajouter(("V", p["largeur"], p["hauteur"]), l, p.get("qte", 1) * mult)
                continue
            art = arts.get(p["ref"])
            prix = art.get("prix") if art else None
            au_metre = bool(art and art.get("unite_prix") == "Mètre")
            base = {"Article Number": _num_article(p["ref"], art, format_ref), "Formula": "Fixed Length",
                    "Price": prix, "Colour": couleur if p["cat"] in ("profile", "parclose") else None,
                    "Assembly Name": repere}
            if p["cat"] in ("profile", "parclose"):
                a1, a2 = (p.get("coupe") or [None, None])
                l = dict(base, **{"Lenght [mm]": round(p["longueur"], 1), "Per Meter": 1,
                                  "Location": LOCATION_ORIENTATION.get((p.get("orientation") or "")[:1], "Free")
                                  if p.get("orientation") != "Ha" else "Free",
                                  "Primary Angles 1": a1, "Primary Angles 2": a2})
                ajouter(("P", p["ref"], l["Lenght [mm]"], l["Location"], a1, a2), l, p.get("qte", 1) * mult)
            elif p["cat"] == "joint":
                l = dict(base, **{"Lenght [mm]": round(p["metres"] * 1000), "Per Meter": 1, "Location": "Free"})
                if regrouper:  # un joint = une ligne cumulée en longueur
                    k = ("J", p["ref"])
                    if k in lignes:
                        lignes[k]["Lenght [mm]"] += l["Lenght [mm]"] * mult
                        continue
                    l["Lenght [mm]"] *= mult
                    ajouter(k, l, 1)
                else:
                    ajouter(None, l, mult)
            else:  # accessoire, ferrure
                l = dict(base, **{"Lenght [mm]": 0, "Location": "Free", "Per Meter": 1 if au_metre else None})
                q = p.get("qte", 1) * mult
                ajouter(("A", p["ref"]), l, int(q) if float(q).is_integer() else q)
    return list(lignes.values())


def ecrire(lignes, chemin):
    """Écrit le classeur au format du gabarit (Tabelle1 + listes Tabelle2 + validations)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Tabelle1"
    ws.append(ENTETES)
    for l in lignes:
        ws.append([l.get(h) for h in ENTETES])
    gras = Font(bold=True)
    for c in ws[1]:
        c.font = gras
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.fill = PatternFill("solid", fgColor="D9D9D9")
    ws.row_dimensions[1].height = 30
    for col in "ABCDEFGHIJKLMNOP":
        ws.column_dimensions[col].width = 23.3
    ws.freeze_panes = "B2"
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 13).number_format = "0.00"

    t2 = wb.create_sheet("Tabelle2")
    t2.append(["Formula", "Location", "Formula 2"])
    for i in range(max(len(FORMULES), len(LOCATIONS), len(FORMULES_2))):
        t2.append([FORMULES[i] if i < len(FORMULES) else None, LOCATIONS[i] if i < len(LOCATIONS) else None,
                   FORMULES_2[i] if i < len(FORMULES_2) else None])
    for f, rng in (("=Tabelle2!$A$2:$A$4", "G2:G1048576"), ("=Tabelle2!$B$2:$B$13", "H2:H1048576"),
                   ("=Tabelle2!$C$2:$C$3", "N2:N1048576")):
        dv = DataValidation(type="list", formula1=f, allow_blank=True)
        dv.add(rng)
        ws.add_data_validation(dv)
    wb.save(chemin)
    return chemin


def verifier_liens(pos, tol=0.5):
    """Contrôle W/H/Wv/Hv contre les liens du gabarit (sans fixe latéral : Wv = W - c ; sans imposte : Hv = H - c)."""
    from .moteur import regles
    g = regles()[0][f"{pos['serie']}|{pos['sens']}|{pos['figure']}"]
    wv = pos["Wvs"] + pos.get("Wvf", 0)
    err = []
    for cle, val, base in (("Wv", wv, pos["W"]), ("Hv", pos["Hv"], pos["H"])):
        lien = g.get("liens", {}).get(cle)
        if lien and abs(val - (base - lien["c"])) > tol:
            err.append(f"{pos.get('repere', '?')} : {cle} = {val} incohérent, attendu {lien['formule']} = {base - lien['c']}")
    return err


def exporter(positions, chemin, **options):
    """positions : liste de dicts {repere, serie, sens, figure, W, H, Hv, Wvs, Wvf?, paumelles?, sans?, qte?}"""
    erreurs = [e for pos in positions for e in verifier_liens(pos)]
    if erreurs:
        raise ValueError("; ".join(erreurs))
    toutes = []
    for pos in positions:
        res = calculer(pos["serie"], pos["sens"], pos["figure"], pos["W"], pos["H"], pos["Hv"], pos["Wvs"],
                       pos.get("Wvf", 0), paumelles=pos.get("paumelles", 3), sans=tuple(pos.get("sans", ())))
        lp = lignes_position(res, pos.get("repere", res["gabarit"]), **options)
        q = pos.get("qte", 1)
        if q != 1:
            for l in lp:
                l["Quantity"] *= q
        toutes += lp
    return ecrire(toutes, chemin)


def main():
    ap = argparse.ArgumentParser(description="Export Zusatzartikel (import LogiKal) depuis un fichier de positions JSON")
    ap.add_argument("positions", help="JSON : liste de positions (voir exporter())")
    ap.add_argument("-o", "--sortie", default="zusatzartikel.xlsx")
    ap.add_argument("--format-ref", choices=["ref", "catalogue"], default="ref")
    ap.add_argument("--couleur")
    ap.add_argument("--vitrages", action="store_true")
    ap.add_argument("--detail", action="store_true", help="une ligne par pièce, sans regroupement")
    a = ap.parse_args()
    pos = json.loads(Path(a.positions).read_text())
    print(exporter(pos, a.sortie, format_ref=a.format_ref, couleur=a.couleur, vitrages=a.vitrages,
                   regrouper=not a.detail))


if __name__ == "__main__":
    main()
