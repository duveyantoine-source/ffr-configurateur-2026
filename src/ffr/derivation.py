"""Déduction des règles du configurateur à partir des exports LogiKal.

Sortie : regles/gabarits.json (une entrée par gabarit série|sens|figure).

Règles par catégorie :
  * profilés, parcloses, vitrages : formule linéaire en W, H, Hv, Wvs, Wvf
      (recherche exhaustive de coefficients simples, mutualisation entre figures)
  * joints : longueur = f × base + c, base = somme des parcloses du champ, périmètre des vantaux…
      (modèle physique commun à toutes les figures) ; à défaut formule linéaire « approchée »
  * ferrures / accessoires : quantité fixe par gabarit, sauf boutons autotaraudeurs
      (table par longueur de parclose, cf. regles/boutons.json)
"""
from __future__ import annotations

import itertools
import json
from collections import defaultdict

import numpy as np

from .observations import RACINE, charger, emplacements

VARS = ["W", "H", "Hv", "Wvs", "Wvf"]
COEF_LG = [-1, -0.5, 0, 0.5, 1]
TOL = {"profile": 0.11, "parclose": 0.11, "vitrage_l": 0.6, "vitrage_h": 0.6}
TOL_JOINT = 10.0  # mm (les joints sont édités au cm)
NORMALISATION = {"985.301F.ND": "975.301F.ND"}   # décision Antoine 10/12/2026 (joint omnia)
REF_BOUTON = "906.579F.ND"


def _combos(coefs):
    c = np.array(list(itertools.product(coefs, repeat=len(VARS))), dtype=float)
    return c, (c != 0).sum(1), (np.abs(c) == 0.5).sum(1)


COMBOS = _combos(COEF_LG)
COMBOS_JOINT = _combos([-2, -1, -0.5, 0, 0.5, 1, 2])


def ajuster(X, y, tol, combos=None):
    C, nterm, demi = combos or COMBOS
    res = y[:, None] - X @ C.T
    k = np.round(res.mean(0), 1)
    dev = np.abs(res - k).max(0)
    ok = (dev <= tol) & (nterm > 0)
    if not ok.any():
        return None
    score = np.abs(k) + 40 * nterm + 15 * demi + dev
    score[~ok] = np.inf
    i = int(score.argmin())
    return C[i], float(k[i]), float(dev[i])


# ---------------------------------------------------------------- expressions physiques
# Une cote débitée = une portée réelle + une constante de déduction. Les portées admises dépendent
# du champ et de la direction de la pièce (largeur / hauteur), ce qui évite les combinaisons fortuites.
def _v(**kw):
    return np.array([kw.get(v, 0) for v in VARS], dtype=float)


PORTEES = {
    "W": _v(W=1), "H": _v(H=1), "Hv": _v(Hv=1), "Wvs": _v(Wvs=1), "Wvf": _v(Wvf=1),
    "Wv": _v(Wvs=1, Wvf=1), "W-Wv": _v(W=1, Wvs=-1, Wvf=-1), "(W-Wv)/2": _v(W=0.5, Wvs=-0.5, Wvf=-0.5),
    "H-Hv": _v(H=1, Hv=-1),
}
LARGEUR = ("B", "H", "La")
HAUTEUR = ("D", "G", "Ha")


def portees_admises(type_champ, cat, orientation):
    if cat == "vitrage_l" or orientation in LARGEUR:
        sens = "l"
    elif cat == "vitrage_h" or orientation in HAUTEUR:
        sens = "h"
    else:
        sens = None
    if type_champ == "porte":
        return ["Wvs", "Wvf", "Wv"] if sens == "l" else ["Hv"]
    if sens == "l":
        return ["W", "Wv", "W-Wv", "(W-Wv)/2", "Wvs"]
    if sens == "h":
        return ["H", "Hv", "H-Hv"]
    return list(PORTEES)


FIG_DEUX_FIXES = {"005", "006", "011", "012"}
FIG_UN_FIXE = {"003", "003b", "004", "004b", "009", "009b", "010", "010b"}
REFS_PORTE_DORMANT = {"533.751F.51", "533.752F.51", "533.753F.51", "032.800F.50", "032.803F.50", "032.805F.50",
                      "984.800F.ND", "985.321F.ND"}


