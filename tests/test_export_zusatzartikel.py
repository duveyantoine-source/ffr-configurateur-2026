import json
import openpyxl
import pytest

from ffr.export_zusatzartikel import ENTETES, exporter, verifier_liens
from ffr.observations import RACINE

POS = json.loads((RACINE / "exemples/positions_exemple.json").read_text())


def test_entetes_conformes_au_gabarit():
    ws = openpyxl.load_workbook(RACINE / "sources/export/2020 - Import - EN - Zusatzartikel.xlsx")["Tabelle1"]
    assert [c.value for c in ws[1]] == ENTETES


def test_export(tmp_path):
    f = exporter(POS, tmp_path / "z.xlsx", vitrages=True)
    wb = openpyxl.load_workbook(f)
    ws = wb["Tabelle1"]
    lignes = [dict(zip(ENTETES, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    assert {l["Assembly Name"] for l in lignes} == {"P01", "P02"}
    listes = wb["Tabelle2"]
    loc = {r[1] for r in listes.iter_rows(min_row=2, values_only=True)}
    for l in lignes:
        assert l["Formula"] in {"Element Width", "Fixed Length", "Bar"}
        assert l["Location"] in loc
        assert l["Quantity"] > 0
    # quantité de position appliquée : 3 paumelles x 2 positions P01
    paum = [l for l in lignes if l["Article Number"] == "907.662F.ND" and l["Assembly Name"] == "P01"]
    assert paum[0]["Quantity"] == 6
    vit = [l for l in lignes if l["Article Number"] == "VITRAGE"]
    assert all(l["Formula 2 (Area)"] == "Fixed Height" and l["Length 2 (Area)"] for l in vit)


def test_liens_incoherents():
    p = dict(POS[1], Wvs=1000)
    assert verifier_liens(p)
    with pytest.raises(ValueError):
        exporter([p], "/tmp/inutile.xlsx")
