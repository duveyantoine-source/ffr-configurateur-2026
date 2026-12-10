"""Serveur soft FFR — configurateur de châssis.

Lancement local :  python app/serveur.py   puis http://localhost:8765
Toute la logique d'API est dans src/ffr/routeur.py (partagée avec la version navigateur / GitHub Pages).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from flask import Flask, abort, request, send_from_directory  # noqa: E402

from ffr.projet import StockageFichiers  # noqa: E402
from ffr.routeur import traiter  # noqa: E402

app = Flask(__name__, static_folder=None)
WEB = RACINE / "web"
stock = StockageFichiers()


@app.route("/api/<path:chemin>", methods=["GET", "POST", "PUT", "DELETE"])
def api(chemin):
    r = traiter(request.method, chemin, request.args.to_dict(), request.get_json(silent=True), stock)
    rep = app.response_class(r.contenu if r.contenu is not None else "", status=r.statut, mimetype=r.type)
    if r.nom:
        from urllib.parse import quote
        dispo = "attachment" if r.telecharger else "inline"
        rep.headers["Content-Disposition"] = f"{dispo}; filename*=UTF-8''{quote(r.nom)}"
    rep.headers.update(r.entetes)
    return rep


@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/<path:chemin>")
def statique(chemin):
    if chemin.startswith("api/"):
        abort(404)
    return send_from_directory(WEB, chemin)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    print(f"soft FFR — http://localhost:{port}")
    app.run(host=os.environ.get("HOTE", "127.0.0.1"), port=port, debug=bool(os.environ.get("FFR_DEBUG")))
