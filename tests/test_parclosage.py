"""Case « documents » des positions et PDF de parclosage Unico / Presto."""
import io
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ffr import catalogue as cat  # noqa: E402
from ffr.projet import StockageFichiers  # noqa: E402
from ffr.routeur import traiter  # noqa: E402


def _affaire(tmp_path, series):
    st = StockageFichiers(str(tmp_path))
    pid = json.loads(traiter("POST", "/api/projets", {}, {"nom": "T"}, st).contenu)["id"]
    ids = []
    for s in series:
        b = next(x for x in cat.bibliotheque() if x["serie"] == s)
        ids.append(json.loads(traiter("POST", f"/api/projets/{pid}/positions", {}, {"bibliotheque": b["id"]}, st).contenu)["id"])
    return st, pid, ids


def test_case_documents_exclut_position(tmp_path):
    st, pid, ids = _affaire(tmp_path, ["unico", "presto"])
    traiter("PUT", f"/api/projets/{pid}/positions/{ids[1]}", {}, {"documents": False}, st)
    pr = json.loads(traiter("GET", f"/api/projets/{pid}", {}, None, st).contenu)
    assert [p["documents"] for p in pr["positions"]] == [True, False]
    noms = zipfile.ZipFile(io.BytesIO(traiter("GET", f"/api/projets/{pid}/documents/dossier", {}, None, st).contenu)).namelist()
    assert any("Parclosage Unico" in n for n in noms)
    assert not any("Parclosage Presto" in n for n in noms)


def test_pdf_parclosage(tmp_path):
    st, pid, _ = _affaire(tmp_path, ["unico", "presto"])
    for d in ("parclosage_unico", "parclosage_presto"):
        r = traiter("GET", f"/api/projets/{pid}/documents/{d}", {}, None, st)
        assert r.statut == 200 and r.contenu[:4] == b"%PDF"


def test_aucune_position_cochee(tmp_path):
    st, pid, ids = _affaire(tmp_path, ["presto"])
    traiter("PUT", f"/api/projets/{pid}/positions/{ids[0]}", {}, {"documents": False}, st)
    assert traiter("GET", f"/api/projets/{pid}/documents/offre", {}, None, st).statut == 400
