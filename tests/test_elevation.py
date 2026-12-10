"""Élévation : cotes éditables (attributs data-cote) et traverses intermédiaires."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ffr.elevation import dxf, svg  # noqa: E402
from ffr.position import calculer_position, depuis_bibliotheque  # noqa: E402


def cotes(g):
    s = svg(calculer_position(depuis_bibliotheque(g)))
    return dict(re.findall(r'data-cote="(\w+)" data-valeur="([\d.]+)"', s)), s


@pytest.mark.parametrize("g,attendues", [
    ("unico|int|001", {"W", "H", "Hv", "Wvs"}),
    ("unico|int|002", {"W", "H", "Hv", "Wvs", "Himp"}),
    ("unico|int|005", {"W", "H", "Hv", "Wvs", "fixe_g", "fixe_d"}),
    ("presto|ext|009", {"W", "H", "Hv", "Wvs", "Wvf", "fixe_d"}),
    ("presto|ext|009b", {"W", "H", "Hv", "Wvs", "Wvf", "fixe_g"}),
    ("unico|int|012", {"W", "H", "Hv", "Wvs", "Wvf", "fixe_g", "fixe_d", "Himp"}),
])
def test_cotes_editables(g, attendues):
    c, _ = cotes(g)
    assert set(c) == attendues


def test_somme_des_champs_egale_hors_tout():
    p = depuis_bibliotheque("unico|int|005")
    c, s = cotes("unico|int|005")
    jeu = 90.0
    assert float(c["fixe_g"]) + float(c["fixe_d"]) + float(c["Wvs"]) + jeu == pytest.approx(float(c["W"]), abs=0.2)
    # cote liée signalée (pas d'imposte : la hauteur vantail découle de H)
    assert re.search(r'data-cote="Hv"[^>]*data-liee="1"', s)
    # modifier un fixe (règle de l'éditeur : W += 2 x delta, vantail inchangé) ne change pas la porte
    a = calculer_position(p)
    p["W"] += 2 * 100
    b = calculer_position(p)
    porte = lambda c: [(x.get("ref"), x.get("longueur")) for x in c["champs"]["2"] if x["cat"] == "profile"]  # noqa: E731
    assert porte(a) == porte(b)
    assert float(cotes_de(b)["fixe_g"]) == pytest.approx(float(c["fixe_g"]) + 100, abs=0.2)


def cotes_de(calc):
    return dict(re.findall(r'data-cote="(\w+)" data-valeur="([\d.]+)"', svg(calc)))


def test_dxf_sans_attributs():
    d = dxf([calculer_position(depuis_bibliotheque("unico|int|012"))])
    assert "data-cote" not in d and d.endswith("EOF\n")
