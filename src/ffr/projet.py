"""Affaires (projets) : stockage et calcul global.

Phase 1 : un fichier JSON par affaire dans data/projets (disque partagé).
Phase 2 : remplacer Stockage par une implémentation Supabase (même interface : lister, lire, ecrire, supprimer).
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import uuid
from pathlib import Path

from .config import config
from .debit import optimiser, pieces_a_debiter
from .matiere import besoin_matiere, cout_revient, description_position
from .position import calculer_position, normaliser


class StockageFichiers:
    def __init__(self, dossier: str | None = None):
        self.dossier = Path(dossier or config()["dossier_projets"])
        self.dossier.mkdir(parents=True, exist_ok=True)

    def _chemin(self, pid):
        if not pid.replace("-", "").isalnum():
            raise ValueError("identifiant invalide")
        return self.dossier / f"{pid}.json"

    def lister(self):
        out = []
        for f in sorted(self.dossier.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            out.append({k: d.get(k) for k in ("id", "nom", "client", "reference", "modifie_le", "cree_le")}
                       | {"nb_positions": len(d.get("positions", []))})
        return sorted(out, key=lambda x: x.get("modifie_le") or "", reverse=True)

    def lire(self, pid):
        return json.loads(self._chemin(pid).read_text(encoding="utf-8"))

    def ecrire(self, projet):
        projet["modifie_le"] = dt.datetime.now().isoformat(timespec="seconds")
        tmp = self._chemin(projet["id"]).with_suffix(".tmp")
        tmp.write_text(json.dumps(projet, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._chemin(projet["id"]))
        return projet

    def supprimer(self, pid):
        self._chemin(pid).unlink(missing_ok=True)


def nouveau_projet(nom="Nouvelle affaire", **kw):
    now = dt.datetime.now().isoformat(timespec="seconds")
    return {"id": uuid.uuid4().hex[:12], "nom": nom, "client": kw.get("client", ""),
            "reference": kw.get("reference", ""), "charge_etudes": kw.get("charge_etudes", ""),
            "notes": "", "cree_le": now, "modifie_le": now,
            "couts": copy.deepcopy(config()["couts_defaut"]), "debit": copy.deepcopy(config()["debit"]),
            "positions": []}


def calculer_affaire(projet: dict) -> dict:
    """Calcule toutes les positions, le débit global, le besoin matière et les coûts."""
    couts = {**config()["couts_defaut"], **(projet.get("couts") or {})}
    calculs, erreurs = [], []
    for p in projet.get("positions", []):
        try:
            calculs.append(calculer_position(normaliser(copy.deepcopy(p))))
        except Exception as e:   # une position invalide ne bloque pas l'affaire
            erreurs.append({"id": p.get("id"), "repere": p.get("repere"), "erreur": str(e)})
    debit = optimiser(pieces_a_debiter(calculs), projet.get("debit"))
    taux = {d["ref"]: d["taux_chute"] for d in debit["profils"]}
    for c in calculs:
        c["cout"] = cout_revient(c, couts, taux)
        c["description"] = description_position(c)
    mat = besoin_matiere(calculs, debit, couts)
    total_offre = round(sum(c["cout"]["prix_total"] for c in calculs), 2)
    total_cr = round(sum(c["cout"]["cout_revient"] * c["position"]["quantite"] for c in calculs), 2)
    return {"projet": projet, "couts": couts, "calculs": calculs, "debit": debit, "matiere": mat,
            "erreurs": erreurs, "total_offre": total_offre, "total_cout_revient": total_cr,
            "date": dt.date.today().strftime("%d/%m/%Y")}
