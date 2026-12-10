"""Lecture des exports LogiKal (texte issu de `pdftotext -layout`).

Produit, pour chaque position d'un bon d'atelier :
  - en-tête (série, dimensions, poids, matériau)
  - champs : dormant, portes (vantaux), fixes
  - pièces : profilés, parcloses, vitrages, ferrures, joints, accessoires

Usage : python -m ffr.parse_logikal <bon.txt> > positions.json
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field, asdict

NUM = r"\d{1,3}(?: \d{3})*(?:,\d+)?"


def num(s: str) -> float:
    return float(s.replace(" ", "").replace(",", "."))


RE_POSITION = re.compile(r"^Position:\s+(.+?)\s*$")
RE_QTE = re.compile(r"^Quantité:\s+(\d+) Pce")
RE_SERIE = re.compile(r"^Série:\s+(.+?)(?:\s{2,}|$)")
RE_TAILLE = re.compile(rf"^Taille:\s+({NUM}) x ({NUM}) mm")
RE_POIDS = re.compile(rf"Poids position \(sans accessoires\):\s+({NUM})")
RE_MATERIAU = re.compile(r"^Matériau:\s+(.+?)\s*$")
RE_SUITE = re.compile(r"^Suite de la position (.+?)\s*$")

# en-têtes de champ : "1: Porte 1 vantail intérieur - Sens d'ouverture DIN L - Hauteur poignée: 1 050 mm ..."
#                     "2: Volume fixeVitré de l'intérieur"  /  "1,3: Volume fixe... (Données par champ, 2 Totalité des champs)"
RE_CHAMP = re.compile(r"^(\d+(?:,\d+)*): (.+?)\s*$")
RE_VANTAIL = re.compile(rf"Vantail:\s+(\d+\.\d+)\s+Poids:\s+({NUM}) kg\s+Taille:\s+({NUM}) x ({NUM}) mm")
RE_VANTAIL_SUITE = re.compile(rf"^\s+(\d+\.\d+)\s+({NUM}) kg\s+({NUM}) x ({NUM}) mm")
RE_POIDS_FIXE = re.compile(rf"^Poids:\s+({NUM}) kg")
RE_JEU = re.compile(rf"Porte:\s+({NUM}) mm")
RE_RACCORD = re.compile(r"^Raccord au sol:\s+(.+?)\s*$")

SECTIONS = {"Profilés": "profile", "parcloses": "parclose", "Vitrage": "vitrage",
            "Ferrure": "ferrure", "Joints": "joint", "Accessoires": "accessoire"}

RE_PIECE_LG = re.compile(
    rf"^\s*(\d+) \((\d+)(?:\*(\d+))?\) Pce (\S+)\s+(.+?)\s+({NUM})\s+(\d+)° - (\d+)°\s*(.*?)\s*$")
RE_PIECE_PCE = re.compile(r"^\s*(\d+) \((\d+)(?:\*(\d+))?\) pce (\S+)\s+(.+?)\s*$")
RE_PIECE_M = re.compile(rf"^\s*({NUM}) \(({NUM})(?:\*(\d+))?\) m (\S+)\s+(.+?)\s*$")
RE_VITRAGE = re.compile(rf"^\s*(\d+) \((\d+)(?:\*(\d+))?\) Pce\s+({NUM})\s+({NUM})\s+({NUM})\s+(.+?)\s+(\d+)\s*$")
RE_DELARD = re.compile(rf"Longueur après délardage:\s*({NUM})? ?mm?")
RE_MAXDIM = re.compile(rf"Max/Dim\.:\s*({NUM}) mm")

BRUIT = ("forsterpro I", "Document édité", "Bon d'atelier", "Affaire:", "NOTA :",
         "les informations reçues", "La société Forster", "Répertoire:", "Croquis",
         "[mm]", "Date:")


@dataclass
class Champ:
    id: str
    type: str                 # dormant | porte | fixe
    libelle: str = ""
    nb_champs: int = 1        # "Données par champ, 2 Totalité des champs"
    vantaux: list = field(default_factory=list)
    poids_kg: float | None = None
    din: str | None = None
    sens: str | None = None    # int | ext
    hauteur_poignee: float | None = None
    jeu_sol: float | None = None
    raccord_sol: str | None = None
    pieces: list = field(default_factory=list)


@dataclass
class Position:
    nom: str
    quantite: int = 1
    serie: str = ""
    largeur: float = 0
    hauteur: float = 0
    poids_kg: float | None = None
    materiau: str = ""
    champs: list = field(default_factory=list)


def parse_bons(texte: str) -> list[Position]:
    positions: list[Position] = []
    pos: Position | None = None
    champ: Champ | None = None
    section: str | None = None
    derniere_piece: dict | None = None
    attente_delard = False

    lignes = texte.splitlines()
    for brut in lignes:
        ligne = brut.rstrip()
        s = ligne.strip()
        if not s:
            continue
        if s.startswith("Débit optimisé"):
            break
        if any(s.startswith(b) or b in s[:40] and b in ("forsterpro I", "Document édité") for b in BRUIT):
            continue

        m = RE_POSITION.match(s)
        if m:
            pos = Position(nom=m.group(1))
            positions.append(pos)
            champ, section = None, None
            continue
        if pos is None:
            continue
        if RE_SUITE.match(s):
            continue
        if (m := RE_QTE.match(s)):
            pos.quantite = int(m.group(1))
        if (m := RE_SERIE.match(s)):
            pos.serie = m.group(1)
            continue
        if (m := RE_TAILLE.match(s)):
            pos.largeur, pos.hauteur = num(m.group(1)), num(m.group(2))
        if (m := RE_POIDS.search(s)):
            pos.poids_kg = num(m.group(1))
        if (m := RE_MATERIAU.match(s)):
            pos.materiau = m.group(1)
            continue
        if s.startswith(("Taille:", "Quantité:", "Poids position", "(0,00 kg", "Drainage:", "La coupe système",
                         "Joint - extérieur", "Echelle:")):
            continue

        if s == "Dormant":
            champ = Champ(id="0", type="dormant", libelle="Dormant")
            pos.champs.append(champ)
            section = None
            continue

        m = RE_CHAMP.match(s)
        if m and not s.startswith(("Raccord", "Jeu")):
            ident, lib = m.group(1), m.group(2)
            typ = "porte" if lib.lower().startswith("porte") else "fixe"
            champ = Champ(id=ident, type=typ, libelle=lib)
            mm = re.search(r"\((?:Données par champ, )?(\d+) Totalité des champs\)", lib)
            if mm:
                champ.nb_champs = int(mm.group(1))
            if typ == "porte":
                d = re.search(r"DIN ([LR])", lib)
                champ.din = {"L": "G", "R": "D"}[d.group(1)] if d else None
                champ.sens = "ext" if "ext" in lib.lower() else "int"
                hp = re.search(rf"Hauteur poignée: ({NUM}) mm", lib)
                champ.hauteur_poignee = num(hp.group(1)) if hp else None
            pos.champs.append(champ)
            section = None
            continue

        if champ is None:
            continue
        if (m := RE_RACCORD.match(s)):
            champ.raccord_sol = m.group(1)
            continue
        if (m := RE_JEU.search(s)) and champ.type == "porte":
            champ.jeu_sol = num(m.group(1))
            continue
        if (m := RE_VANTAIL.search(s)):
            champ.vantaux.append({"id": m.group(1), "poids_kg": num(m.group(2)),
                                  "largeur": num(m.group(3)), "hauteur": num(m.group(4))})
            continue
        if champ.vantaux and (m := RE_VANTAIL_SUITE.match(ligne)):
            champ.vantaux.append({"id": m.group(1), "poids_kg": num(m.group(2)),
                                  "largeur": num(m.group(3)), "hauteur": num(m.group(4))})
            continue
        if (m := RE_POIDS_FIXE.match(s)):
            champ.poids_kg = num(m.group(1))
            continue
        if s in SECTIONS:
            section = SECTIONS[s]
            continue

        # délardage (ligne sous la pièce)
        if (m := RE_MAXDIM.search(s)) and derniere_piece is not None:
            derniere_piece["max_dim"] = num(m.group(1))
            if "délardage" in s:
                attente_delard = True
            continue
        if "Longueur après délardage" in s and derniere_piece is not None:
            m = RE_DELARD.search(s)
            if m and m.group(1):
                derniere_piece["apres_delardage"] = num(m.group(1))
            else:
                attente_delard = True
            continue
        if attente_delard and derniere_piece is not None:
            vals = re.findall(rf"({NUM}) mm", s)
            if vals:
                if "max_dim" not in derniere_piece and len(vals) == 2:
                    derniere_piece["max_dim"] = num(vals[0])
                derniere_piece["apres_delardage"] = num(vals[-1])
                attente_delard = False
                continue

        piece = None
        if section in ("profile", "parclose") and (m := RE_PIECE_LG.match(ligne)):
            q, qtot, mult, ref, desc, lg, c1, c2, orient = m.groups()
            o = orient.replace(" ", "")
            o_pos, _, o_num = o.partition("/")
            piece = {"cat": section, "ref": ref, "desc": desc.strip(), "qte": int(q),
                     "mult": int(mult or 1), "longueur": num(lg), "coupe": [int(c1), int(c2)],
                     "orientation": o_pos or None, "n": int(o_num) if o_num else None}
        elif section == "vitrage" and (m := RE_VITRAGE.match(ligne)):
            q, qtot, mult, l, h, surf, desc, numero = m.groups()
            piece = {"cat": "vitrage", "qte": int(q), "mult": int(mult or 1), "largeur": num(l),
                     "hauteur": num(h), "surface": num(surf), "desc": desc.strip(), "numero": int(numero)}
        elif section in ("ferrure", "accessoire", "joint", "profile") and (m := RE_PIECE_PCE.match(ligne)):
            q, qtot, mult, ref, desc = m.groups()
            piece = {"cat": "ferrure" if section == "profile" else section, "ref": ref,
                     "desc": desc.strip(), "qte": int(q), "mult": int(mult or 1)}
        elif (m := RE_PIECE_M.match(ligne)):
            q, qtot, mult, ref, desc = m.groups()
            piece = {"cat": "joint", "ref": ref, "desc": desc.strip(), "metres": num(q), "mult": int(mult or 1)}
        elif derniere_piece is not None and section in ("ferrure", "accessoire") and re.match(r"^\s{20,}\S", ligne):
            derniere_piece["desc"] += " " + s  # suite de désignation
            continue

        if piece:
            champ.pieces.append(piece)
            derniere_piece = piece
            attente_delard = False
    return positions


def main(argv: list[str]) -> None:
    texte = open(argv[1], encoding="utf-8").read()
    positions = parse_bons(texte)
    json.dump([asdict(p) for p in positions], sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv)