def portees_largeur(figure, type_champ, piece, role_fixe=None):
    """Portée en largeur selon le rôle de la pièce dans la figure (cf. docs/methode.md)."""
    if type_champ == "porte":
        return ["Wvs", "Wvf", "Wv"]
    deux = figure in FIG_DEUX_FIXES
    zone_fixe = "(W-Wv)/2" if deux else "W-Wv"
    if type_champ == "fixe":
        if role_fixe == "imposte_porte":
            return ["Wv"]
        return [zone_fixe] if (deux or figure in FIG_UN_FIXE) else ["W", "Wv"]
    # dormant
    coupe = tuple(piece.get("coupe") or ())
    if piece.get("orientation") == "H" and coupe == (135, 135):
        return ["W"]                       # traverse haute pleine largeur
    if piece.get("ref") in REFS_PORTE_DORMANT:
        return ["Wv"]                      # seuil, traverse d'imposte au-dessus de la porte
    if deux or figure in FIG_UN_FIXE:
        return [zone_fixe]                 # traverses basses / intermédiaires des fixes
    return ["W", "Wv"]


def ajuster_portee(X, y, tol, noms, preference=None):
    """Meilleure portée + constante ; à égalité, `preference` (nom) l'emporte."""
    res = []
    for n in noms:
        v = PORTEES[n]
        r = y - X @ v
        k = round(float(r.mean()), 1)
        dev = float(np.abs(r - k).max())
        if dev <= tol:
            res.append((abs(k) - (1000 if n == preference else 0), n, v, k, dev))
    if not res:
        return None
    _, n, v, k, dev = min(res, key=lambda t: t[0])
    return v, k, dev


def formule_txt(coefs, k):
    parts = []
    for c, v in zip(coefs, VARS):
        if c:
            a = abs(c)
            parts.append(f"{'+' if c > 0 else '-'} {'' if a == 1 else f'{a:g}·'}{v}")
    txt = " ".join(parts).lstrip("+ ")
    return txt + (f" {'+' if k > 0 else '-'} {abs(k):g}" if k else "")


# ---------------------------------------------------------------- bases des joints
# profilés de dormant « à joint » (feuillure de porte) : le joint de dormant les suit
PROFILS_A_JOINT = {"533.751F.51", "533.752F.51", "533.753F.51", "032.800F.50", "032.803F.50", "032.805F.50"}


def bases_joint(champ: dict, position: dict) -> dict:
    vit = [p for p in champ["pieces"] if p["cat"] == "vitrage"]
    par = [p for p in champ["pieces"] if p["cat"] == "parclose"]
    vs = [v for c in position["champs"] if c["type"] == "porte" for v in c["vantaux"]]
    return {
        "somme_parcloses": sum(p["longueur"] * p["qte"] for p in par),
        "largeur_vitrages": sum(v["largeur"] * v["qte"] for v in vit),
        "U_vantaux": sum(2 * v["hauteur"] + v["largeur"] for v in vs),
        "perimetre_vantaux": sum(2 * (v["hauteur"] + v["largeur"]) for v in vs),
        "largeur_vantaux": sum(v["largeur"] for v in vs),
        "2Hv_plus_Wv": 2 * vs[0]["hauteur"] + sum(v["largeur"] for v in vs) if vs else 0,
        "perimetre_vantaux_plus_2Hv_plus_Wv": sum(2 * (v["hauteur"] + v["largeur"]) for v in vs)
            + (2 * vs[0]["hauteur"] + sum(v["largeur"] for v in vs) if vs else 0),
        **({"profils_a_joint": sum(p["longueur"] * p["qte"] for p in champ["pieces"]
                                    if p["cat"] == "profile" and p["ref"] in PROFILS_A_JOINT)}
           if champ["type"] == "dormant" else {}),
    }


