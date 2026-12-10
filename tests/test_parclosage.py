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


# ---------------------------------------------------------- choix de la parclose (data/parclosage.json)
from ffr.position import calculer_position, depuis_bibliotheque  # noqa: E402


def _refs(c, cat_):
    return {x["ref"] for pcs in c["champs"].values() for x in pcs if x["cat"] == cat_}


def _bib(serie):
    return next(x["id"] for x in cat.bibliotheque() if x["serie"] == serie)


def test_reproduit_logikal():
    s = cat.solutions_parclosage("presto", 9, "alu")[0]
    assert (s["parclose"], s["joint_ext"], s["joint_int"]) == ("901.335F.80", "905.312F.ND", "905.317F.ND")
    s = cat.solutions_parclosage("unico", 24, "alu")[0]
    assert (s["parclose"], s["joint_ext"], s["joint_int"], s["pont_feuillure"]) == \
        ("901.335F.80", "985.302F.ND", "905.386F.ND", "986.701F.ND")


def test_matiere_acier_et_epaisseur():
    p = depuis_bibliotheque(_bib("presto"))
    p["vitrage"] = {"epaisseur": 16, "matiere": "acier"}
    c = calculer_position(p)
    assert _refs(c, "parclose") == {"901.228F.51"}
    assert "905.315F.ND" in _refs(c, "joint") and "905.317F.ND" not in _refs(c, "joint")
    p["vitrage"] = {"epaisseur": 9, "matiere": "acier"}
    assert _refs(calculer_position(p), "parclose") == {"901.246F.51"}


def test_unico_pont_de_feuillure_suit_la_parclose():
    p = depuis_bibliotheque(_bib("unico"))
    p["vitrage"] = {"epaisseur": 35, "matiere": "alu"}
    c = calculer_position(p)
    assert _refs(c, "parclose") <= {"901.328F.80", "901.327F.80"}
    assert "986.702F.ND" in _refs(c, "accessoire")


def test_choix_manuel_prioritaire():
    p = depuis_bibliotheque(_bib("unico"))
    p["vitrage"] = {"epaisseur": 24, "matiere": "alu", "parclose": "901.336F.80", "joint_int": "905.884F.ND"}
    c = calculer_position(p)
    assert _refs(c, "parclose") == {"901.336F.80"} and c["parclosage"]["retenue"]["manuel"]
