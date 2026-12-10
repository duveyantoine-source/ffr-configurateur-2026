"""Cohérence géométrique : agrandir un fixe ou une imposte ne doit pas toucher la porte, et inversement."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ffr.moteur import calculer  # noqa: E402

R = json.loads((Path(__file__).resolve().parents[1] / "regles/gabarits.json").read_text())
FIG = json.loads((Path(__file__).resolve().parents[1] / "regles/figures.json").read_text())["figures"]


def _std(g):
    return R[g]["positions"][0]["params"]


def _porte(res, g):
    types = {e["champ"]: e["type_champ"] for e in R[g]["pieces"]}
    return sorted((x["cat"], x.get("ref"), x.get("longueur"), x.get("largeur"), x.get("hauteur"))
                  for c, pcs in res["champs"].items() if types[c] == "porte" for x in pcs
                  if x["cat"] in ("profile", "parclose", "vitrage"))


def _vitrages_fixes(res, g):
    types = {e["champ"]: e["type_champ"] for e in R[g]["pieces"]}
    return [(x["largeur"], x["hauteur"]) for c, pcs in sorted(res["champs"].items()) if types[c] == "fixe"
            for x in pcs if x["cat"] == "vitrage"]


@pytest.mark.parametrize("g", sorted(R))
def test_fixe_plus_large_ne_change_pas_la_porte(g):
    fig = g.split("|")[2]
    if not FIG[fig]["fixes"] or fig in ("002", "008"):
        pytest.skip("pas de fixe latéral")
    p = _std(g)
    a = calculer(*g.split("|"), p["W"], p["H"], p["Hv"], p["Wvs"], p["Wvf"])
    b = calculer(*g.split("|"), p["W"] + 400, p["H"], p["Hv"], p["Wvs"], p["Wvf"])
    assert _porte(a, g) == _porte(b, g)
    da = _vitrages_fixes(a, g); db = _vitrages_fixes(b, g)
    gains = sorted({round(y[0] - x[0]) for x, y in zip(da, db)})
    assert set(gains) <= {0, 200, 400}, gains


@pytest.mark.parametrize("g", sorted(R))
def test_imposte_plus_haute_ne_change_pas_la_porte(g):
    fig = g.split("|")[2]
    if fig not in ("002", "004", "004b", "006", "008", "010", "010b", "012"):
        pytest.skip("pas d'imposte")
    p = _std(g)
    a = calculer(*g.split("|"), p["W"], p["H"], p["Hv"], p["Wvs"], p["Wvf"])
    b = calculer(*g.split("|"), p["W"], p["H"] + 300, p["Hv"], p["Wvs"], p["Wvf"])
    assert _porte(a, g) == _porte(b, g)


CORRIGEES = sorted(g for g, x in R.items() if any(e.get("origine") == "corrigée" for e in x["pieces"]))


def test_traverses_hautes_corrigees():
    assert len(CORRIGEES) == 16


@pytest.mark.parametrize("g", CORRIGEES)
def test_fixe_plus_large_ne_change_pas_le_dessus_de_porte(g):
    """La traverse haute de la zone porte (dormant H) ne dépend que des vantaux, pas de la largeur des fixes."""
    p = _std(g)
    a = calculer(*g.split("|"), p["W"], p["H"], p["Hv"], p["Wvs"], p["Wvf"])
    b = calculer(*g.split("|"), p["W"] + 400, p["H"], p["Hv"], p["Wvs"], p["Wvf"])
    c = calculer(*g.split("|"), p["W"], p["H"], p["Hv"], p["Wvs"] + 100, p["Wvf"])
    ns = {e["n"] for e in R[g]["pieces"] if e.get("origine") == "corrigée"}
    n7 = lambda r: [x["longueur"] for x in r["champs"]["0"] if x.get("n") in ns and x.get("orientation") == "H"]  # noqa: E731
    assert n7(a) == n7(b) and len(n7(a)) == 1
    assert n7(c)[0] == n7(a)[0] + 100
