"""Anonymise les données extraites des affaires avant de les versionner.

    python outils/anonymiser_affaires.py <regles_affaires.json> <controle_affaires.json>

Les noms d'affaires et de clients ne servent pas au configurateur : chaque affaire devient « Affaire NNN »
(numérotation stable par ordre alphabétique des noms), le préfixe d'affaire des exemples aussi
(« NOM / position » -> « Affaire NNN / position »), et le chemin du dossier source est retiré.
La table de correspondance est écrite à côté du fichier de règles, dans correspondance_affaires.json :
ce fichier est ignoré par git (.gitignore) et reste sur le poste qui a produit les données.

Les fichiers bruts (data/affaires/affaires.json, plans.json, docs/controle_affaires.md) contiennent les noms :
ils restent en local et ne sont pas versionnés.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CODE_AFFAIRE = re.compile(r"\b\d{4}-(?:ADC|XAG|JOM)-\d+\w*", re.I)
HORODATAGE = re.compile(r"\s*\d{1,2}/\d{1,2}/\d{4}(?:\s*/\s*\d{1,2}:\d{2})?")
MOT = re.compile(r"[A-Za-zÀ-ÿ]{4,}")

SOURCE_ANONYME = "dossiers de fabrication ForsterPro (affaires réelles, noms retirés)"


def _prefixe(ex: str) -> str:
    return ex.split(" / ", 1)[0]


def noms(regles: dict, controle: dict) -> set[str]:
    a = set(regles.get("meta", {}).get("affaires", []))
    a |= {p["affaire"] for p in regles.get("positions", [])}
    a |= {x["affaire"] for k in ("resultats", "non_couvertes") for x in controle.get(k, [])}

    def exemples(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k == "exemples":
                    yield from x
                else:
                    yield from exemples(x)
        elif isinstance(v, list):
            for x in v:
                yield from exemples(x)
    a |= {_prefixe(e) for e in exemples(regles)}
    return a


def _vocabulaire(regles: dict) -> set[str]:
    """Mots du métier (désignations du catalogue, familles, typologies, rôles) : jamais retirés."""
    voc = set()
    art = RACINE / "data/articles.json"
    if art.exists():
        voc |= {w.upper() for a in json.loads(art.read_text(encoding="utf-8")).values()
                for w in MOT.findall(str(a.get("designation", "")))}
    for k in ("profils_dormant", "profils_vantail", "vitrages", "coupes", "passage_libre", "positions"):
        for x in regles.get(k, []):
            for c in ("famille", "typologie", "role", "portee", "designation", "regle", "champ"):
                voc |= {w.upper() for w in MOT.findall(str(x.get(c) or ""))}
    for x in (regles.get("debit_optimise", {}).get("barres") or {}).values():
        voc |= {w.upper() for w in MOT.findall(str(x.get("designation") or ""))}
    return voc


def anonymiser(regles: dict, controle: dict) -> dict:
    table = {n: f"Affaire {i:03d}" for i, n in enumerate(sorted(noms(regles, controle)), 1)}
    # mots propres aux affaires (noms de clients, villes, chantiers) : LogiKal les recopie aussi dans la
    # désignation des articles spéciaux et dans le libellé de série ; ils sont retirés partout
    sensibles = {w.upper() for n in table for w in MOT.findall(n)} - _vocabulaire(regles) - {"AFFAIRE"}
    motif = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, sensibles), key=len, reverse=True)) + r")\b", re.I) \
        if sensibles else None

    voc = _vocabulaire(regles) | {"BETA", "FRANCE", "INOX", "EPDM"}
    retires = set()

    def nettoie(t: str, libre: bool = False) -> str:
        t = HORODATAGE.sub("", CODE_AFFAIRE.sub("", t))
        if motif:
            t = motif.sub("", t)
        if libre:
            # texte libre (désignation d'article spécial) : les mots tout en majuscules hors vocabulaire métier
            # sont en général un nom de client ou de chantier recopié par LogiKal
            def maj(m):
                w = m.group(0)
                if w.isupper() and w.upper() not in voc:
                    retires.add(w)
                    return ""
                return w
            t = MOT.sub(maj, t)
        return re.sub(r"\s{2,}", " ", re.sub(r"(\s*-\s*){2,}", " - ", t)).strip(" -")

    def ex(e):
        p, _, reste = e.partition(" / ")
        return table.get(p, "Affaire ?") + (f" / {reste}" if reste else "")

    def parcours(v):
        if isinstance(v, dict):
            for k, x in list(v.items()):
                if k == "exemples":
                    v[k] = [ex(e) for e in x]
                elif k == "affaire" and isinstance(x, str):
                    v[k] = table.get(x, "Affaire ?")
                elif k in ("articles_qte_cumulee", "parcloses") and isinstance(x, dict):
                    propre = {}
                    for kk, n in x.items():
                        kk = nettoie(kk, libre=True)
                        propre[kk] = propre.get(kk, 0) + n
                    v[k] = propre
                elif k in ("desc", "serie") and isinstance(x, str):
                    v[k] = nettoie(x, libre=True)
                elif k in ("position", "designation") and isinstance(x, str):
                    v[k] = nettoie(x)
                else:
                    parcours(x)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                if isinstance(x, str):
                    v[i] = nettoie(x)
                else:
                    parcours(x)
    parcours(regles)
    parcours(controle)
    m = regles.setdefault("meta", {})
    m["nb_affaires"] = len(m.pop("affaires", []))
    m["source"] = SOURCE_ANONYME
    anonymiser.mots_retires = sorted(retires)
    return table


def main(chemin_regles, chemin_controle):
    pr, pc = Path(chemin_regles), Path(chemin_controle)
    regles, controle = json.loads(pr.read_text(encoding="utf-8")), json.loads(pc.read_text(encoding="utf-8"))
    table = anonymiser(regles, controle)
    pr.write_text(json.dumps(regles, ensure_ascii=False, indent=1), encoding="utf-8")
    pc.write_text(json.dumps(controle, ensure_ascii=False, indent=1), encoding="utf-8")
    (pr.parent / "correspondance_affaires.json").write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(table)} affaires anonymisées ; mots retirés des désignations libres : "
          + ", ".join(getattr(anonymiser, "mots_retires", [])))


if __name__ == "__main__":
    main(*sys.argv[1:3])
