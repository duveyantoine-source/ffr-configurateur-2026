"""API de l'application, indépendante du transport.

Utilisée par le serveur Flask (app/serveur.py) et, dans le navigateur, par Pyodide (web/navigateur.js) :
traiter(methode, chemin, requete, corps, stock) -> Reponse.
"""
from __future__ import annotations

import copy
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from urllib.parse import unquote

from . import catalogue as cat
from .config import config
from .connaissances import connaissances
from .documents import DOCUMENTS
from .coupes import coupes_position
from .elevation import dxf, svg
from .excel import classeur
from . import demande as dem
from .position import calculer_position, depuis_bibliotheque, normaliser, nouvelle
from .projet import calculer_affaire, nouveau_projet

CHAMPS_COPIES = ("client", "reference", "charge_etudes", "notes", "couts", "debit", "chiffrage_mo", "remises_groupes", "demande")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass
class Reponse:
    statut: int = 200
    type: str = "application/json"
    contenu: bytes | str | None = None
    nom: str | None = None            # nom de fichier si téléchargement
    telecharger: bool = False
    entetes: dict = field(default_factory=dict)

    @staticmethod
    def json(d, statut=200):
        return Reponse(statut, "application/json", json.dumps(d, ensure_ascii=False))

    @staticmethod
    def erreur(msg, statut=400):
        return Reponse.json({"erreur": msg}, statut)


class Introuvable(Exception):
    pass


def _nom_fichier(txt):
    return re.sub(r"[^\w\- .]", "", txt).strip() or "affaire"


def _projet(stock, pid):
    try:
        return stock.lire(pid)
    except (FileNotFoundError, ValueError, KeyError):
        raise Introuvable("affaire introuvable")


def _repere_libre(pr, base):
    existants = {p["repere"] for p in pr["positions"]}
    if base not in existants:
        return base
    i = 2
    while f"{base} ({i})" in existants:
        i += 1
    return f"{base} ({i})"


def _resume_calcul(c, avec_svg=True, coupes=False):
    """coupes=True (éditeur de position) : repères de coupe sur l'élévation et liste des coupes catalogue."""
    out = {k: c[k] for k in ("position", "figure", "champs", "alertes", "passage_libre", "poids", "types_champs",
                             "cout", "description", "masse_vitrage_m2", "parclosage") if k in c}
    if avec_svg:
        out["svg"] = svg(c, coupes=coupes)
    if coupes:
        out["coupes"] = coupes_position(c)
    return out


def catalogue_json():
    fig = cat.figures()
    return {
        "series": {s: fig["series"][s]["libelle"] for s in cat.SERIES},
        "sens": cat.SENS,
        "figures": {k: cat.info_figure(k) for k in fig["figures"]},
        "bibliotheque": cat.bibliotheque(),
        "packs": [{"id": p["id"], "titre": p["titre"], "criteres": p["criteres"], "descriptif": p.get("descriptif", []),
                   "deux_vantaux": bool(p.get("vantail_secondaire"))} for p in cat.packs()],
        "vitrages": {s: cat.options_vitrage(s) for s in cat.SERIES},
        "classements": {"effraction": ["", "CR2", "CR3"], "feu": ["", "E30", "EI30", "EI60", "EI90"]},
        "docuportal_base": config()["docuportal_base"],
        "couts_defaut": config()["couts_defaut"],
        "sections": {k: "assets/profils/" + v for k, v in cat._index_sections().items()},
        "articles": {k: {"designation": v.get("designation"), "prix": v.get("prix"), "unite": v.get("unite_prix")}
                     for k, v in cat.articles().items()},
    }


def document(a, doc, requete):
    nom = _nom_fichier(a["projet"]["nom"])
    if doc == "excel":
        return Reponse(200, XLSX, classeur(a), f"{nom} - affaire.xlsx", True)
    if doc == "dxf":
        return Reponse(200, "application/dxf", dxf(a["calculs"]).encode("utf-8"), f"{nom} - elevations.dxf", True)
    if doc == "json":
        return Reponse(200, "application/json", json.dumps(a["projet"], ensure_ascii=False, indent=1).encode("utf-8"),
                       f"{nom}.ffr.json", True)
    if doc == "dossier":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for k, (titre, f) in DOCUMENTS.items():
                if k.startswith("parclosage_") and not any(c["position"]["serie"] == k[11:] for c in a["calculs"]):
                    continue   # pas de position de cette série : pas de PDF de parclosage
                z.writestr(f"{nom} - {titre}.pdf", f(a))
            z.writestr(f"{nom} - affaire.xlsx", classeur(a))
            z.writestr(f"{nom} - elevations.dxf", dxf(a["calculs"]))
        return Reponse(200, "application/zip", buf.getvalue(), f"{nom} - dossier.zip", True)
    if doc not in DOCUMENTS:
        raise Introuvable("document inconnu")
    titre, f = DOCUMENTS[doc]
    kw = {"interne": requete.get("interne", "1") != "0"} if doc == "offre" else {}
    return Reponse(200, "application/pdf", f(a, **kw), f"{nom} - {titre}.pdf", requete.get("telecharger") == "1")


