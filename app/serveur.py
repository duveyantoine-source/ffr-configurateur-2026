"""Serveur soft FFR — configurateur de châssis.

Lancement local (phase 1) :  python app/serveur.py   puis http://localhost:8765
"""
from __future__ import annotations

import copy
import io
import os
import re
import sys
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from flask import Flask, abort, jsonify, request, send_file, send_from_directory  # noqa: E402

from ffr import catalogue as cat  # noqa: E402
from ffr.config import config  # noqa: E402
from ffr.documents import DOCUMENTS  # noqa: E402
from ffr.elevation import dxf, svg  # noqa: E402
from ffr.excel import classeur  # noqa: E402
from ffr.position import depuis_bibliotheque, normaliser, nouvelle  # noqa: E402
from ffr.projet import StockageFichiers, calculer_affaire, nouveau_projet  # noqa: E402

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False
WEB = RACINE / "web"
stock = StockageFichiers()


def _nom_fichier(txt):
    return re.sub(r"[^\w\- .]", "", txt).strip() or "affaire"


def _projet(pid):
    try:
        return stock.lire(pid)
    except (FileNotFoundError, ValueError):
        abort(404, "affaire introuvable")


# ------------------------------------------------------------------ pages
@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/<path:chemin>")
def statique(chemin):
    if chemin.startswith("api/"):
        abort(404)
    return send_from_directory(WEB, chemin)


# ------------------------------------------------------------------ catalogue
@app.get("/api/catalogue")
def api_catalogue():
    fig = cat.figures()
    return jsonify({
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
        "articles": {k: {"designation": v.get("designation"), "prix": v.get("prix"), "unite": v.get("unite_prix")}
                     for k, v in cat.articles().items()},
    })


@app.get("/api/bibliotheque/<path:gid>.svg")
def api_vignette(gid):
    from ffr.position import calculer_position
    try:
        c = calculer_position(depuis_bibliotheque(gid))
    except (StopIteration, KeyError):
        abort(404)
    r = app.response_class(svg(c), mimetype="image/svg+xml")
    r.headers["Cache-Control"] = "max-age=3600"
    return r


# ------------------------------------------------------------------ affaires
@app.get("/api/projets")
def api_projets():
    return jsonify(stock.lister())


@app.post("/api/projets")
def api_projet_creer():
    d = request.get_json(silent=True) or {}
    pr = nouveau_projet(d.get("nom") or "Nouvelle affaire", client=d.get("client", ""),
                        reference=d.get("reference", ""), charge_etudes=d.get("charge_etudes", ""))
    return jsonify(stock.ecrire(pr)), 201


@app.get("/api/projets/<pid>")
def api_projet(pid):
    return jsonify(_projet(pid))


@app.put("/api/projets/<pid>")
def api_projet_maj(pid):
    pr = _projet(pid)
    d = request.get_json(silent=True) or {}
    for k in ("nom", "client", "reference", "charge_etudes", "notes"):
        if k in d:
            pr[k] = d[k]
    if "couts" in d:
        pr["couts"] = {**pr.get("couts", {}), **{k: float(v) for k, v in d["couts"].items()}}
    if "debit" in d:
        pr["debit"] = {**pr.get("debit", {}), **{k: float(v) for k, v in d["debit"].items()}}
    if "ordre" in d:
        idx = {p["id"]: p for p in pr["positions"]}
        pr["positions"] = [idx[i] for i in d["ordre"] if i in idx] + [p for p in pr["positions"] if p["id"] not in d["ordre"]]
    return jsonify(stock.ecrire(pr))


@app.delete("/api/projets/<pid>")
def api_projet_suppr(pid):
    _projet(pid)
    stock.supprimer(pid)
    return "", 204


@app.post("/api/projets/<pid>/dupliquer")
def api_projet_dupliquer(pid):
    pr = copy.deepcopy(_projet(pid))
    neuf = nouveau_projet(pr["nom"] + " (copie)")
    for k in ("client", "reference", "charge_etudes", "notes", "couts", "debit"):
        neuf[k] = pr.get(k, neuf.get(k))
    for p in pr["positions"]:
        p = copy.deepcopy(p)
        p.pop("id", None)
        neuf["positions"].append(nouvelle(**p))
    return jsonify(stock.ecrire(neuf)), 201


# ------------------------------------------------------------------ positions
def _repere_libre(pr, base):
    existants = {p["repere"] for p in pr["positions"]}
    if base not in existants:
        return base
    i = 2
    while f"{base} ({i})" in existants:
        i += 1
    return f"{base} ({i})"


