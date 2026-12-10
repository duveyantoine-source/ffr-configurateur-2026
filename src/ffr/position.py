"""Position = figure + cotes + options -> nomenclature complète, contrôles, poids.

Options gérées :
  - DIN G / D (pièces d'étanchéité et de remplissage côté semi-fixe, kits de gâches des packs)
  - paumelles 2 / 3 par vantail
  - pack de quincaillerie classé (CR2, CR3, anti-panique...) qui remplace la serrure standard
  - épaisseur de remplissage -> parclose et joints de vitrage (tableaux Forster data/parclosage.json, épaisseur × matière alu/acier/inox), surcharges manuelles
  - articles retirés / ajoutés à la main
"""
from __future__ import annotations

import copy
import uuid

from . import catalogue as cat
from .config import lien_docuportal
from .moteur import REF_PAUMELLE, calculer, controles

DEFAUT = {
    "repere": "", "quantite": 1, "serie": "unico", "sens": "int", "figure": "001",
    "W": 1093.0, "H": 2182.0, "Hv": 2125.0, "Wvs": 1003.0, "Wvf": 0.0,
    "din": None, "paumelles": 3,
    "classement": {"effraction": "", "feu": "", "antipanique": False},
    "pack": "standard",
    "vitrage": {"epaisseur": None, "description": "Sans vitrage", "parclose": None, "masse_m2": None,
                "joint_int": None, "joint_ext": None,
                "matiere": None},   # matière de parclose : alu (défaut) / acier / inox — choix auto selon l'épaisseur
    "sans": [], "ajouts": [], "statut": "brouillon", "notes": "",
    "documents": True,   # False : position conservée dans l'affaire mais exclue de la génération des documents
    "traverses": [],   # traverses intermédiaires : [{"champ": id du champ, "cote": mm depuis le bas du champ}]
}

# Pièces DIN : (DIN G, DIN D)
PAIRES_DIN = [("985.632F.ND", "985.631F.ND"),   # étanchéité semi-fixe Unico
              ("905.703F.ND", "905.702F.ND"),   # étanchéité Presto
              ("916.320F.ND", "916.322F.ND")]   # remplissage changement de profil


def nouvelle(**kw) -> dict:
    p = copy.deepcopy(DEFAUT)
    p.update({k: v for k, v in kw.items() if k in DEFAUT or k == "id"})
    p.setdefault("id", uuid.uuid4().hex[:10])
    return normaliser(p)


def depuis_bibliotheque(gid: str, repere: str = "") -> dict:
    e = next(x for x in cat.bibliotheque() if x["id"] == gid)
    return nouvelle(repere=repere or f"{e['sens'].capitalize()} {e['figure']}", serie=e["serie"], sens=e["sens"],
                    figure=e["figure"], W=e["W"], H=e["H"], Hv=e["Hv"], Wvs=e["Wvs"], Wvf=e["Wvf"])


def normaliser(p: dict) -> dict:
    """Complète les options manquantes et applique les liens de cotes (sans fixe / sans imposte)."""
    base = copy.deepcopy(DEFAUT)
    for k, v in base.items():
        if k not in p or p[k] is None and k not in ("din",):
            p[k] = v
        elif isinstance(v, dict):
            p[k] = {**v, **(p[k] or {})}
    for k in ("W", "H", "Hv", "Wvs", "Wvf"):
        p[k] = float(p[k] or 0)
    p["quantite"] = max(1, int(p["quantite"] or 1))
    p["documents"] = p.get("documents") is not False
    p["paumelles"] = 2 if int(p["paumelles"] or 3) == 2 else 3
    f = cat.info_figure(p["figure"])
    if f["nb_vantaux"] == 1:
        p["Wvf"] = 0.0
    elif p["Wvf"] <= 0:
        p["Wvf"] = p["Wvs"]
    g = cat.gabarits()[f"{p['serie']}|{p['sens']}|{p['figure']}"]
    liens = g.get("liens", {})
    if "Wv" in liens:
        tot = p["W"] - liens["Wv"]["c"]
        if f["nb_vantaux"] == 1:
            p["Wvs"] = tot
        else:
            p["Wvs"] = min(max(p["Wvs"], tot / 2), tot)
            p["Wvf"] = tot - p["Wvs"]
    if "Hv" in liens:
        p["Hv"] = p["H"] - liens["Hv"]["c"]
    if not p.get("din"):
        p["din"] = cat.din_defaut(p["figure"])
    v = p["vitrage"]
    if not v.get("epaisseur"):
        v["epaisseur"] = cat.vitrages()[p["serie"]]["defaut"]
    if v.get("matiere") not in cat.parclosage()["matieres"]:
        v["matiere"] = cat.parclosage()["matiere_defaut"]
    p["liens"] = sorted(liens)
    champs_ok = {e["champ"] for e in g["pieces"] if e["cat"] in ("vitrage_l", "vitrage_h")}
    tr = []
    for t in p.get("traverses") or []:
        if isinstance(t, dict) and str(t.get("champ")) in champs_ok:
            c = t.get("cote")
            tr.append({"champ": str(t["champ"]), "cote": None if c in (None, "") else round(float(c), 1)})
    p["traverses"] = tr
    return p


