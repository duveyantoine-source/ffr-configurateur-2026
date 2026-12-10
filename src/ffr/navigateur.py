"""Point d'entrée Pyodide (version navigateur / GitHub Pages).

Les affaires sont stockées dans le localStorage du navigateur (une clé par affaire).
"""
from __future__ import annotations

import datetime as dt
import json

from js import localStorage  # type: ignore  # fourni par Pyodide

from .routeur import traiter

PREFIXE = "ffr:projet:"


class StockageNavigateur:
    def _cle(self, pid):
        if not str(pid).replace("-", "").isalnum():
            raise ValueError("identifiant invalide")
        return PREFIXE + pid

    def lister(self):
        out = []
        for i in range(localStorage.length):
            k = localStorage.key(i)
            if not k or not k.startswith(PREFIXE):
                continue
            try:
                d = json.loads(localStorage.getItem(k))
            except Exception:
                continue
            out.append({k2: d.get(k2) for k2 in ("id", "nom", "client", "reference", "modifie_le", "cree_le")}
                       | {"nb_positions": len(d.get("positions", []))})
        return sorted(out, key=lambda x: x.get("modifie_le") or "", reverse=True)

    def lire(self, pid):
        v = localStorage.getItem(self._cle(pid))
        if v is None:
            raise FileNotFoundError(pid)
        return json.loads(v)

    def ecrire(self, projet):
        projet["modifie_le"] = dt.datetime.now().isoformat(timespec="seconds")
        localStorage.setItem(self._cle(projet["id"]), json.dumps(projet, ensure_ascii=False))
        return projet

    def supprimer(self, pid):
        localStorage.removeItem(self._cle(pid))


STOCK = StockageNavigateur()


def requete(methode, chemin, requete_json, corps_json):
    """Appelée depuis JS ; renvoie (statut, type, contenu bytes|str, nom, telecharger)."""
    rq = json.loads(requete_json) if requete_json else {}
    corps = json.loads(corps_json) if corps_json else None
    r = traiter(methode, chemin, rq, corps, STOCK)
    return r.statut, r.type, r.contenu, r.nom, r.telecharger