def modeles_joints(obs) -> dict:
    """{(serie, type_champ, ref): modèle} ajusté sur toutes les figures."""
    data = defaultdict(list)
    for gab, positions in obs.items():
        for p in positions:
            neuf = "spé" in p["source"]
            for ch in p["position"]["champs"]:
                b = bases_joint(ch, p["position"])
                for pc in ch["pieces"]:
                    if pc["cat"] == "joint":
                        ref = NORMALISATION.get(pc["ref"], pc["ref"])
                        data[(gab[0], ch["type"], ref)].append((b, pc["metres"] * 1000, neuf, p["params"]["nb_vantaux"]))
    modeles = {}
    for cle, lst in data.items():
        for perimetre in ("tout", "export_recent"):
            o = [q for q in lst if perimetre == "tout" or q[2]]
            if len(o) < 2:
                continue
            meilleur = None
            noms = set.intersection(*[set(q[0]) for q in o])
            for base in sorted(noms):
                X = np.array([q[0][base] for q in o]); y = np.array([q[1] for q in o])
                nv = np.array([q[3] for q in o], dtype=float)
                if X.std() == 0:
                    continue
                for avec_nv in (False, True):
                    if avec_nv and nv.std() == 0:
                        continue
                    A = np.c_[X, nv, np.ones_like(X)] if avec_nv else np.c_[X, np.ones_like(X)]
                    sol, *_ = np.linalg.lstsq(A, y, rcond=None)
                    err = float(np.abs(y - A @ sol).max()) + (3 if avec_nv else 0)
                    if not 0.95 <= sol[0] <= 1.10:   # LogiKal : longueur de joint = base x ~1,03
                        err += 50
                    if meilleur is None or err < meilleur["_score"]:
                        meilleur = {"base": base, "facteur": round(float(sol[0]), 4),
                                    "par_vantail": round(float(sol[1]), 1) if avec_nv else 0.0,
                                    "constante": round(float(sol[-1]), 1),
                                    "ecart_max": round(float(np.abs(y - A @ sol).max()), 1), "_score": err,
                                    "nb_obs": len(o), "donnees": perimetre}
            if meilleur and meilleur["ecart_max"] <= TOL_JOINT:
                meilleur.pop("_score")
                modeles["|".join(cle)] = meilleur
                break
    return modeles


# ---------------------------------------------------------------- boutons autotaraudeurs
def table_boutons(obs) -> dict:
    """Nombre de boutons par parclose en fonction de sa longueur (fonction en escalier)."""
    eqs = defaultdict(set)
    for gab, positions in obs.items():
        for p in positions:
            for ch in p["position"]["champs"]:
                n = sum(pc["qte"] for pc in ch["pieces"] if pc["cat"] == "accessoire" and pc["ref"] == REF_BOUTON)
                lg = tuple(sorted(l for pc in ch["pieces"] if pc["cat"] == "parclose" for l in [pc["longueur"]] * pc["qte"]))
                if n and lg:
                    eqs[gab[0]].add((lg, n))
    tables = {}
    for serie, E in eqs.items():
        U = sorted({x for l, _ in E for x in l})
        sol = {}

        def coherent(c):
            return all(sum(c[x] for x in l) == n for l, n in E if all(x in c for x in l))

        def bt(i, prev):
            if i == len(U):
                return True
            for v in range(prev, 12):
                sol[U[i]] = v
                if coherent(sol) and bt(i + 1, v):
                    return True
                del sol[U[i]]
            return False

        bt(0, 2)
        # paliers : on change de valeur à mi-distance entre deux longueurs observées
        paliers, prec = [], None
        for x in U:
            if prec is not None and sol[x] != sol[prec]:
                paliers.append({"a_partir_de": round((x + prec) / 2, 1), "boutons": sol[x]})
            prec = x
        tables[serie] = {"minimum": sol[U[0]], "paliers": paliers,
                         "observations": {str(k): v for k, v in sol.items()},
                         "note": "Déduit des exports LogiKal ; entre deux longueurs observées le seuil est pris au milieu."}
    return tables


def boutons(table: dict, longueurs: list[float]) -> int:
    tot = 0
    for l in longueurs:
        n = table["minimum"]
        for p in table["paliers"]:
            if l >= p["a_partir_de"]:
                n = p["boutons"]
        tot += n
    return tot


# ---------------------------------------------------------------- alignement des champs fixes
def _cle_ligne(ch):
    v = [p for p in ch["pieces"] if p["cat"] == "vitrage"]
    return "imposte" if v and v[0]["hauteur"] < 800 else "principal"