def passage_libre(p: dict) -> dict:
    s = p["serie"]
    if s == "unico":
        return {"largeur": p["Wvs"] + p["Wvf"] - (186 if p["Wvf"] else 103),
                "largeur_service": p["Wvs"] - 103, "hauteur": p["Hv"] - 25}
    return {"largeur": p["Wvs"] + p["Wvf"] - (156 if p["Wvf"] else 93),
            "largeur_service": p["Wvs"] - 93, "hauteur": p["Hv"] - 20}


def choix_parclosage(p: dict, alertes: list | None = None) -> dict:
    """Parclose, joints de vitrage et pont de feuillure retenus pour l'épaisseur et la matière de la position :
    solution automatique des tableaux Forster (data/parclosage.json), surchargée par les choix manuels."""
    alertes = alertes if alertes is not None else []
    v = p["vitrage"]
    ep, mat = v["epaisseur"], v.get("matiere")
    sols = cat.solutions_parclosage(p["serie"], ep, mat)
    nom_mat = cat.parclosage()["matieres"].get(mat, mat)
    if not sols:
        lo, hi = cat.plage_parclosage(p["serie"])
        alertes.append(f"aucune parclose {nom_mat.lower()} {p['serie']} pour un vitrage de {ep:g} mm "
                       f"(tableaux Forster : {lo}–{hi} mm) : parclose et joints de l'export standard conservés")
        retenue = {}
    else:
        retenue = dict(sols[0])
        if retenue["ecart"]:
            alertes.append(f"vitrage {ep:g} mm : parclose choisie pour {retenue['y']:g} mm (tableaux au mm près)")
        if mat == "alu" and retenue["statut"] != "tableau Forster" and not (p["serie"] == "presto" and float(ep) == 9):
            alertes.append(f"parclose alu {p['serie']} {retenue['parclose']} : {retenue['statut']}")
    for role in ("parclose", "joint_int", "joint_ext"):
        if v.get(role):
            retenue[role] = v[role]
            retenue["manuel"] = True
    if retenue.get("manuel") and sols and not any(all(s[r] == retenue.get(r) for r in ("parclose", "joint_int", "joint_ext"))
                                                  for s in sols):
        alertes.append(f"combinaison parclose / joints choisie à la main hors tableau Forster pour {ep:g} mm : à vérifier")
    return {"retenue": retenue, "solutions": sols}


def _substitutions(p: dict, alertes: list, choix: dict | None = None) -> dict:
    """Référence standard -> référence retenue (vitrage, DIN)."""
    sub = {}
    roles = cat.vitrages()[p["serie"]]["roles"]
    ret = (choix or choix_parclosage(p, alertes))["retenue"]
    for role, ref_std in roles.items():
        choisi = ret.get(role)
        if choisi and choisi != ref_std:
            sub[ref_std] = choisi
    gauche = p["din"] == "G"
    for g, d in PAIRES_DIN:
        if gauche:
            sub.setdefault(d, g)
        else:
            sub.setdefault(g, d)
    return sub


def _lignes_pack(p: dict, nb_vantaux: int, alertes: list):
    pk = cat.pack(p["pack"])
    if not pk:
        alertes.append(f"pack {p['pack']} introuvable")
        return [], None
    hf = p["Hv"]   # hauteur de feuillure approchée par la hauteur vantail
    din = p["din"]
    ap = bool(p["classement"].get("antipanique"))
    out, paum = [], None

    def garder(it, secondaire=False):
        lib = (it.get("libelle") or "").strip()
        low = lib.lower()
        if not it.get("ref"):
            return False
        if it.get("hauteur_feuillure"):
            a, b = it["hauteur_feuillure"]
            if not (a <= hf <= b):
                return False
        if "din g" in low and din != "G" or "din d" in low and din != "D":
            return False
        if "exit" in low and not ap:
            return False
        if "1vtl" in low.replace(" ", "") and nb_vantaux != 1:
            return False
        if "2vtx" in low.replace(" ", "") and nb_vantaux != 2:
            return False
        if "rouleau" in low:
            return False
        return True

    for it in pk["vantail_principal"]:
        if garder(it):
            if str(it["ref"]).replace(".", "").startswith("907662"):
                paum = int(it["qte"])
                continue
            out.append({"ref": it["ref"], "qte": it["qte"] or 1, "libelle": it["libelle"], "vantail": "principal"})
    if nb_vantaux == 2:
        for it in pk.get("vantail_secondaire") or []:
            if garder(it, True):
                if str(it["ref"]).replace(".", "").startswith("907662"):
                    continue
                out.append({"ref": it["ref"], "qte": it["qte"] or 1, "libelle": it["libelle"], "vantail": "secondaire"})
    sans_ref = [it["libelle"] for it in pk["vantail_principal"] if not it.get("ref") and it.get("libelle")
                and it["libelle"] not in ("Ou",)]
    if sans_ref:
        alertes.append(f"pack {pk['titre']} : à définir hors base ({', '.join(sorted(set(sans_ref)))})")
    alertes.append(f"pack {pk['titre']} : hauteur de feuillure prise = hauteur vantail ({hf:.0f} mm), à confirmer")
    return out, paum


