"""Application : options de position, débit, besoin matière, documents, API."""
import json
import sys
from pathlib import Path

import pypdf
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "app"))

from ffr.debit import optimiser  # noqa: E402
from ffr.documents import DOCUMENTS  # noqa: E402
from ffr.matiere import optimiser_rouleaux  # noqa: E402
from ffr.position import calculer_position, depuis_bibliotheque  # noqa: E402
from ffr.projet import calculer_affaire, nouveau_projet  # noqa: E402


def refs(c, cat=None):
    return [x.get("ref") for pcs in c["champs"].values() for x in pcs if cat is None or x["cat"] == cat]


def test_din_inverse_piece_etancheite_semi_fixe():
    p = depuis_bibliotheque("unico|int|007")
    g = calculer_position(p)
    p["din"] = "D"
    d = calculer_position(p)
    assert "985.632F.ND" in refs(g) and "985.631F.ND" not in refs(g)
    assert "985.631F.ND" in refs(d) and "985.632F.ND" not in refs(d)


def test_pack_remplace_serrure_standard():
    p = depuis_bibliotheque("unico|int|001")
    p["pack"] = "Batimat eff:12"   # UNICO CR3 ISEO classique
    c = calculer_position(p)
    f = refs(c, "ferrure")
    assert "FFR018FND" not in f and "907.662F.ND" in f
    assert any("FFR" in r and "315" in r for r in f)
    assert any("paumelles" in a for a in c["alertes"])


def test_lien_docuportal_sur_chaque_reference():
    c = calculer_position(depuis_bibliotheque("presto|ext|006"))
    for pcs in c["champs"].values():
        for x in pcs:
            if x.get("ref"):
                assert x["lien"].endswith("/" + x["ref"])


def test_epaisseur_hors_abaque_alerte():
    p = depuis_bibliotheque("unico|int|001")
    p["vitrage"] = {"epaisseur": 60}      # tableaux Forster unico à sec : 20–47 mm
    assert any("aucune parclose" in a for a in calculer_position(p)["alertes"])


def test_debit_respecte_barre_et_trait_de_scie():
    pieces = [{"ref": "533.751F.51", "longueur": 2182.0, "repere": "A", "champ": "0"} for _ in range(6)]
    d = optimiser(pieces)["profils"][0]
    assert d["nb_barres"] == 3          # 2 pièces par barre de 6000 (3 x 2190 > 5960 utiles)
    for b in d["barres"]:
        assert sum(p["longueur"] + 8 for p in b["pieces"]) - 8 <= 6000 - 40


def test_rouleaux_au_moins_cher():
    r = optimiser_rouleaux(30, [{"ref": "a", "metres": 100, "prix_m": 1.0}, {"ref": "b", "metres": 25, "prix_m": 1.5}], 0)
    assert r["metres_achetes"] >= 30 and r["cout"] == 75.0     # 2 x 25 m (75 €) < 1 x 100 m (100 €)


@pytest.fixture(scope="module")
def affaire():
    pr = nouveau_projet("Test")
    pr["chiffrage_mo"] = True      # coefficient de vente et main d'œuvre actifs pour ce test
    for g in ("unico|int|004b", "unico|ext|012", "presto|int|007"):
        p = depuis_bibliotheque(g)
        p["quantite"] = 2
        pr["positions"].append(p)
    return calculer_affaire(pr)


def test_affaire_coherente(affaire):
    assert not affaire["erreurs"]
    assert affaire["total_offre"] > affaire["total_cout_revient"] > 0
    nb_debit = sum(d["nb_pieces"] for d in affaire["debit"]["profils"])
    nb_pos = sum(int(x.get("qte", 1) * x.get("mult", 1)) * c["position"]["quantite"]
                 for c in affaire["calculs"] for pcs in c["champs"].values() for x in pcs if x["cat"] in ("profile", "parclose"))
    assert nb_debit == nb_pos


@pytest.mark.parametrize("doc", list(DOCUMENTS))
def test_documents_pdf(affaire, doc, tmp_path):
    f = tmp_path / f"{doc}.pdf"
    f.write_bytes(DOCUMENTS[doc][1](affaire))
    r = pypdf.PdfReader(str(f))
    assert len(r.pages) >= 1
    if doc != "offre":
        liens = [a.get_object()["/A"]["/URI"] for pg in r.pages for a in (pg.get("/Annots") or [])]
        assert liens and all("docu-portal" in u for u in liens)


def test_api_parcours(tmp_path, monkeypatch):
    monkeypatch.setenv("FFR_PROJETS", str(tmp_path))
    import importlib
    import serveur
    importlib.reload(serveur)
    cl = serveur.app.test_client()
    pr = cl.post("/api/projets", json={"nom": "API"}).get_json()
    pos = cl.post(f"/api/projets/{pr['id']}/positions", json={"bibliotheque": "unico|int|003"}).get_json()
    pos["W"] = 2226
    r = cl.post(f"/api/projets/{pr['id']}/calcul-position", json=pos).get_json()
    assert r["svg"].startswith("<svg") and r["cout"]["prix_unitaire"] > 0
    assert cl.put(f"/api/projets/{pr['id']}/positions/{pos['id']}", json={"statut": "validée"}).status_code == 200
    for d in ("offre", "excel", "dxf", "dossier"):
        assert cl.get(f"/api/projets/{pr['id']}/documents/{d}").status_code == 200
    assert json.loads(cl.get(f"/api/projets/{pr['id']}").data)["positions"][0]["statut"] == "validée"