def aligner(positions: list[dict]) -> None:
    """LogiKal ne numérote pas toujours les champs fixes dans le même ordre d'une position à l'autre.
    On cherche, pour chaque position, la permutation des champs fixes (au sein d'une même rangée)
    qui rend toutes les cotes de parcloses/vitrages linéaires sur l'ensemble du gabarit."""
    if len(positions) < 2:
        return
    options = []
    for p in positions[1:]:
        fixes = [c for c in p["position"]["champs"] if c["type"] == "fixe"]
        groupes = defaultdict(list)
        for c in fixes:
            groupes[(_cle_ligne(c), c["nb_champs"])].append(c["id"])
        perms_par_groupe = [list(itertools.permutations(ids)) for ids in groupes.values()]
        ids_ordre = [i for ids in groupes.values() for i in ids]
        maps = []
        for combo in itertools.product(*perms_par_groupe):
            cible = [i for perm in combo for i in perm]
            maps.append(dict(zip(ids_ordre, cible)))
        options.append(maps)

    def echecs(choix):
        slots = defaultdict(list)
        for p, m in zip(positions, [{}] + list(choix)):
            for k, v in p["slots"].items():
                if k[2] in ("parclose", "vitrage_l", "vitrage_h") and k[1] == "fixe":
                    slots[(m.get(k[0], k[0]),) + k[1:]].append(([p["params"][x] for x in VARS], v["valeur"]))
        n = 0
        for k, l in slots.items():
            if len(l) < len(positions):
                n += 1
                continue
            X = np.array([a for a, _ in l]); y = np.array([b for _, b in l])
            if ajuster(X, y, 0.6) is None:
                n += 1
        return n

    meilleur = min(itertools.product(*options), key=echecs)
    for p, m in zip(positions[1:], meilleur):
        if any(k != v for k, v in m.items()):
            p["realignement"] = m
            p["slots"] = {((m.get(k[0], k[0]),) + k[1:]): v for k, v in p["slots"].items()}


# ---------------------------------------------------------------- dérivation principale
def cle_mutualisee(gab, slot, piece):
    if slot[2] in ("profile", "parclose"):
        return (gab[0], gab[1], slot[1], slot[2], piece["ref"], piece.get("orientation"),
                tuple(piece.get("coupe", [])), slot[-1])
    return None


