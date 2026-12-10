"""Non-régression : les règles doivent reproduire toutes les positions LogiKal."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ffr.moteur import calculer  # noqa: E402
from ffr.verification import verifier  # noqa: E402


def test_toutes_les_positions_logikal():
    _, bilan, ecarts = verifier()
    assert bilan["positions"] == 77
    assert bilan["ecarts"] == 0, ecarts[:10]


def test_presto_pl_800_x_2000():
    # Presto Ext 001, PL 800 x 2000 -> dormant 973 x 2070, vantail 893 x 2020
    r = calculer("presto", "ext", "001", W=973, H=2070, Hv=2020, Wvs=893)
    vantail = r["champs"]["1"]
    lg = sorted(p["longueur"] for p in vantail if p["cat"] == "profile")
    assert lg == [893.0, 893.0, 2020.0, 2020.0]
    vit = [p for p in vantail if p["cat"] == "vitrage"][0]
    assert (vit["largeur"], vit["hauteur"]) == (737, 1864)


def test_option_deux_paumelles():
    r = calculer("unico", "int", "001", W=1093, H=2182, Hv=2125, Wvs=1003, paumelles=2)
    q = [p["qte"] for p in r["champs"]["1"] if p.get("ref") == "907.662F.ND"]
    assert q == [2]
