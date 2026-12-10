"""Base de connaissances extraite des dossiers de fabrication LogiKal (affaires réelles).

Source unique : docs/base_connaissances_dossiers_fabrication.md (copie du document du projet claude.ai
« Base connaissances dossiers fabrication »). Le fichier est découpé ici en sections / tableaux / listes
pour la page « Base de connaissances » de l'application, et complété par :
- une comparaison avec ce que le configurateur applique aujourd'hui (valeurs lues dans le moteur) ;
- les règles chiffrées regles/regles_affaires.json (ffr.derivation_affaires) ;
- le contrôle du moteur sur affaires réelles data/affaires/controle_affaires.json (ffr.controle_affaires).
Les deux fichiers sont facultatifs : la page s'affiche sans eux.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from . import catalogue as cat
from .moteur import JEU_H
from .observations import RACINE
from .position import passage_libre

SOURCE = "docs/base_connaissances_dossiers_fabrication.md"
REGLES = "regles/regles_affaires.json"
CONTROLE = "data/affaires/controle_affaires.json"


def _cellules(ligne: str) -> list[str]:
    return [c.strip() for c in ligne.strip().strip("|").split("|")]


def analyser(md: str) -> dict:
    """Markdown -> {titre, intro: [blocs], sections: [{titre, blocs}]}.

    Blocs : {"type": "titre", "texte"} (### …), {"type": "para", "texte"},
    {"type": "liste", "ordonnee", "items": [{"texte", "sous": [str]}]}, {"type": "table", "colonnes", "lignes"}.
    Le texte garde la mise en forme en ligne (**gras**, *italique*, `code`), rendue par l'interface.
    """
    titre, intro, sections = "", [], []
    blocs = intro
    lignes = md.splitlines()
    i = 0
    while i < len(lignes):
        l = lignes[i].rstrip()
        s = l.strip()
        if not s or s == "---":
            i += 1
            continue
        if s.startswith("# "):
            titre = s[2:].strip()
        elif s.startswith("## "):
            sections.append({"titre": s[3:].strip(), "blocs": []})
            blocs = sections[-1]["blocs"]
        elif s.startswith("### "):
            blocs.append({"type": "titre", "texte": s[4:].strip()})
        elif s.startswith("|"):
            tab = []
            while i < len(lignes) and lignes[i].strip().startswith("|"):
                tab.append(_cellules(lignes[i]))
                i += 1
            lignes_t = [r for r in tab[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
            blocs.append({"type": "table", "colonnes": tab[0], "lignes": lignes_t})
            continue
        elif re.match(r"^(\d+\.|-)\s", s):
            ordonnee = bool(re.match(r"^\d+\.", s))
            items = []
            while i < len(lignes) and lignes[i].strip():
                brut = lignes[i]
                m = re.match(r"^(\s*)(\d+\.|-)\s+(.*)$", brut)
                if not m:
                    break
                if len(m.group(1)) >= 2 and items:
                    items[-1]["sous"].append(m.group(3).strip())
                else:
                    items.append({"texte": m.group(3).strip(), "sous": []})
                i += 1
            blocs.append({"type": "liste", "ordonnee": ordonnee, "items": items})
            continue
        else:
            # paragraphe : lignes consécutives non vides qui ne commencent pas un autre bloc
            par = [s]
            while i + 1 < len(lignes):
                n = lignes[i + 1].strip()
                if not n or n == "---" or n.startswith(("#", "|")) or re.match(r"^(\d+\.|-)\s", n):
                    break
                par.append(n)
                i += 1
            blocs.append({"type": "para", "texte": "\n".join(par)})
        i += 1
    return {"titre": titre, "intro": intro, "sections": sections}


def _ref(serie, figure):
    return next(b for b in cat.bibliotheque() if b["serie"] == serie and b["figure"] == figure and b["sens"] == "ext")


def _verdict(base: float, conf: float, tol: float = 0.25) -> str:
    return "conforme" if abs(base - conf) <= tol else "écart"


def comparaison() -> list[dict]:
    """Règles confirmées des dossiers de fabrication face aux valeurs appliquées par le configurateur.

    Les valeurs « configurateur » sont lues dans le moteur (bibliothèque, liens de cotes, passage libre),
    pas recopiées : la table suit le moteur quand il évolue.
    """
    lignes = []

    def ajout(sujet, famille, base, statut, conf, verdict, note=""):
        lignes.append({"sujet": sujet, "famille": famille, "dossiers": base, "statut": statut,
                       "configurateur": conf, "verdict": verdict, "note": note})

    # Hauteur vantail (raccord au sol standard)
    ajout("Hauteur vantail Hv = H + c", "presto 50 (raccords 2211, 1005, 1050…)", "−50", "confirmée",
          f"−{JEU_H['presto']:g}", _verdict(50, JEU_H["presto"]))
    ajout("Hauteur vantail Hv = H + c", "presto 50 (raccord 1042.03, plinthe 1042.04)", "−48", "confirmée",
          f"−{JEU_H['presto']:g}", "écart", "le raccord au sol n'est pas encore un choix du configurateur")
    ajout("Hauteur vantail Hv = H + c", "unico porte (10017-01, 10018)", "−57", "confirmée",
          f"−{JEU_H['unico']:g}", _verdict(57, JEU_H["unico"]))
    ajout("Hauteur vantail Hv = H + c", "unico porte (plinthe 10177 / 10076, 10040)", "−60 / −55", "confirmée",
          f"−{JEU_H['unico']:g}", "écart", "plinthe non gérée")

    # Largeur des vantaux sans fixe latéral (liens de cotes de la bibliothèque)
    for serie, fig, base, statut, nom in (("presto", "001", 80, "confirmée", "presto 50, 1 vantail : Wv = L − c"),
                                           ("presto", "007", 50, "confirmée (feu) / 78 % (standard)", "presto 50, 2 vantaux : Σ Wv = L − c"),
                                           ("unico", "001", 90, "variable", "unico porte 1 vantail : Wv = L − c"),
                                           ("unico", "007", 70, "confirmée en E30", "unico 2 vantaux : Σ Wv = L − c")):
        b = _ref(serie, fig)
        c = float(b["liens"]["Wv"]["c"]) if "Wv" in b.get("liens", {}) else b["W"] - b["Wvs"] - b["Wvf"]
        ajout("Largeur des vantaux", nom, f"−{base:g}", statut, f"−{c:g}".replace(".", ","),
              _verdict(base, c, 0.6) if statut != "variable" else "à vérifier",
              "règle dépendant du tableau de porte" if statut == "variable" else "")

    # Passage libre
    for serie, nom, l1, l2, h, st_h in (("presto", "presto 50", 93, 156, 22, "confirmée (−20 observé)"),
                                        ("unico", "unico / XS / E30", 102.5, 186, 25, "confirmée")):
        p1 = {**_ref(serie, "001"), "serie": serie}
        p2 = {**_ref(serie, "007"), "serie": serie}
        pl1 = p1["Wvs"] - passage_libre(p1)["largeur"]
        pl2 = p2["Wvs"] + p2["Wvf"] - passage_libre(p2)["largeur"]
        plh = p1["Hv"] - passage_libre(p1)["hauteur"]
        f = lambda x: f"−{x:g}".replace(".", ",")
        ajout("Passage libre 1 vantail = Wvs − c", nom, f(l1), "confirmée", f(pl1), _verdict(l1, pl1))
        ajout("Passage libre 2 vantaux = Σ Wv − c", nom, f(l2) + (" (−185,5 observé)" if serie == "unico" else ""),
              "confirmée", f(pl2), _verdict(l2, pl2))
        ajout("Passage libre hauteur = Hv − c", nom, f(h), st_h, f(plh), _verdict(h, plh))
    return lignes


CATEGORIES = [   # (chemin dans regles_affaires.json, titre affiché)
    ("liens_vantail_dormant.hauteur_vantail", "Hauteur vantail : Hv = H + c"),
    ("liens_vantail_dormant.largeur_vantaux", "Largeur des vantaux : Wv = L + c"),
    ("liens_vantail_dormant.largeur_vantaux_repliable", "Largeur des vantaux repliables"),
    ("passage_libre", "Passage libre"),
    ("vitrages", "Vitrages"),
    ("parcloses", "Parcloses"),
    ("profils_dormant", "Profils de dormant"),
    ("profils_vantail", "Profils de vantail"),
    ("coupes", "Coupes observées par profil"),
    ("options_articles.parclose_selon_remplissage", "Parclose selon le remplissage"),
    ("options_articles.traverse_basse_vantail_selon_raccord", "Profil bas de vantail selon le raccord au sol"),
    ("quincaillerie_observee", "Quincaillerie observée"),
    ("debit_optimise.barres", "Barres du débit optimisé"),
    ("positions", "Châssis analysés"),
]
COLONNES = {   # clé -> libellé ; ordre d'affichage
    "affaire": "Affaire", "position": "Position", "famille": "Famille", "serie": "Série", "materiau": "Matériau",
    "typologie": "Typologie", "elements": "Éléments", "champ": "Champ", "nb_vantaux": "Vantaux",
    "raccord_au_sol": "Raccord au sol", "epaisseur_remplissage_mm": "Remplissage (mm)", "ref": "Référence",
    "designation": "Désignation", "role": "Rôle", "portee": "Portée", "regle": "Règle", "formule": "Règle",
    "constante": "Constante (mm)", "statut": "Statut", "n": "Obs.", "part_mode": "Part identique",
    "etendue": "Étendue", "autres_valeurs": "Autres valeurs", "coupes": "Coupes", "parcloses": "Parcloses",
    "profils_bas": "Profils bas", "articles_qte_cumulee": "Articles (quantité cumulée)",
    "longueur_barre_mm": "Barre (mm)", "section_LxH_mm": "Section (mm)", "L": "L (mm)", "H": "H (mm)",
    "quantite": "Qté", "nb_meneaux": "Meneaux", "nb_traverses": "Traverses", "poids_kg": "Poids (kg)",
    "modele": "Modèle", "assemblage": "Assemblage", "exemples": "Exemples",
}


def _texte(v):
    if v is None or v == {} or v == []:
        return ""
    if isinstance(v, float):
        return f"{v:g}".replace(".", ",")
    if isinstance(v, dict):
        return " · ".join(f"{k or '—'} : {_texte(x)}" for k, x in sorted(v.items(), key=lambda kv: -kv[1]
                                                                          if isinstance(kv[1], (int, float)) else 0))
    if isinstance(v, list):
        return " · ".join(_texte(x) for x in v)
    return str(v)


def _ligne(d: dict) -> dict:
    d = dict(d)
    d.pop("tolerance_mm", None)
    if "min" in d and "max" in d:
        mi, ma = d.pop("min"), d.pop("max")
        d["etendue"] = "" if mi == ma else f"{_texte(mi)} … {_texte(ma)}"
    if "part_mode" in d:
        d["part_mode"] = f"{round(100 * d['part_mode'])} %"
    if "exemples" in d:
        ex = d["exemples"] or []
        d["exemples"] = f"{len(ex)} : " + " ; ".join(ex[:3]) + (" …" if len(ex) > 3 else "") if ex else ""
    return {k: _texte(v) for k, v in d.items()}


def regles_chiffrees(d: dict) -> dict:
    """regles_affaires.json -> catégories de lignes à plat (texte), colonnes dans un ordre lisible."""
    cats = []
    for chemin, titre in CATEGORIES:
        v = d
        for k in chemin.split("."):
            v = (v or {}).get(k) if isinstance(v, dict) else None
        if not v:
            continue
        if isinstance(v, dict):   # barres : {ref: {...}}
            v = [{"ref": k, **x} for k, x in v.items()]
        lignes = [_ligne(x) for x in v]
        cles = {k for l in lignes for k, x in l.items() if x}
        cols = [k for k in COLONNES if k in cles] + sorted(cles - set(COLONNES))
        cats.append({"id": chemin, "titre": titre, "colonnes": [[k, COLONNES.get(k, k)] for k in cols],
                     "lignes": [[l.get(k, "") for k in cols] for l in lignes]})
    meta = d.get("meta", {})
    return {"genere_le": meta.get("genere_le"), "nb_positions": meta.get("nb_positions"),
            "nb_affaires": meta.get("nb_affaires") or len(meta.get("affaires") or []), "convention": meta.get("convention"),
            "parametres_debit": _parametres_debit((d.get("debit_optimise") or {}).get("parametres_observes") or {}),
            "categories": cats}


def _parametres_debit(p: dict) -> str:
    noms = {"chutes_utilisables_mm": "chute réutilisable à partir de (mm)", "lame_scie_mm": "lame de scie (mm)",
            "chutes_extremite_mm": "chute en bout de barre (mm)", "debit_par_deux": "débit par deux"}
    return " ; ".join(f"{noms.get(k, k)} : " + ", ".join(f"{_texte(float(v)) if v.replace('.', '').isdigit() else v} "
                                                      f"({n} dossiers)" for v, n in sorted(x.items(), key=lambda kv: -kv[1]))
                      for k, x in p.items())


def controle(c: dict) -> dict:
    """data/affaires/controle_affaires.json -> bilan global, positions recalculées (avec détail), hors catalogue."""
    tot, hors = {}, {}
    pos = []
    for r in c.get("resultats", []):
        for k, n in r.get("bilan", {}).items():
            tot[k] = tot.get(k, 0) + n
        pos.append({"affaire": r["affaire"], "position": r["position"], "figure": r.get("gabarit"),
                    "serie": r.get("serie"), "cotes": r.get("params"), "liens": r.get("liens"), "bilan": r.get("bilan"),
                    "lignes": [[l.get("cat"), l.get("ref"), l.get("o"), "/".join(f"{x:g}" for x in l["coupe"]) if l.get("coupe") else "",
                                _texte(l.get("longueur")), _texte(l.get("attendu")), _texte(l.get("ecart")), l.get("verdict")]
                               for l in r.get("lignes", [])]})
    for n in c.get("non_couvertes", []):
        s = re.sub(r"\s+(Standard|Joint|Silicone).*$", "", (n.get("serie") or "?").replace("forster ", ""))
        hors[s] = hors.get(s, 0) + 1
    return {"bilan": tot, "positions": pos, "hors_catalogue": len(c.get("non_couvertes", [])),
            "hors_par_serie": sorted(hors.items(), key=lambda kv: -kv[1])}


@lru_cache
def _base():
    chemin = RACINE / SOURCE
    return analyser(chemin.read_text(encoding="utf-8")) if chemin.exists() else {"titre": "", "intro": [], "sections": []}


def connaissances() -> dict:
    d = dict(_base())
    d["source"] = SOURCE
    d["comparaison"] = comparaison()
    chemin = RACINE / REGLES
    d["regles_chiffrees"] = regles_chiffrees(json.loads(chemin.read_text(encoding="utf-8"))) if chemin.exists() else None
    d["regles_source"] = REGLES
    chemin = RACINE / CONTROLE
    d["controle"] = controle(json.loads(chemin.read_text(encoding="utf-8"))) if chemin.exists() else None
    d["controle_source"] = CONTROLE
    return d