@app.post("/api/projets/<pid>/positions")
def api_position_ajout(pid):
    pr = _projet(pid)
    d = request.get_json(silent=True) or {}
    if d.get("bibliotheque"):
        g = d["bibliotheque"]
        pos = depuis_bibliotheque(g)
        pos["repere"] = _repere_libre(pr, d.get("repere") or f"Pos {len(pr['positions']) + 1:02d}")
    else:
        pos = nouvelle(**(d.get("position") or {}))
        pos["repere"] = _repere_libre(pr, pos.get("repere") or f"Pos {len(pr['positions']) + 1:02d}")
    pr["positions"].append(pos)
    stock.ecrire(pr)
    return jsonify(pos), 201


@app.put("/api/projets/<pid>/positions/<posid>")
def api_position_maj(pid, posid):
    pr = _projet(pid)
    d = request.get_json(silent=True) or {}
    for i, p in enumerate(pr["positions"]):
        if p["id"] == posid:
            neuf = normaliser({**p, **d, "id": posid})
            pr["positions"][i] = neuf
            stock.ecrire(pr)
            return jsonify(neuf)
    abort(404)


@app.delete("/api/projets/<pid>/positions/<posid>")
def api_position_suppr(pid, posid):
    pr = _projet(pid)
    pr["positions"] = [p for p in pr["positions"] if p["id"] != posid]
    stock.ecrire(pr)
    return "", 204


@app.post("/api/projets/<pid>/positions/<posid>/dupliquer")
def api_position_dupliquer(pid, posid):
    pr = _projet(pid)
    for i, p in enumerate(pr["positions"]):
        if p["id"] == posid:
            c = copy.deepcopy(p)
            c.pop("id")
            c["statut"] = "brouillon"
            c = nouvelle(**c)
            c["repere"] = _repere_libre(pr, p["repere"])
            pr["positions"].insert(i + 1, c)
            stock.ecrire(pr)
            return jsonify(c), 201
    abort(404)


def _resume_calcul(c, avec_svg=True):
    out = {k: c[k] for k in ("position", "figure", "champs", "alertes", "passage_libre", "poids", "types_champs",
                             "cout", "description", "masse_vitrage_m2") if k in c}
    if avec_svg:
        out["svg"] = svg(c)
    return out


@app.post("/api/projets/<pid>/calcul-position")
def api_calcul_position(pid):
    """Calcule une position en cours d'édition dans le contexte de l'affaire (coûts, taux de chute)."""
    pr = copy.deepcopy(_projet(pid))
    pos = normaliser(request.get_json(silent=True) or {})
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
            return jsonify({"erreur": e["erreur"]}), 400
    c = next(c for c in a["calculs"] if c["position"]["id"] == pos["id"])
    return jsonify(_resume_calcul(c))


@app.get("/api/projets/<pid>/synthese")
def api_synthese(pid):
    a = calculer_affaire(_projet(pid))
    return jsonify({"projet": a["projet"], "positions": [_resume_calcul(c) for c in a["calculs"]],
                    "erreurs": a["erreurs"], "total_offre": a["total_offre"],
                    "total_cout_revient": a["total_cout_revient"], "matiere": a["matiere"],
                    "debit": [{k: v for k, v in d.items() if k != "barres"} for d in a["debit"]["profils"]]})


# ------------------------------------------------------------------ documents
@app.get("/api/projets/<pid>/documents/<doc>")
def api_document(pid, doc):
    pr = _projet(pid)
    a = calculer_affaire(pr)
    nom = _nom_fichier(pr["nom"])
    if doc == "excel":
        return send_file(io.BytesIO(classeur(a)), as_attachment=True, download_name=f"{nom} - affaire.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if doc == "dxf":
        return send_file(io.BytesIO(dxf(a["calculs"]).encode("utf-8")), as_attachment=True,
                         download_name=f"{nom} - elevations.dxf", mimetype="application/dxf")
    if doc == "dossier":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for k, (titre, f) in DOCUMENTS.items():
                z.writestr(f"{nom} - {titre}.pdf", f(a))
            z.writestr(f"{nom} - affaire.xlsx", classeur(a))
            z.writestr(f"{nom} - elevations.dxf", dxf(a["calculs"]))
        buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"{nom} - dossier.zip", mimetype="application/zip")
    if doc not in DOCUMENTS:
        abort(404)
    titre, f = DOCUMENTS[doc]
    kw = {"interne": request.args.get("interne", "1") != "0"} if doc == "offre" else {}
    pdf = f(a, **kw)
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name=f"{nom} - {titre}.pdf",
                     as_attachment=request.args.get("telecharger") == "1")


@app.errorhandler(404)
def e404(e):
    if request.path.startswith("/api/"):
        return jsonify({"erreur": str(getattr(e, "description", e))}), 404
    return e


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    print(f"soft FFR — http://localhost:{port}")
    app.run(host=os.environ.get("HOTE", "127.0.0.1"), port=port, debug=bool(os.environ.get("FFR_DEBUG")))
