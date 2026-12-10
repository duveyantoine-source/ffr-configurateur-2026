"""Recalcule chaque position LogiKal avec le moteur et compare pièce par pièce.

Sortie : docs/rapport_verification.md + code retour 1 si un écart dépasse la tolérance.
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict

from .derivation import aligner
from .moteur import calculer, regles
from .observations import RACINE, charger, emplacements

# Écarts expliqués : l'export standard du 30/11/2026 est antérieur à la mise à jour de la base LogiKal
# utilisée pour les positions « spé » (10/12/2026). Les règles suivent la base la plus récente.
CONNUS = {
    ("bons_unico.json", "985.631F.ND"): "pièces d'étanchéité semi-fixe : une seule référence selon la position du semi-fixe (fiche montage), l'ancien export listait les deux",
    ("bons_unico.json", "985.632F.ND"): "idem 985.631",
    ("bons_unico.json", "987702"): "article inactif remplacé par 987.004 + 987.005 + 987.006 (analyse matière récente, décision 10/12/2026)",
    ("bons_unico.json", "985.304F.ND"): "base LogiKal mise à jour : longueurs 985.304 / 985.305 inversées sur le vantail (somme identique)",
    ("bons_unico.json", "985.305F.ND"): "base LogiKal mise à jour : longueurs 985.304 / 985.305 inversées sur le vantail (somme identique)",
}
TOL = {"profile": 0.11, "parclose": 0.11, "vitrage_l": 1, "vitrage_h": 1, "joint": 15}


def slots_calcules(res):
    """Remet le résultat du moteur sous forme d'emplacements comparables à l'export."""
    pos = {"champs": [{"id": cid, "type": next((x.get("type_champ") for x in pcs if x.get("type_champ")), ""),
                       "pieces": [dict(x, qte=x.get("qte", 1)) for x in pcs]} for cid, pcs in res["champs"].items()]}
    for ch in pos["champs"]:
        for x in ch["pieces"]:
            if x["cat"] == "joint":
                x["metres"] = x["metres"]
    return dict(emplacements(pos))


def verifier():
    obs = charger()
    gab, _, _ = regles()
    lignes, bilan, ecarts_tot = [], Counter(), []
    for g, positions in sorted(obs.items()):
        aligner(positions)
        for p in positions:
            pr = p["params"]
            res = calculer(g[0], g[1], g[2], pr["W"], pr["H"], pr["Hv"], pr["Wvs"], pr["Wvf"])
            calc = slots_calcules(res)
            ecarts = []
            for k, v in p["slots"].items():
                cat = k[2]
                kk = k if k in calc else None
                if kk is None:
                    # le type de champ n'est pas porté dans la clé calculée : recherche par champ + reste
                    alt = [c for c in calc if c[0] == k[0] and c[2:] == k[2:]]
                    kk = alt[0] if alt else None
                if kk is None:
                    ecarts.append((k, v["valeur"], None)); continue
                c = calc[kk]["valeur"]
                tol = TOL.get(cat, 0)
                if abs(c - v["valeur"]) > tol:
                    ecarts.append((k, v["valeur"], c))
            connus = [e for e in ecarts if (p["source"], e[0][3] if len(e[0]) > 3 else None) in CONNUS]
            ecarts = [e for e in ecarts if e not in connus]
            bilan["ecarts_expliques"] += len(connus)
            bilan["positions"] += 1
            bilan["pieces"] += len(p["slots"])
            bilan["ecarts"] += len(ecarts)
            lignes.append((g, p["nom"], p["source"], len(p["slots"]), ecarts, connus))
            ecarts_tot += [(g, p["nom"], *e) for e in ecarts]
    return lignes, bilan, ecarts_tot


def rapport(lignes, bilan, ecarts):
    gab, joints, boutons = regles()
    st = Counter(l["statut"] for g in gab.values() for l in g["pieces"])
    out = ["# Rapport de vérification des règles", "",
           f"Positions LogiKal recalculées : **{bilan['positions']}** — lignes comparées : **{bilan['pieces']}** — "
           f"écarts non expliqués : **{bilan['ecarts']}** — écarts expliqués (mise à jour base LogiKal) : **{bilan['ecarts_expliques']}**", "",
           "Tolérances : profilés et parcloses ±0,1 mm, vitrages ±1 mm, joints ±15 mm (édités au cm, allongement LogiKal ≈ 3 %).", "",
           "## Statut des règles", "",
           "| Statut | Nombre | Signification |", "|---|---|---|",
           f"| validée | {st['validée']} | formule confirmée par au moins une variation de cote (positions « spé » ou mutualisation entre figures) |",
           f"| déduite | {st['déduite']} | formule cohérente avec les positions standard seulement (cotes standard PL 900 × 2100) |",
           f"| constante | {st['constante']} | quantité fixe par figure (ferrures, accessoires) |",
           f"| table | {st['table']} | boutons autotaraudeurs selon la longueur des parcloses (regles/boutons.json) |",
           f"| approchée | {st['approchée']} | joints de dormant : formule linéaire ±10 mm, à confirmer |",
           f"| variable / échec | {st['variable'] + st['ECHEC']} | à arbitrer (voir ci-dessous) |", "",
           "## Résultat par position", "", "| Gabarit | Position | Export | Lignes | Résultat |", "|---|---|---|---|---|"]
    for g, nom, src, n, e, c in lignes:
        res = "OK" if not e else f"{len(e)} écart(s)"
        if c:
            res += f" ({len(c)} expliqué(s))"
        out.append(f"| {'/'.join(g)} | {nom} | {src.replace('bons_', '').replace('.json', '')} | {n} | {res} |")
    out += ["", "## Écarts expliqués", ""] + [f"- `{r}` (export {s}) : {t}" for (s, r), t in CONNUS.items()]
    if ecarts:
        out += ["", "## Détail des écarts", "", "| Gabarit | Position | Emplacement | LogiKal | Calcul |", "|---|---|---|---|---|"]
        for g, nom, k, v, c in ecarts:
            out.append(f"| {'/'.join(g)} | {nom} | {' '.join(str(x) for x in k)} | {v} | {c} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    l, b, e = verifier()
    (RACINE / "docs/rapport_verification.md").write_text(rapport(l, b, e))
    print(dict(b))
    for x in e[:40]:
        print(x)
    sys.exit(1 if b["ecarts"] else 0)
