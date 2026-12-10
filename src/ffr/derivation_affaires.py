"""Règles de calcul observées sur les dossiers de fabrication d'affaires réelles (ForsterPro).

    PYTHONPATH=src python -m ffr.derivation_affaires
Entrées : data/affaires/affaires.json (ffr.parse_affaires), data/affaires/plans.json (PL / PLD lus sur les plans)
Sortie  : regles/regles_affaires.json

Chaque règle = « cote débitée = portée + constante », avec le nombre d'observations, la part des observations
qui donnent exactement la constante (« part_mode »), l'étendue et des exemples d'affaires.
Statut : confirmée (≥ 3 obs., ≥ 2 positions, ≥ 90 % identiques), observée (moins d'observations), variable (< 70 %).
Ajouter une affaire : déposer son PDF, relancer parse_affaires puis ce module : les règles se recalculent.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date

from .observations import RACINE

AFF = RACINE / "data/affaires/affaires.json"
PLANS = RACINE / "data/affaires/plans.json"
OUT = RACINE / "regles/regles_affaires.json"


# ---------------------------------------------------------------- classification
def famille(serie: str) -> str:
    s = serie.lower()
    if "pliante" in s:
        return "unico pliante " + ("int" if "vers l'int" in s else "ext") + (" 30mm" if "principal 30mm" in s else " 50mm")
    if "sécuritive" in s:
        return "la sécuritive"
    if "fuego light" in s:
        m = re.findall(r"ei ?(\d+)", s)
        return "fuego light EI" + "/EI".join(sorted(set(m), key=int)) if m else "fuego light"
    if "thermfix" in s:
        return "thermfix " + ("vario" if "vario" in s else "light")
    m = re.search(r"\bnorm (\d+)", s)
    if m:
        return "norm " + m.group(1)
    if "presto" in s:
        if "coulissant" in s:
            return "presto XS coulissant automatique"
        if "60s" in s:
            return "presto 60S"
        if re.search(r"presto xs xs|presto xs \(xs\)|xs standard xs", s):
            return "presto XS"
        return "presto 50" + (" protection feu" if ("protection feu" in s or " feu " in s) else "")
    if "unico" in s:
        if "pare balle" in s or "pare-balle" in s:
            m = re.search(r"fb ?(\d)", s)
            return "unico pare-balles FB" + (m.group(1) if m else "?")
        if "e30" in s:
            return "unico E30/EW30"
        return "unico XS" if re.search(r"unico xs xs", s) else "unico"
    return "?"


def materiau(m):
    m = (m or "").lower()
    return "inox" if "inox" in m else "aluminium" if "alu" in m else "acier"


def elem_kind(t: str) -> str:
    t = t.lower()
    for k, v in (("fixe", "fixe"), ("repliable", "repliable"), ("2 vantaux", "porte 2 vantaux"), ("porte 1", "porte 1 vantail"),
                 ("soufflet", "ouvrant à soufflet"), ("oscillo", "oscillo-battant"), ("croisée ob", "croisée oscillo-battante"),
                 ("croisée of", "croisée ouvrant française"), ("française", "ouvrant à la française")):
        if k in t:
            return v
    return t[:40]


def sens(t: str):
    t = t.lower()
    if re.search(r"ext[ée]rieur|vtl ext|ouvrant vers l'ext", t):
        return "ext"
    if re.search(r"int[ée]rieur|interieur", t):
        return "int"
    return None


def baseref(r: str) -> str:
    r = (r or "").replace(" CRNI", "").replace(" ZM", "")
    m = re.match(r"^0?(\d{2,3})\.?(\d{3})", r)
    return (m.group(1).zfill(3) + "." + m.group(2)) if m else r


def orient(o):
    m = re.match(r"^\s*([A-Za-z]+)", o or "")
    return m.group(1) if m else ""


ROLE_ORIENT = {"D": "montant droit", "G": "montant gauche", "H": "traverse haute", "B": "traverse basse",
               "Ha": "meneau (vertical)", "La": "traverse intermédiaire (horizontale)"}


def epaisseur(desc):
    m = re.search(r"(\d+(?:,\d+)?)\s*mm", desc or "")
    return float(m.group(1).replace(",", ".")) if m else None


def coupe_norm(c):
    if not c:
        return None
    a = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:,\d+)?", c)]
    return "-".join(f"{min(x, 180 - x):g}" for x in a)


# ---------------------------------------------------------------- agrégation
class Agg:
    def __init__(self):
        self.g = defaultdict(list)

    def add(self, key, val, ex):
        if val is not None:
            self.g[key].append((round(val, 1), ex))

    def rows(self, champs):
        out = []
        for k, vs in sorted(self.g.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
            vals = [v for v, _ in vs]
            cnt = Counter(vals)
            # regroupement à ±0,5 mm : ForsterPro arrondit les vitrages au mm, les profils au 0,5 mm
            best = max(cnt, key=lambda c: (sum(n for v, n in cnt.items() if abs(v - c) <= 0.5), cnt[c]))
            grp = [v for v in vals if abs(v - best) <= 0.5]
            mode = round(2 * sorted(grp)[len(grp) // 2]) / 2
            nm = len(grp)
            exs = sorted(set(e for _, e in vs))
            part = nm / len(vals)
            statut = "variable" if part < 0.7 else ("confirmée" if len(vals) >= 3 and len(exs) >= 2 and part >= 0.9 else "observée")
            out.append({**dict(zip(champs, k)), "constante": mode, "n": len(vals), "part_mode": round(part, 2),
                        "min": min(vals), "max": max(vals), "autres_valeurs": {str(a): b for a, b in cnt.most_common() if abs(a - best) > 0.5},
                        "tolerance_mm": 0.5,
                        "statut": statut, "exemples": exs[:5]})
        return out


def clean_desc(d):
    d = re.sub(r"\s+\d{1,2}/\d\d/\d{4}.*|\s+\d/\d\d/\d{4}.*", "", d or "")
    return re.sub(r"\s+([A-Z]{3,}[ -]?){2,}.*$", "", d).strip()[:45]


DESIGN = defaultdict(Counter)


def main():
    aff = json.loads(AFF.read_text())
    plans = json.loads(PLANS.read_text()) if PLANS.exists() else []

    A = {k: Agg() for k in ("liens_H", "liens_L", "liens_L_pliante", "dormant", "vantail", "vitrage", "parcloses",
                            "pl", "pld")}
    options_parclose = defaultdict(Counter)
    options_bas = defaultdict(Counter)
    coupes = defaultdict(Counter)
    quinc = defaultdict(Counter)
    debit = defaultdict(Counter)
    barres = {}
    catalogue = []
    pos_index = {}

    for a in aff:
        for k, v in a.get("debit_params", {}).items():
            for x in (v if isinstance(v, list) else [v]):
                debit[k][str(x)] += 1
        for ref, b in a.get("barres", {}).items():
            barres.setdefault(baseref(ref), {"designation": b["desc"].split(",")[0], "longueur_barre_mm": b["longueur_barre"],
                                             "section_LxH_mm": b["section_LxH"]})
        for p in a["positions"]:
            if not p.get("serie") or not p.get("taille"):
                continue
            ex = f"{a['affaire']} / {p['position']}"
            fam = famille(p["serie"]); mat = materiau(p.get("materiau")); L, H = p["taille"]
            kinds = [elem_kind(e["typologie"]) for e in p["elements"]]
            mull = [x for x in p["dormant"]["profiles"] if orient(x["orient"]) in ("Ha", "La")]
            simple = len(p["elements"]) == 1 and not mull
            pos_index[(a["fichier"].split("/")[-1].rsplit("__", 1)[0], p["position"])] = (fam, p)
            catalogue.append({"affaire": a["affaire"], "position": p["position"], "famille": fam, "materiau": mat,
                              "L": L, "H": H, "quantite": p.get("quantite"), "elements": kinds,
                              "nb_meneaux": sum(1 for x in mull if orient(x["orient"]) == "Ha"),
                              "nb_traverses": sum(1 for x in mull if orient(x["orient"]) == "La"),
                              "nb_vantaux": sum(len(e["vantaux"]) for e in p["elements"]), "poids_kg": p.get("poids_kg"),
                              "modele": p.get("modele"), "assemblage": p.get("assemblage")})
            # dormant
            for sec in [p["dormant"]] + p["elements"]:
                for x in sec.get("profiles", []) + sec.get("parcloses", []):
                    DESIGN[baseref(x["ref"])][clean_desc(x["desc"])] += 1
            for x in p["dormant"]["profiles"]:
                o = orient(x["orient"]); portee = {"D": H, "G": H, "Ha": H, "H": L, "B": L, "La": L}.get(o)
                coupes[(fam, "dormant", baseref(x["ref"]), o)][coupe_norm(x["coupe"])] += 1
                if portee and simple:
                    A["dormant"].add((fam, " + ".join(kinds), baseref(x["ref"]), ROLE_ORIENT.get(o, o),
                                      "H dormant" if o in ("D", "G", "Ha") else "L dormant"), x["longueur"] - portee, ex)
            for e in p["elements"]:
                k = elem_kind(e["typologie"]); vts = e["vantaux"]
                rac = e["params"].get("Raccord au sol")
                for f in e["ferrures"]:
                    quinc[(fam, k)][f"{f['ref'] or ''} {f['desc'][:50]}".strip()] += f["qte"]
                # liens vantail <-> dormant (élément unique = porte / ouvrant seul dans le dormant)
                if vts and fam.startswith("unico pliante"):
                    n = len(vts)
                    A["liens_L_pliante"].add((fam, "Σ Wv = L − c + 20·n (n = nb de vantaux)"), L + 20 * n - sum(v["L"] for v in vts), ex)
                    A["liens_H"].add((fam, k, rac), vts[0]["H"] - H, ex)
                elif vts and simple:
                    A["liens_H"].add((fam, k, rac), vts[0]["H"] - H, ex)
                    A["liens_L"].add((fam, k, len(vts)), sum(v["L"] for v in vts) - L, ex)
                # profils de vantail : portée = vantail le plus proche
                for x in e["profiles"]:
                    o = orient(x["orient"])
                    coupes[(fam, k, baseref(x["ref"]), o)][coupe_norm(x["coupe"])] += 1
                    if not vts or o not in ("D", "G", "H", "B"):
                        continue
                    dims = [v["H"] if o in ("D", "G") else v["L"] for v in vts]
                    portee = min(dims, key=lambda d: abs(x["longueur"] - d))
                    A["vantail"].add((fam, k, baseref(x["ref"]), ROLE_ORIENT[o],
                                      "H vantail" if o in ("D", "G") else "L vantail"), x["longueur"] - portee, ex)
                # vitrages
                gl = e["vitrages"]
                if vts and len(gl) == 1 and len({(v["L"], v["H"]) for v in vts}) == 1:
                    A["vitrage"].add((fam, k, "largeur vitrage = L vantail + c"), gl[0]["L"] - vts[0]["L"], ex)
                    A["vitrage"].add((fam, k, "hauteur vitrage = H vantail + c"), gl[0]["H"] - vts[0]["H"], ex)
                if k == "fixe" and simple and len(gl) == 1:
                    A["vitrage"].add((fam, "fixe seul", "largeur vitrage = L dormant + c"), gl[0]["L"] - L, ex)
                    A["vitrage"].add((fam, "fixe seul", "hauteur vitrage = H dormant + c"), gl[0]["H"] - H, ex)
                # parcloses
                if len(gl) == 1:
                    g = gl[0]
                    for x in e["parcloses"]:
                        o = orient(x["orient"]); c = coupe_norm(x["coupe"])
                        if o in ("D", "G") and c == "90-90":
                            A["parcloses"].add((baseref(x["ref"]), "montants D/G = H vitrage + c"), x["longueur"] - g["H"], ex)
                        elif o in ("H", "B") and c == "90-90":
                            A["parcloses"].add((baseref(x["ref"]), "traverses H/B = L vitrage + c"), x["longueur"] - g["L"], ex)
                for x in e["parcloses"]:
                    for g in gl:
                        options_parclose[(fam, mat, epaisseur(g["desc"]))][baseref(x["ref"]) + " " + x["desc"][:30]] += 1
                        break
                if vts:
                    bas = sorted({baseref(x["ref"]) for x in e["profiles"] if orient(x["orient"]) == "B"})
                    options_bas[(fam, k, rac)][" + ".join(bas)] += 1

    # plans : PL / PLD
    for r in plans:
        key = (r["fichier"].rsplit("__", 1)[0], r["position"])
        hit = pos_index.get(key)
        if not hit:
            continue
        fam, p = hit
        vts = [v for e in p["elements"] for v in e["vantaux"]]
        if not vts:
            continue
        rac = next((e["params"].get("Raccord au sol") for e in p["elements"] if e["vantaux"]), None)
        ex = f"{r['fichier'].split('__')[-2] if r['fichier'].count('__') > 1 else r['fichier']} / {r['position']}"
        wvs = max(v["L"] for v in vts); tot = sum(v["L"] for v in vts)
        for pl in r["PL"]:
            pl = pl / 10 if pl > 3000 else pl     # la virgule décimale disparaît dans le texte des plans
            if abs(wvs - pl) < 200:
                A["pl"].add((fam, "PL vantail de service = Wvs − c"), wvs - pl, ex)
            elif abs(tot - pl) < 250 and len(vts) > 1:
                A["pl"].add((fam, "PL total 2 vantaux = (Wvs + Wvf) − c"), tot - pl, ex)
        for pld in r["PLD"]:
            if pld < 4000:
                A["pld"].add((fam, rac, "PLD = Hv − c"), vts[0]["H"] - pld, ex)

    def nommer(rows):
        for r in rows:
            if "ref" in r:
                r["designation"] = DESIGN[r["ref"]].most_common(1)[0][0] if DESIGN[r["ref"]] else ""
        return rows

    res = {
        "meta": {"genere_le": date.today().isoformat(), "source": "dossiers de fabrication ForsterPro, Z:\\BE-RAD\\Forsterpro-France\\Affaires",
                 "affaires": sorted({a["affaire"] for a in aff}), "nb_positions": len(catalogue),
                 "convention": "cote = portée + constante (mm) ; constante = valeur la plus fréquente ; voir statut et part_mode"},
        "liens_vantail_dormant": {
            "hauteur_vantail": A["liens_H"].rows(["famille", "typologie", "raccord_au_sol"]),
            "largeur_vantaux": A["liens_L"].rows(["famille", "typologie", "nb_vantaux"]),
            "largeur_vantaux_repliable": A["liens_L_pliante"].rows(["famille", "formule"]),
        },
        "passage_libre": A["pl"].rows(["famille", "regle"]) + A["pld"].rows(["famille", "raccord_au_sol", "regle"]),
        "vitrages": A["vitrage"].rows(["famille", "typologie", "regle"]),
        "parcloses": nommer(A["parcloses"].rows(["ref", "regle"])),
        "profils_dormant": nommer(A["dormant"].rows(["famille", "typologie", "ref", "role", "portee"])),
        "profils_vantail": nommer(A["vantail"].rows(["famille", "typologie", "ref", "role", "portee"])),
        "coupes": [{"famille": k[0], "champ": k[1], "ref": k[2], "role": ROLE_ORIENT.get(k[3], k[3]), "coupes": dict(v)}
                   for k, v in sorted(coupes.items(), key=lambda kv: tuple(str(x) for x in kv[0]))],
        "options_articles": {
            "parclose_selon_remplissage": [{"serie": k[0], "materiau": k[1], "epaisseur_remplissage_mm": k[2], "parcloses": dict(v)}
                                           for k, v in sorted(options_parclose.items(), key=lambda kv: tuple(str(x) for x in kv[0]))],
            "traverse_basse_vantail_selon_raccord": [{"famille": k[0], "typologie": k[1], "raccord_au_sol": k[2], "profils_bas": dict(v)}
                                                     for k, v in sorted(options_bas.items(), key=lambda kv: tuple(str(x) for x in kv[0]))],
        },
        "quincaillerie_observee": [{"famille": k[0], "typologie": k[1], "articles_qte_cumulee": dict(v.most_common())}
                                   for k, v in sorted(quinc.items())],
        "debit_optimise": {"parametres_observes": {k: dict(v) for k, v in debit.items()}, "barres": barres},
        "positions": catalogue,
    }
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    n = sum(len(v) if isinstance(v, list) else 0 for v in res.values())
    print(f"{OUT.name} : {len(catalogue)} positions, "
          + ", ".join(f"{k} {len(v)}" for k, v in res.items() if isinstance(v, list)))


if __name__ == "__main__":
    main()