def calculer_position(p: dict) -> dict:
    p = normaliser(copy.deepcopy(p))
    f = cat.info_figure(p["figure"])
    alertes = []
    parclo = choix_parclosage(p, alertes)
    sub = _substitutions(p, alertes, parclo)
    r = calculer(p["serie"], p["sens"], p["figure"], W=p["W"], H=p["H"], Hv=p["Hv"],
                 Wvs=p["Wvs"], Wvf=p["Wvf"], paumelles=p["paumelles"], traverses=p["traverses"])
    alertes += r["alertes"]
    pack_lignes, pack_paum = ([], None)
    if p["pack"] and p["pack"] != "standard":
        pack_lignes, pack_paum = _lignes_pack(p, f["nb_vantaux"], alertes)
    sans = set(p.get("sans") or [])
    champs = {}
    premier_porte = None
    for cid, pcs in r["champs"].items():
        out = []
        for x in pcs:
            x = dict(x)
            if x.get("ref") in sub:
                x["ref_standard"] = x["ref"]
                x["ref"] = sub[x["ref"]]
            if x.get("ref") in sans:
                continue
            if pack_lignes and x["cat"] == "ferrure" and x.get("ref") != REF_PAUMELLE:
                continue      # serrure standard remplacée par le pack
            out.append(x)
        champs[cid] = out
        if premier_porte is None and out and out[0].get("type_champ") == "porte":
            premier_porte = cid
    if premier_porte is None:
        premier_porte = next(iter(champs))
    for it in pack_lignes:
        a = cat.article(it["ref"])
        champs[premier_porte].append({"cat": "ferrure", "ref": cat.ref_affichee(it["ref"]),
                                      "desc": a.get("designation") or it["libelle"], "qte": it["qte"],
                                      "type_champ": "porte", "origine": f"pack ({it['vantail']})"})
    for it in p.get("ajouts") or []:
        if not it.get("ref"):
            continue
        cid = it.get("champ") or premier_porte
        champs.setdefault(cid, [])
        a = cat.article(it["ref"])
        champs[cid].append({"cat": it.get("cat") or "accessoire", "ref": cat.ref_affichee(it["ref"]),
                            "desc": a.get("designation") or it.get("desc", ""), "qte": float(it.get("qte") or 1),
                            "type_champ": champs[cid][0].get("type_champ") if champs[cid] else "porte",
                            "origine": "ajout manuel"})
    if pack_paum and p["paumelles"] != pack_paum:
        alertes.append(f"le pack prévoit {pack_paum} paumelles par vantail, la position en compte {p['paumelles']}")

    # désignations, liens, types de champ
    for cid, pcs in champs.items():
        for x in pcs:
            a = cat.article(x.get("ref"))
            x["designation"] = a.get("designation") or x.get("desc") or ""
            x["lien"] = lien_docuportal(x.get("ref"))
            if x["cat"] == "vitrage":
                x["designation"] = f"{p['vitrage'].get('description') or 'Remplissage'}, {p['vitrage']['epaisseur']:g} mm"
    res = {"gabarit": r["gabarit"], "params": r["params"], "champs": champs}
    masse = float(p["vitrage"].get("masse_m2") or 0) or cat.vitrages()["masse_verre_kg_m2_par_mm"] * float(p["vitrage"]["epaisseur"])
    alertes += controles(res, paumelles=p["paumelles"], poids_vitrage_kg_m2=masse)
    poids = _poids(champs, masse)
    return {"position": p, "figure": f, "champs": champs, "alertes": alertes, "masse_vitrage_m2": masse,
            "passage_libre": passage_libre(p), "poids": poids, "parclosage": parclo,
            "types_champs": {cid: (pcs[0].get("type_champ") if pcs else "") for cid, pcs in champs.items()}}


def _poids(champs, masse_m2):
    prof = sum(x["longueur"] / 1000 * (cat.article(x.get("ref")).get("poids_kg_par_unite") or 0) * x.get("mult", 1)
               for pcs in champs.values() for x in pcs if x["cat"] in ("profile", "parclose"))
    vit = sum(x["largeur"] * x["hauteur"] / 1e6 * masse_m2 * x.get("mult", 1)
              for pcs in champs.values() for x in pcs if x["cat"] == "vitrage")
    return {"profiles_kg": round(prof, 1), "remplissages_kg": round(vit, 1), "total_kg": round(prof + vit, 1)}


def lignes(calc: dict):
    """Nomenclature à plat : une ligne par pièce avec quantité totale (× quantité de position et × mult)."""
    q = calc["position"]["quantite"]
    out = []
    for cid, pcs in calc["champs"].items():
        for x in pcs:
            m = x.get("mult", 1) or 1
            out.append({**x, "champ": cid, "qte_pos": (x.get("qte") or 1) * m, "qte_tot": (x.get("qte") or 1) * m * q})
    return out
