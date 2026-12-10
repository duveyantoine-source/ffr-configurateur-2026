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
    c = dict(re.findall(r'data-cote="(\w+)" data-valeur="([\d.]+)"', s))
    assert {"PLl", "PLh"} <= set(c)                  # passage libre modifiable sur l'élévation
    return {k: v for k, v in c.items() if not k.startswith("PL")}, s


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


# ------------------------------------------------------------------ traverses intermédiaires
from ffr.debit import pieces_a_debiter  # noqa: E402
from ffr.documents import DOCUMENTS  # noqa: E402
from ffr.projet import calculer_affaire, nouveau_projet  # noqa: E402


def _pcs(c, cid, cat_):
    return [x for x in c["champs"][cid] if x["cat"] == cat_]


def _joints(c, cid):
    return {x["ref"]: x["metres"] for x in _pcs(c, cid, "joint")}


def test_traverse_dans_un_vantail():
    p = depuis_bibliotheque("unico|int|001")          # porte : champ 1, Hv 2125, vitrage Hv - 146
    a = calculer_position(p)
    p["traverses"] = [{"champ": "1", "cote": 1000}]
    b = calculer_position(p)
    (v0,) = _pcs(a, "1", "vitrage")
    v = _pcs(b, "1", "vitrage")
    assert [x["largeur"] for x in v] == [v0["largeur"]] * 2
    assert [x["hauteur"] for x in v] == [879, 1004]                     # 1000 - 48 - 73 ; 2125 - 73 - 1048
    assert sum(x["hauteur"] for x in v) + 2 * 48 == v0["hauteur"]
    tr = [x for x in _pcs(b, "1", "profile") if x.get("origine") == "traverse"]
    assert len(tr) == 1 and tr[0]["ref"] == "533.752F.51" and tr[0]["coupe"] == [90, 90]
    ph = [x for x in _pcs(a, "1", "parclose") if x["orientation"] == "H"][0]
    assert tr[0]["longueur"] == ph["longueur"]                          # clair de feuillure
    par_a, par_b = _pcs(a, "1", "parclose"), _pcs(b, "1", "parclose")
    assert len(par_b) == len(par_a) + 4                                 # 2 horizontales + 2 verticales recoupées
    vert = sorted(x["longueur"] for x in par_b if x["orientation"] in ("D", "G"))
    assert vert == [855.0, 855.0, 980.0, 980.0]
    # joints de vitrage recalculés (plus de parcloses), joints de vantail inchangés
    ja, jb = _joints(a, "1"), _joints(b, "1")
    assert jb["905.386F.ND"] > ja["905.386F.ND"]
    assert jb["975.301F.ND"] == ja["975.301F.ND"]
    # douilles : une série par volume de vitrage
    dou = lambda c: sum(x["qte"] for x in c["champs"]["1"] if x.get("ref") == "900.100F.ND")  # noqa: E731
    assert dou(b) == 2 * dou(a)


def test_traverse_dans_un_fixe_et_a_deux_vantaux():
    p = depuis_bibliotheque("presto|int|011")        # fixes « 1,3 » (× 2) + porte 2 vantaux
    p["traverses"] = [{"champ": "1,3"}, {"champ": "2", "cote": 1100}]
    c = calculer_position(p)
    assert not [a for a in c["alertes"] if "traverse" in a]
    vf = _pcs(c, "1,3", "vitrage")
    assert len(vf) == 2 and vf[0]["hauteur"] == vf[1]["hauteur"]          # cote par défaut : milieu
    tr = [x for x in _pcs(c, "1,3", "profile") if x.get("origine") == "traverse"]
    assert len(tr) == 1 and tr[0]["ref"] == "032.803F.50" and tr[0]["mult"] == 2
    assert len(_pcs(c, "2", "vitrage")) == 4                                               # 2 vantaux x 2 volumes
    assert len([x for x in _pcs(c, "2", "profile") if x.get("origine") == "traverse"]) == 2
    # débit : les traverses sont débitées (2 fixes + 2 vantaux)
    deb = [x for x in pieces_a_debiter([c]) if x.get("orientation") == "T"]
    assert len(deb) == 4


def test_traverse_hors_plage_ramenee():
    p = depuis_bibliotheque("unico|int|001")
    p["traverses"] = [{"champ": "1", "cote": 50}]
    c = calculer_position(p)
    assert any("hors plage" in a for a in c["alertes"])
    assert min(x["hauteur"] for x in _pcs(c, "1", "vitrage")) >= 100


def test_traverse_champ_inconnu_ignoree():
    p = depuis_bibliotheque("unico|int|001")
    p["traverses"] = [{"champ": "9", "cote": 800}]
    assert calculer_position(p)["position"]["traverses"] == []


def test_traverses_dans_documents_et_dxf(tmp_path):
    p = depuis_bibliotheque("unico|int|006")
    p["traverses"] = [{"champ": "2", "cote": 900}, {"champ": "1,3", "cote": 1000}]
    c = calculer_position(p)
    s = svg(c)
    assert s.count("data-traverse=") == 3 and 'data-champ="1,3"' in s
    # chaîne de cotes dans le vitrage : vantail (1 zone) 900 / 1225, fixes « 1,3 » (2 zones) 1000 / 1182
    segs = re.findall(r'data-cote="(seg\d[bt])" data-valeur="([\d.]+)"', s)
    assert sorted(segs) == sorted([("seg0b", "900.00"), ("seg0t", "1225.00"), ("seg1b", "1000.00"), ("seg1t", "1182.00"),
                                   ("seg1b", "1000.00"), ("seg1t", "1182.00")])
    assert 'data-marge="73.0" data-jeu="48.0"' in s
    assert "TRAVERSE" in dxf([c])
    pr = nouveau_projet("Traverses")
    pr["positions"].append(p)
    a = calculer_affaire(pr)
    assert not a["erreurs"]
    for doc in ("bons", "plans", "matiere", "debit"):
        assert DOCUMENTS[doc][1](a)[:4] == b"%PDF"


# ------------------------------------------------------------------ images de section
def test_images_de_section_des_profiles():
    from ffr import catalogue as cat
    g = cat.gabarits()
    refs = {e["ref"] for x in g.values() for e in x["pieces"] if e["cat"] in ("profile", "parclose")}
    sans = sorted(r for r in refs if not cat.image_section(r))
    assert sans == ["985.321F.ND"]           # cache EPDM : pas de DXF dans sources/dxf
    assert cat.image_section("533.752F.51").name == "533752.png"
    assert cat.image_section("533752") == cat.image_section("533.752F.51")
    # toutes les images sont chargées par la version navigateur (Pyodide)
    nav = (Path(__file__).resolve().parents[1] / "web/navigateur.js").read_text()
    for nom in set(cat._index_sections().values()):
        assert f"web/assets/profils/{nom}" in nav