def deriver():
    obs = charger()
    for positions in obs.values():
        aligner(positions)
    joints = modeles_joints(obs)
    tables_b = table_boutons(obs)

    pool = defaultdict(list)
    for gab, positions in obs.items():
        for p in positions:
            for slot, piece in p["slots"].items():
                ck = cle_mutualisee(gab, slot, piece)
                if ck:
                    pool[ck].append(([p["params"][v] for v in VARS], piece["valeur"]))
    pool_f = {}
    for ck, lst in pool.items():
        if len({tuple(a) for a, _ in lst}) > 1:
            r = ajuster_portee(np.array([a for a, _ in lst]), np.array([b for _, b in lst]), TOL[ck[3]],
                               portees_admises(ck[2], ck[3], ck[5]))
            if r:
                pool_f[ck] = r

    regles = {}
    for gab, positions in sorted(obs.items()):
        slots = defaultdict(list)
        for p in positions:
            for slot, piece in p["slots"].items():
                slots[slot].append((p, piece))
        # rôle des champs fixes : imposte au-dessus de la porte = rangée imposte, largeur la plus proche du vantail
        p0 = positions[0]
        roles = {}
        impostes = []
        for ch in p0["position"]["champs"]:
            if ch["type"] != "fixe":
                continue
            v = [x for x in ch["pieces"] if x["cat"] == "vitrage"]
            if v and _cle_ligne(ch) == "imposte" and ch["nb_champs"] == 1:
                impostes.append((abs(v[0]["largeur"] - p0["params"]["Wv"]), ch["id"]))
        if impostes and gab[2] not in ("002", "008"):
            roles[min(impostes)[1]] = "imposte_porte"
        elif impostes:
            roles[impostes[0][1]] = "imposte_porte"
        lignes = []
        for slot, lst in sorted(slots.items(), key=lambda kv: str(kv[0])):
            p0, pc0 = lst[0]
            # référence : l'export le plus récent (positions « spé ») fait foi pour les articles
            recents = [pc for p, pc in lst if "spé" in p["source"]]
            ref_brute = (recents[0] if recents else pc0).get("ref")
            e = {"champ": slot[0], "type_champ": slot[1], "cat": slot[2],
                 "ref": NORMALISATION.get(ref_brute, ref_brute), "desc": pc0.get("desc"),
                 "orientation": pc0.get("orientation"), "n": pc0.get("n"), "coupe": pc0.get("coupe"),
                 "mult": pc0.get("mult", 1), "present": f"{len(lst)}/{len(positions)}"}
            X = np.array([[p["params"][v] for v in VARS] for p, _ in lst])
            y = np.array([pc["valeur"] for _, pc in lst], dtype=float)
            nb_var = len({tuple(a) for a in X.tolist()})
            t = slot[2]
            if t in TOL:
                if pc0.get("apres_delardage") is not None:
                    e["delardage_mm"] = round(pc0["max_dim"] - pc0["apres_delardage"], 1) if pc0.get("max_dim") else None
                ck = cle_mutualisee(gab, slot, pc0)
                r, origine = None, None
                largeur_hors_porte = (t == "vitrage_l" or pc0.get("orientation") in LARGEUR) and slot[1] != "porte"
                if ck in pool_f and not largeur_hors_porte:
                    co, k, dev = pool_f[ck]
                    if np.abs(y - (X @ co + k)).max() <= TOL[t]:
                        r, origine = pool_f[ck], "mutualisée"
                if r is None:
                    pref = None
                    if slot[1] == "porte" and t in ("parclose", "vitrage_l") and (pc0.get("orientation") in LARGEUR or t == "vitrage_l"):
                        pref = "Wvf" if (slot[-1] == 0 and positions[0]["params"]["Wvf"]) else "Wvs"
                    if slot[1] == "porte" and t == "profile" and pc0.get("orientation") in LARGEUR:
                        ns = sorted(x["n"] for x in [pc for _, pc in lst] if x.get("n"))
                        nport = sorted({pc["n"] for pp in positions[:1] for ch in pp["position"]["champs"]
                                        if ch["type"] == "porte" for pc in ch["pieces"] if pc.get("n") and pc["cat"] == "profile"})
                        pref = "Wvs" if (not positions[0]["params"]["Wvf"] or pc0["n"] <= nport[len(nport) // 2 - 1]) else "Wvf"
                    noms = portees_admises(slot[1], t, pc0.get("orientation"))
                    if t == "vitrage_l" or pc0.get("orientation") in LARGEUR:
                        noms = portees_largeur(gab[2], slot[1], pc0, roles.get(slot[0]))
                    r = ajuster_portee(X, y, TOL[t], noms, pref)
                    origine = "gabarit"
                if r is None:
                    e.update(statut="ECHEC", valeurs=y.tolist())
                else:
                    co, k, dev = r
                    e.update(coefs=dict(zip(VARS, co.tolist())), constante=k, formule=formule_txt(co, k),
                             ecart_max=round(dev, 2), origine=origine,
                             statut="validée" if (nb_var > 1 or origine == "mutualisée") else "déduite")
            elif t == "joint":
                cle_j = "|".join((gab[0], slot[1], e["ref"]))
                if cle_j in joints:
                    e.update(modele=cle_j, statut="validée" if joints[cle_j]["nb_obs"] > 1 else "déduite")
                else:
                    r = ajuster(X, y, TOL_JOINT, COMBOS_JOINT)
                    if r:
                        co, k, dev = r
                        e.update(coefs=dict(zip(VARS, co.tolist())), constante=k, formule=formule_txt(co, k),
                                 ecart_max=round(dev, 1), statut="approchée")
                    else:
                        e.update(statut="ECHEC", valeurs=y.tolist())
            else:
                vals = sorted(set(y.tolist()))
                if e["ref"] == REF_BOUTON:
                    e.update(regle="boutons", statut="table")
                elif e["ref"] == "900.100F.ND" and slot[1] in ("porte", "dormant"):
                    # douilles d'écoulement (fiche montage Forster) : trous Ø10 à 80 mm des extrémités,
                    # entraxe max 500 mm -> n = ceil((L - 160) / 500) + 1 par traverse basse drainée,
                    # L = longueur de chambre ≈ largeur du vitrage - 40 mm (calé sur les 77 positions).
                    # vantaux : compté sur le champ porte ; fixes et impostes : compté sur le dormant.
                    e.update(regle="douilles", portee="vantaux" if slot[1] == "porte" else "fixes",
                             statut="table")
                elif len(vals) == 1:
                    e.update(qte=vals[0], statut="constante")
                else:
                    recent = [pc["valeur"] for p, pc in lst if "spé" in p["source"] and p["params"] == positions[0]["params"]]
                    e.update(qte=(recent or [lst[0][1]["valeur"]])[0], statut="variable",
                             valeurs=[{"position": p["nom"], "source": p["source"], "qte": pc["valeur"]} for p, pc in lst])
            lignes.append(e)
        # pièces d'étanchéité du vantail semi-fixe Unico (fiche « Montage du joint, étanchéité porte ») :
        # 985.631 si le semi-fixe est à gauche, 985.632 s'il est à droite — jamais les deux.
        # Export récent Ext 011 DIN G -> 985.632 ; on en déduit DIN D -> 985.631.
        din = next((c["din"] for c in positions[0]["position"]["champs"] if c["type"] == "porte"), None)
        if gab[0] == "unico" and positions[0]["params"]["nb_vantaux"] == 2:
            garder = "985.632F.ND" if din == "G" else "985.631F.ND"
            etan = [e for e in lignes if e["ref"] in ("985.631F.ND", "985.632F.ND")]
            if etan:
                modele = etan[0]
                for e in etan:
                    lignes.remove(e)
                lignes.append(dict(modele, ref=garder, qte=2, statut="constante",
                                   desc="pièce d'étanchéité vantail semi-fixe",
                                   note="selon position du semi-fixe (fiche montage Forster)"))
        # 987702 (article inactif LogiKal) -> 987.004 + 987.005 + 987.006 (analyse matière récente)
        for e in [e for e in lignes if e["ref"] == "987702"]:
            lignes.remove(e)
            for r, d in (("987.004F.ND", "tringle vers le haut"), ("987.005F.ND", "tringle vers le bas"), ("987.006F.ND", "gâche")):
                if not any(x["ref"] == r and x["champ"] == e["champ"] for x in lignes):
                    lignes.append(dict(e, cat="ferrure", ref=r, desc=d, qte=1, statut="constante",
                                       note="remplace 987702 (article inactif)"))
        pr = positions[0]["params"]
        liens = {}
        if gab[2] in ("001", "002", "007", "008"):
            liens["Wv"] = {"formule": "W - c", "c": round(pr["W"] - pr["Wv"], 1),
                           "note": "pas de fixe latéral : la largeur des vantaux découle de W"}
        if gab[2] not in ("002", "004", "004b", "006", "008", "010", "010b", "012"):
            liens["Hv"] = {"formule": "H - c", "c": round(pr["H"] - pr["Hv"], 1),
                           "note": "pas d'imposte : la hauteur du vantail découle de H"}
        regles["|".join(gab)] = {
            "serie": gab[0], "sens": gab[1], "figure": gab[2], "liens": liens,
            "positions": [{"nom": p["nom"], "source": p["source"], "params": p["params"],
                           **({"realignement": p["realignement"]} if "realignement" in p else {})} for p in positions],
            "pieces": lignes}
    return regles, joints, tables_b


if __name__ == "__main__":
    regles, joints, tb = deriver()
    (RACINE / "regles/gabarits.json").write_text(json.dumps(regles, ensure_ascii=False, indent=1))
    (RACINE / "regles/joints.json").write_text(json.dumps(joints, ensure_ascii=False, indent=1))
    (RACINE / "regles/boutons.json").write_text(json.dumps(tb, ensure_ascii=False, indent=1))
    from collections import Counter
    c = Counter(l["statut"] for g in regles.values() for l in g["pieces"])
    print(dict(c))
    for g, v in regles.items():
        for l in v["pieces"]:
            if l["statut"] in ("ECHEC", "variable", "approchée"):
                print(g, l["champ"], l["cat"], l["ref"], l["statut"], l.get("formule", ""), l.get("valeurs", "")[:3] if isinstance(l.get("valeurs"), list) else "")
    print(json.dumps(joints, ensure_ascii=False)[:3000])
