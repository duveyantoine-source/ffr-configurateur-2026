"""Packs de quincaillerie pour les solutions classées (CR2 / CR3…), source « Serrure pour solution special V6.xlsx ».

Chaque bloc de 6 colonnes de la feuille « Batimat eff » décrit une configuration :
  - critères (série, classement, verrouillage, contrôle d'accès, organe extérieur, anti-panique) en oui/non
  - titre et descriptif
  - articles du vantail principal (colonnes 0-2) et du vantail secondaire (colonnes 3-5),
    avec des groupes selon la hauteur de feuillure du vantail « (haut. feuil.) 1893-2172 »
  - notes (dimensions maxi, informations complémentaires)
Sortie : data/packs_quincaillerie.json
"""
from __future__ import annotations

import json
import re

import openpyxl

from .observations import RACINE

SOURCE = RACINE / "sources/quincaillerie/Serrure pour solution special V6.xlsx"
FEUILLE = "Batimat eff"
RE_HAUT = re.compile(r"\(haut\. feuil\.\)\s*(\d+)\s*-\s*(\d+)")


def _oui(v):
    return str(v).strip().lower() == "oui"


def lire_blocs():
    ws = openpyxl.load_workbook(SOURCE, read_only=True, data_only=True)[FEUILLE]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    ncol = max(len(r) for r in rows)
    rows = [r + [None] * (ncol - len(r)) for r in rows]
    debuts = [c for c in range(ncol) if rows[0][c] == "Configuration des fiches"]
    packs = []
    for c in debuts:
        crit, groupe, i = {}, None, 1
        # --- critères
        while i < len(rows):
            lab, val = rows[i][c], rows[i][c + 1]
            if isinstance(lab, str) and " / " in lab and len(lab) > 60:
                break
            if lab is not None and val is None:
                groupe = str(lab).strip()
                crit.setdefault(groupe, [])
            elif lab is not None and groupe:
                if _oui(val):
                    crit[groupe].append(str(lab).strip())
            i += 1
        i += 1
        titre = rows[i][c]
        sous_titre = rows[i + 1][c]
        i += 2
        desc = []
        while i < len(rows) and rows[i][c] != "Vantail principal":
            if rows[i][c]:
                desc.append(str(rows[i][c]).strip())
            i += 1
        i += 1
        principal, secondaire, notes = [], [], []
        grp_p = grp_s = None
        while i < len(rows):
            lab = rows[i][c]
            if isinstance(lab, str) and lab.startswith("Dim max"):
                break
            for cols, liste, cle in (((c, c + 1, c + 2), principal, "p"), ((c + 3, c + 4, c + 5), secondaire, "s")):
                l, ref, q = (rows[i][k] for k in cols)
                if l is None and ref is None:
                    continue
                l = str(l).strip() if l else ""
                m = RE_HAUT.search(l)
                if m:
                    g = [int(m.group(1)), int(m.group(2))]
                    if cle == "p":
                        grp_p = g
                    else:
                        grp_s = g
                elif l.lower().startswith(("kit de fixation", "paumelles")):
                    if cle == "p":
                        grp_p = None
                    else:
                        grp_s = None
                liste.append({"libelle": l, "ref": None if ref in (None, "-") else str(ref).strip(),
                              "qte": q, "hauteur_feuillure": grp_p if cle == "p" else grp_s})
            i += 1
        while i < len(rows) and i < 140:
            if rows[i][c]:
                notes.append(str(rows[i][c]).strip())
            i += 1
        packs.append({"id": f"{FEUILLE}:{c}", "titre": titre, "sous_titre": sous_titre, "criteres": crit,
                      "descriptif": desc, "vantail_principal": principal, "vantail_secondaire": secondaire,
                      "notes": notes})
    return packs


if __name__ == "__main__":
    packs = lire_blocs()
    (RACINE / "data/packs_quincaillerie.json").write_text(json.dumps(packs, ensure_ascii=False, indent=1))
    for p in packs:
        print(p["titre"], p["criteres"].get("Classement"), p["criteres"].get("Type de sortie"),
              len(p["vantail_principal"]), len(p["vantail_secondaire"]))