def traiter(methode: str, chemin: str, requete: dict | None, corps, stock) -> Reponse:
    requete = requete or {}
    corps = corps or {}
    seg = [unquote(s) for s in chemin.strip("/").split("/")]
    if seg and seg[0] == "api":
        seg = seg[1:]
    m = methode.upper()
    try:
        return _router(m, seg, requete, corps, stock)
    except Introuvable as e:
        return Reponse.erreur(str(e), 404)


def _router(m, seg, rq, d, stock):
    n = len(seg)
    if seg == ["catalogue"] and m == "GET":
        return Reponse.json(catalogue_json())
    if seg == ["connaissances"] and m == "GET":
        return Reponse.json(connaissances())
    if n == 2 and seg[0] == "bibliotheque" and seg[1].endswith(".svg"):
        try:
            c = calculer_position(depuis_bibliotheque(seg[1][:-4]))
        except (StopIteration, KeyError):
            raise Introuvable("position type introuvable")
        return Reponse(200, "image/svg+xml", svg(c), entetes={"Cache-Control": "max-age=3600"})
    if n == 2 and seg[0] == "demandes" and m == "POST":
        # demande de chiffrage extraite d'un mail par le skill Claude (schemas/demande_chiffrage.schema.json)
        try:
            if seg[1] == "analyse":
                return Reponse.json(dem.resume(dem.analyser(d)))
            if seg[1] == "import":
                return Reponse.json(stock.ecrire(dem.creer_projet(d)), 201)
        except (ValueError, KeyError, TypeError) as e:
            return Reponse.erreur(f"demande invalide : {e}")
    if not seg or seg[0] != "projets":
        raise Introuvable("route inconnue")

    if n == 1:
        if m == "GET":
            return Reponse.json(stock.lister())
        if m == "POST":
            pr = nouveau_projet(d.get("nom") or "Nouvelle affaire", client=d.get("client", ""),
                                reference=d.get("reference", ""), charge_etudes=d.get("charge_etudes", ""))
            return Reponse.json(stock.ecrire(pr), 201)
    if n == 2 and seg[1] == "import" and m == "POST":
        src = d.get("projet") or d
        if not isinstance(src, dict) or "positions" not in src:
            return Reponse.erreur("fichier d'affaire invalide")
        pr = nouveau_projet(src.get("nom") or "Affaire importée")
        for k in CHAMPS_COPIES:
            if src.get(k) is not None:
                pr[k] = src[k]
        for p in src["positions"]:
            p = copy.deepcopy(p)
            p.pop("id", None)
            pr["positions"].append(nouvelle(**p))
        return Reponse.json(stock.ecrire(pr), 201)

    pid = seg[1]
    pr = _projet(stock, pid)
    if n == 2:
        if m == "GET":
            return Reponse.json(pr)
        if m == "PUT":
            for k in ("nom", "client", "reference", "charge_etudes", "notes"):
                if k in d:
                    pr[k] = d[k]
            if "couts" in d:
                pr["couts"] = {**pr.get("couts", {}), **{k: float(v) for k, v in d["couts"].items()}}
            if "chiffrage_mo" in d:
                pr["chiffrage_mo"] = bool(d["chiffrage_mo"])
            if "archive" in d:
                pr["archive"] = bool(d["archive"])
            if "remises_groupes" in d:
                try:
                    pr["remises_groupes"] = {str(k): max(0.0, min(100.0, float(v or 0)))
                                             for k, v in (d["remises_groupes"] or {}).items()}
                except (TypeError, ValueError, AttributeError):
                    return Reponse.erreur("remises_groupes : pourcentages numériques attendus")
            if "debit" in d:
                pr["debit"] = {**pr.get("debit", {}), **{k: float(v) for k, v in d["debit"].items()}}
            if "ordre" in d:
                idx = {p["id"]: p for p in pr["positions"]}
                pr["positions"] = ([idx[i] for i in d["ordre"] if i in idx]
                                   + [p for p in pr["positions"] if p["id"] not in d["ordre"]])
            return Reponse.json(stock.ecrire(pr))
        if m == "DELETE":
            stock.supprimer(pid)
            return Reponse(204, contenu="")
    action = seg[2] if n > 2 else None
    if action == "dupliquer" and n == 3 and m == "POST":
        neuf = nouveau_projet(pr["nom"] + " (copie)")
        for k in CHAMPS_COPIES:
            neuf[k] = copy.deepcopy(pr.get(k, neuf.get(k)))
        for p in pr["positions"]:
            p = copy.deepcopy(p)
            p.pop("id", None)
            neuf["positions"].append(nouvelle(**p))
        return Reponse.json(stock.ecrire(neuf), 201)
    if action == "groupes-remise" and n == 3 and m == "GET":
        a = calculer_affaire(pr)
        return Reponse.json({"groupes_remise": a["groupes_remise"], "remises_groupes": a["couts"]["remises_groupes"]})
    if action == "synthese" and m == "GET":
        a = calculer_affaire(pr)
        return Reponse.json({"projet": a["projet"], "positions": [_resume_calcul(c) for c in a["calculs"]],
                             "groupes_remise": a["groupes_remise"], "chiffrage_mo": a["chiffrage_mo"],
                             "erreurs": a["erreurs"], "total_offre": a["total_offre"],
                             "total_cout_revient": a["total_cout_revient"], "matiere": a["matiere"],
                             "debit": [{k: v for k, v in x.items() if k != "barres"} for x in a["debit"]["profils"]]})
    if action == "calcul-position" and m == "POST":
        pr = copy.deepcopy(pr)
        pos = normaliser(copy.deepcopy(d))
        pos.setdefault("id", "_edition")
        remplace = False
        for i, p in enumerate(pr["positions"]):
            if p["id"] == pos["id"]:
                pr["positions"][i], remplace = pos, True
        if not remplace:
            pr["positions"].append(pos)
        a = calculer_affaire(pr)
        for e in a["erreurs"]:
            if e["id"] == pos["id"]:
                return Reponse.erreur(e["erreur"])
        c = next(c for c in a["calculs"] if c["position"]["id"] == pos["id"])
        return Reponse.json(_resume_calcul(c, coupes=True))
    if action == "documents" and n == 4 and m == "GET":
        # seules les positions cochées « documents » entrent dans les PDF, l'Excel, le DXF et le dossier
        pr = {**pr, "positions": [p for p in pr["positions"] if p.get("documents") is not False]}
        if not pr["positions"]:
            return Reponse.erreur("aucune position cochée pour les documents")
        return document(calculer_affaire(pr), seg[3], rq)
    if action == "positions":
        if n == 3 and m == "POST":
            if d.get("bibliotheque"):
                pos = depuis_bibliotheque(d["bibliotheque"])
                pos["repere"] = _repere_libre(pr, d.get("repere") or f"Pos {len(pr['positions']) + 1:02d}")
            else:
                pos = nouvelle(**(d.get("position") or {}))
                pos["repere"] = _repere_libre(pr, pos.get("repere") or f"Pos {len(pr['positions']) + 1:02d}")
            pr["positions"].append(pos)
            stock.ecrire(pr)
            return Reponse.json(pos, 201)
        posid = seg[3] if n > 3 else None
        idx = next((i for i, p in enumerate(pr["positions"]) if p["id"] == posid), None)
        if idx is None:
            raise Introuvable("position introuvable")
        p = pr["positions"][idx]
        if n == 4 and m == "PUT":
            neuf = normaliser({**p, **d, "id": posid})
            pr["positions"][idx] = neuf
            stock.ecrire(pr)
            return Reponse.json(neuf)
        if n == 4 and m == "DELETE":
            pr["positions"].pop(idx)
            stock.ecrire(pr)
            return Reponse(204, contenu="")
        if n == 5 and seg[4] == "dupliquer" and m == "POST":
            c = copy.deepcopy(p)
            c.pop("id")
            c["statut"] = "brouillon"
            c = nouvelle(**c)
            c["repere"] = _repere_libre(pr, p["repere"])
            pr["positions"].insert(idx + 1, c)
            stock.ecrire(pr)
            return Reponse.json(c, 201)
    raise Introuvable("route inconnue")
