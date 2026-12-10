"""Plans façon LogiKal : coupes horizontale / verticale des plans types, cotes recalculées, page PDF."""
import io

import pytest

from ffr import catalogue as cat
from ffr.observations import RACINE
from ffr.plans import donnees, gabarit, plan_position, texte_cote
from ffr.position import calculer_position, depuis_bibliotheque, normaliser

pytestmark = pytest.mark.skipif(not donnees(), reason="data/plans.json absent")


def _calc(gid, **kw):
    p = normaliser(depuis_bibliotheque(gid, "T"))
    p.update(kw)
    return calculer_position(normaliser(p))


def test_toutes_les_figures_ont_leur_plan():
    for b in cat.bibliotheque():
        g = gabarit(b)
        assert g, b["id"]
        sens = {c["sens"] for c in g["coupes"]}
        assert sens == {"h", "v"}, b["id"]
        lettres = {l for c in g["coupes"] for l in c["lettres"]}
        assert lettres == {r["lettre"] for r in g["reperes"]}, b["id"]
        for c in g["coupes"]:
            assert (RACINE / c["png"]).exists(), c["png"]
            assert c["cotes"], (b["id"], c["lettres"])


def test_cotes_identiques_sur_position_type():
    for b in cat.bibliotheque():
        for c in plan_position(_calc(b["id"]))["coupes"]:
            for k in c["cotes"]:
                assert abs(k["valeur"] - k["val"]) <= 1.0, (b["id"], c["lettres"], k)


def test_cotes_hors_tout_suivent_la_position():
    c = _calc("unico|int|004", W=3000, H=3200)
    pl = plan_position(c)
    hz = [k for x in pl["coupes"] if x["sens"] == "h" for k in x["cotes"]]
    vt = [k for x in pl["coupes"] if x["sens"] == "v" for k in x["cotes"]]
    assert any(k["valeur"] == 3000 for k in hz)
    assert any(k["valeur"] == 3200 for k in vt)
    # traits de coupe sur l'élévation recalés dans le châssis
    for x1, y1, x2, y2, _ in pl["traits"]:
        assert (0 < x1 < 3000) if x1 == x2 else (0 < y1 < 3200)


def test_texte_cote():
    assert texte_cote(1072.5) == "1072,5" and texte_cote(2037.0) == "2037" and texte_cote(999.96) == "1000"


def test_pdf_plans():
    from pypdf import PdfReader

    from ffr import documents
    from ffr.projet import calculer_affaire
    ps = []
    for i, (gid, kw) in enumerate((("unico|int|003b", {}), ("presto|ext|012", {"W": 3600, "din": "D"}))):
        p = normaliser(depuis_bibliotheque(gid, f"P{i}"))
        p.update(kw)
        p["id"] = f"p{i}"
        ps.append(normaliser(p))
    a = calculer_affaire({"id": "t", "nom": "Essai", "positions": ps})
    pages = PdfReader(io.BytesIO(documents.plans(a))).pages
    assert len(pages) == 2
    for pg in pages:
        t = pg.extract_text()
        assert "ÉLÉVATION VUE EXTÉRIEURE" in t and "Échelle coupes" in t and "Ferrures" in t
    assert "3600" in pages[1].extract_text() and "DIN inversée" in pages[1].extract_text()
