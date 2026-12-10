"""Contrôle des règles du configurateur contre les dossiers de fabrication d'affaires réelles.

Entrée  : data/affaires/affaires.json (produit par ffr.parse_affaires sur les PDF « Dossier de fabrication » ForsterPro)
Sorties : docs/controle_affaires.md (rapport lisible) + data/affaires/controle_affaires.json (détail ligne à ligne)

Pour chaque position d'affaire qui correspond à une figure du catalogue (aujourd'hui : porte 1 vantail = 001,
porte 2 vantaux = 007, séries presto / unico standard), le moteur recalcule la nomenclature avec les cotes réelles
(W, H, Hv, Wvs, Wvf lues dans le bon d'atelier) et chaque pièce est comparée à celle de l'affaire
(même article, même orientation, mêmes coupes). Les positions hors catalogue sont listées comme « non couvertes ».

    PYTHONPATH=src python -m ffr.controle_affaires
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from .moteur import calculer
from .observations import RACINE

TOL_PROFIL = 0.6   # mm
TOL_VITRAGE = 1.0  # mm


def norm_ref(r):
    """'32.800 CRNI' / '032.800F.50' / '901246' -> '032800' ; '901.335F.80' -> '901335'."""
    if not r:
        return ""
    r = r.replace(" CRNI", "").replace(" ZM", "")
    m = re.match(r"^0?(\d{2,3})\.?(\d{3})", r)
    if not m:
        return r
    a, b = m.groups()
    return a.zfill(3) + b


def norm_coupe(c):
    """Coupe normalisée : ForsterPro note une même coupe d'onglet 45° ou 135° selon l'export, et l'ordre des
    extrémités varie ; on compare donc le couple trié des angles ramenés à [0, 90]."""
    if c is None:
        return None
    vals = [float(x) for x in c] if isinstance(c, (list, tuple)) else \
        [float(v.replace(",", ".")) for v in re.findall(r"\d+(?:,\d+)?", c)]
    return tuple(sorted(round(min(a, 180 - a), 1) for a in vals))


def orient(o):
    m = re.match(r"^\s*([A-Za-z]+)", o or "")
    return m.group(1) if m else ""


def famille(serie):
    s = serie.lower()
    if "presto" in s and "protection feu" not in s:
        return "presto"
    if "unico" in s and "pliante" not in s and "protection feu" not in s:
        return "unico"
    return None


def sens_de(typo):
    t = typo.lower()
    if "extérieur" in t or "exterieur" in t or " ext" in t:
        return "ext"
    if "intérieur" in t or "interieur" in t or " int" in t:
        return "int"
    return None


def figure_de(p):
    el = p["elements"]
    if len(el) != 1 or not el[0]["vantaux"]:
        return None
    t = el[0]["typologie"].lower()
    n = len(el[0]["vantaux"])
    if "porte" not in t:
        return None
    return "001" if n == 1 else "007" if n == 2 else None


def pieces_affaire(p):
    out = []
    for sec, cid in [(p["dormant"], "0")] + [(e, str(e["num"])) for e in p["elements"]]:
        for cat, key in (("profile", "profiles"), ("parclose", "parcloses")):
            for x in sec.get(key, []):
                out.append({"champ": cid, "cat": cat, "ref": norm_ref(x["ref"]), "o": orient(x["orient"]),
                            "coupe": norm_coupe(x["coupe"]), "longueur": x["longueur"], "qte": x["qte"],
                            "desc": x["desc"]})
        for g in sec.get("vitrages", []):
            out.append({"champ": cid, "cat": "vitrage", "ref": "", "o": "", "coupe": None,
                        "L": g["L"], "H": g["H"], "qte": g["qte"], "desc": g["desc"]})
    return out


def pieces_moteur(r):
    out = []
    for cid, ps in r["champs"].items():
        for x in ps:
            if x["cat"] in ("profile", "parclose"):
                out.append({"champ": cid, "cat": x["cat"], "ref": norm_ref(x["ref"]), "o": x["orientation"] or "",
                            "coupe": norm_coupe(x["coupe"]), "longueur": x["longueur"], "statut": x.get("statut")})
            elif x["cat"] == "vitrage":
                out.append({"champ": cid, "cat": "vitrage", "L": x.get("largeur"), "H": x.get("hauteur")})
    return out


def comparer(aff, mot):
    """Appariement par (cat, ref, orientation, coupe) puis par longueur la plus proche."""
    lignes = []
    pool = defaultdict(list)
    for m in mot:
        if m["cat"] != "vitrage":
            pool[(m["cat"], m["ref"], m["o"], m["coupe"])].append(m)
    for a in aff:
        if a["cat"] == "vitrage":
            continue
        k = (a["cat"], a["ref"], a["o"], a["coupe"])
        cand = pool.get(k) or []
        if not cand:
            # même article / orientation, coupe différente
            alt = [m for kk, v in pool.items() for m in v if kk[0] == a["cat"] and kk[1] == a["ref"] and kk[2] == a["o"]]
            if alt:
                best = min(alt, key=lambda m: abs(m["longueur"] - a["longueur"]))
                lignes.append(dict(a, attendu=best["longueur"], ecart=round(a["longueur"] - best["longueur"], 1),
                                   verdict="coupe différente", coupe_moteur=best["coupe"]))
            else:
                lignes.append(dict(a, attendu=None, ecart=None, verdict="absent du moteur"))
            continue
        best = min(cand, key=lambda m: abs(m["longueur"] - a["longueur"]))
        cand.remove(best)
        e = round(a["longueur"] - best["longueur"], 1)
        lignes.append(dict(a, attendu=best["longueur"], ecart=e, statut_regle=best.get("statut"),
                           verdict="conforme" if abs(e) <= TOL_PROFIL else "écart"))
    for k, v in pool.items():
        for m in v:
            lignes.append(dict(m, attendu=m["longueur"], longueur=None, ecart=None, verdict="en trop dans le moteur"))
    va = sorted((a["L"], a["H"]) for a in aff if a["cat"] == "vitrage" for _ in range(a["qte"] or 1))
    vm = sorted((m["L"], m["H"]) for m in mot if m["cat"] == "vitrage" and m["L"])
    for (la, ha), (lm, hm) in zip(va, vm):
        ok = abs(la - lm) <= TOL_VITRAGE and abs(ha - hm) <= TOL_VITRAGE
        lignes.append({"cat": "vitrage", "ref": "", "o": "", "longueur": f"{la:g}x{ha:g}", "attendu": f"{lm:g}x{hm:g}",
                       "ecart": f"{la - lm:+g}/{ha - hm:+g}", "verdict": "conforme" if ok else "écart"})
    return lignes


def main():
    src = RACINE / "data/affaires/affaires.json"
    affaires = json.loads(src.read_text())
    resultats, non_couvertes = [], []
    for a in affaires:
        for p in a["positions"]:
            if not p.get("serie") or not p.get("taille"):
                continue
            fam = famille(p["serie"]); fig = figure_de(p)
            typo = " + ".join(e["typologie"][:60] for e in p["elements"])
            if not fam or not fig:
                non_couvertes.append({"affaire": a["affaire"], "position": p["position"], "serie": p["serie"],
                                      "typologie": typo, "taille": p["taille"]})
                continue
            sens = sens_de(p["elements"][0]["typologie"]) or "ext"
            vts = sorted(p["elements"][0]["vantaux"], key=lambda v: -v["L"])
            W, H = p["taille"]; Hv = vts[0]["H"]; Wvs = vts[0]["L"]; Wvf = vts[1]["L"] if len(vts) > 1 else 0.0
            try:
                r = calculer(fam, sens, fig, W=W, H=H, Hv=Hv, Wvs=Wvs, Wvf=Wvf)
            except Exception as ex:  # gabarit manquant
                non_couvertes.append({"affaire": a["affaire"], "position": p["position"], "serie": p["serie"],
                                      "typologie": typo, "taille": p["taille"], "erreur": str(ex)})
                continue
            lignes = comparer(pieces_affaire(p), pieces_moteur(r))
            g = r["gabarit"]
            from .moteur import regles
            liens = regles()[0][g].get("liens", {})
            controle_liens = {}
            if "Hv" in liens:
                controle_liens["Hv"] = {"regle": f"H - {liens['Hv']['c']:g}", "observe": f"H - {H - Hv:g}",
                                        "raccord_sol": p["elements"][0]["params"].get("Raccord au sol"),
                                        "conforme": abs((H - Hv) - liens["Hv"]["c"]) < 0.6}
            if "Wv" in liens:
                tot = Wvs + Wvf
                controle_liens["Wv"] = {"regle": f"W - {liens['Wv']['c']:g}", "observe": f"W - {W - tot:g}",
                                        "conforme": abs((W - tot) - liens["Wv"]["c"]) < 0.6}
            resultats.append({"affaire": a["affaire"], "position": p["position"], "gabarit": g, "serie": p["serie"],
                              "params": r["params"], "liens": controle_liens, "lignes": lignes,
                              "bilan": dict(Counter(l["verdict"] for l in lignes))})
    out = RACINE / "data/affaires/controle_affaires.json"
    out.write_text(json.dumps({"resultats": resultats, "non_couvertes": non_couvertes}, ensure_ascii=False, indent=1, default=str))

    md = ["# Contrôle des règles du configurateur sur affaires réelles", "",
          f"Positions recalculées : {len(resultats)} — positions hors catalogue : {len(non_couvertes)}", ""]
    tot = Counter()
    for r in resultats:
        tot.update(r["bilan"])
    md += ["| Verdict | Lignes |", "|---|---|"] + [f"| {k} | {v} |" for k, v in tot.most_common()] + [""]
    for r in resultats:
        md += [f"## {r['affaire']} / {r['position']} → `{r['gabarit']}`", "",
               f"Cotes : W {r['params']['W']:g}, H {r['params']['H']:g}, Hv {r['params']['Hv']:g}, "
               f"Wvs {r['params']['Wvs']:g}, Wvf {r['params']['Wvf']:g} — bilan {r['bilan']}", ""]
        for k, v in r["liens"].items():
            md.append(f"- Lien {k} : règle {v['regle']}, observé {v['observe']}"
                      + (f" (raccord au sol {v['raccord_sol']})" if v.get("raccord_sol") else "")
                      + (" ✔" if v["conforme"] else " **✘**"))
        bad = [l for l in r["lignes"] if l["verdict"] != "conforme"]
        if bad:
            md += ["", "| Pièce | Orient. | Coupe | Affaire | Moteur | Écart | Verdict |", "|---|---|---|---|---|---|---|"]
            for l in bad:
                md.append(f"| {l.get('cat')} {l.get('ref')} | {l.get('o')} | {l.get('coupe')} | {l.get('longueur')} | "
                          f"{l.get('attendu')} | {l.get('ecart')} | {l['verdict']} |")
        md.append("")
    md += ["## Positions hors catalogue (règles à créer)", "", "| Affaire | Position | Série | Typologie | Taille |",
           "|---|---|---|---|---|"]
    for n in non_couvertes:
        md.append(f"| {n['affaire']} | {n['position']} | {n['serie'][:60]} | {n['typologie'][:70]} | "
                  f"{n['taille'][0]:g} × {n['taille'][1]:g} |")
    (RACINE / "docs/controle_affaires.md").write_text("\n".join(md) + "\n")
    print(f"{len(resultats)} positions contrôlées, {len(non_couvertes)} hors catalogue ; lignes : {dict(tot)}")


if __name__ == "__main__":
    main()
