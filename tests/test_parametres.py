"""Paramètres de l'affaire : chiffrage main d'œuvre désactivable, remises par groupe d'articles, archives."""
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "app"))

from ffr.position import depuis_bibliotheque  # noqa: E402
from ffr.projet import calculer_affaire, nouveau_projet  # noqa: E402


def _affaire(**kw):
    pr = nouveau_projet("Remises")
    for g in ("unico|int|005", "presto|int|007"):
        pr["positions"].append(depuis_bibliotheque(g))
    pr.update(kw)
    return pr


def test_chiffrage_mo_desactive_par_defaut():
    pr = _affaire()
    assert pr["chiffrage_mo"] is False
    a = calculer_affaire(pr)
    for c in a["calculs"]:
        assert c["cout"]["heures"] == 0 and c["cout"]["detail"]["main d'œuvre"] == 0
        assert c["cout"]["prix_unitaire"] == c["cout"]["cout_revient"]       # coefficient neutre
        assert c["cout"]["detail"].get("vitrage", 0) == 0


def test_affaire_existante_sans_reglage_consideree_decochee():
    pr = _affaire()
    del pr["chiffrage_mo"]
    pr["couts"]["coef_vente"] = 2.0
    pr["couts"]["taux_horaire"] = 80
    a = calculer_affaire(pr)
    assert a["total_offre"] == a["total_cout_revient"]


def test_chiffrage_mo_active():
    pr = _affaire(chiffrage_mo=True)
    a = calculer_affaire(pr)
    c = a["calculs"][0]
    assert c["cout"]["heures"] > 0 and c["cout"]["prix_unitaire"] > c["cout"]["cout_revient"]


def test_remise_par_groupe_appliquee_ligne_a_ligne():
    base = calculer_affaire(_affaire())
    grp = {g["groupe"]: g for g in base["groupes_remise"]}
    assert "P13" in grp and grp["P13"]["nb_articles"] > 0
    assert grp["P13"]["brut"] == grp["P13"]["net"]
    a = calculer_affaire(_affaire(remises_groupes={"P13": 35}))
    g2 = {g["groupe"]: g for g in a["groupes_remise"]}
    assert g2["P13"]["net"] == pytest.approx(grp["P13"]["brut"] * 0.65, abs=0.05)
    assert g2["P13"]["remise_pct"] == 35
    # les autres groupes ne bougent pas
    for k, g in grp.items():
        if k != "P13":
            assert g2[k]["net"] == pytest.approx(g["net"], abs=0.01)
    # le coût de revient baisse exactement de la remise P13
    delta = base["total_cout_revient"] - a["total_cout_revient"]
    assert delta == pytest.approx(grp["P13"]["brut"] * 0.35, abs=0.1)
    # besoin matière : prix unitaires remisés pour les articles P13
    pu0 = {x["ref"]: x["prix_unitaire"] for v in base["matiere"]["sections"].values() for x in v}
    for v in a["matiere"]["sections"].values():
        for x in v:
            if x["groupe"] == "P13" and pu0[x["ref"]]:
                assert x["prix_unitaire"] == pytest.approx(pu0[x["ref"]] * 0.65)


def test_union_des_groupes_de_toutes_les_positions():
    a = calculer_affaire(_affaire())
    refs = {x.get("ref") for c in a["calculs"] for pcs in c["champs"].values() for x in pcs
            if x.get("ref") and x["cat"] != "vitrage"}
    vus = {r for g in a["groupes_remise"] for r in g["articles"]}
    assert vus == refs


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FFR_PROJETS", str(tmp_path))
    import importlib
    import serveur
    importlib.reload(serveur)
    return serveur.app.test_client()


def test_api_remises_mo_archive(client):
    pr = client.post("/api/projets", json={"nom": "API"}).get_json()
    assert pr["chiffrage_mo"] is False and pr["archive"] is False
    client.post(f"/api/projets/{pr['id']}/positions", json={"bibliotheque": "unico|int|001"})
    g = client.get(f"/api/projets/{pr['id']}/groupes-remise").get_json()["groupes_remise"]
    assert {x["groupe"] for x in g} >= {"P13"}
    r = client.put(f"/api/projets/{pr['id']}", json={"remises_groupes": {"P13": 35, "sans groupe": 5},
                                                      "chiffrage_mo": True}).get_json()
    assert r["remises_groupes"] == {"P13": 35.0, "sans groupe": 5.0} and r["chiffrage_mo"] is True
    s = client.get(f"/api/projets/{pr['id']}/synthese").get_json()
    assert next(x for x in s["groupes_remise"] if x["groupe"] == "P13")["remise_pct"] == 35
    assert client.put(f"/api/projets/{pr['id']}", json={"remises_groupes": {"P13": "abc"}}).status_code == 400
    # archive
    client.post("/api/projets", json={"nom": "Autre"})
    client.put(f"/api/projets/{pr['id']}", json={"archive": True})
    lst = client.get("/api/projets").get_json()
    assert {x["nom"]: x["archive"] for x in lst} == {"API": True, "Autre": False}
    client.put(f"/api/projets/{pr['id']}", json={"archive": False})
    assert not any(x["archive"] for x in client.get("/api/projets").get_json())
    # duplication : remises et réglage conservés
    d = client.post(f"/api/projets/{pr['id']}/dupliquer").get_json()
    assert d["remises_groupes"]["P13"] == 35 and d["chiffrage_mo"] is True


def test_recapitulatif_cout_par_reference():
    a = calculer_affaire(_affaire(remises_groupes={"P13": 35}))
    c = a["calculs"][0]["cout"]
    lg = c["lignes"]
    assert len({x["ref"] for x in lg}) == len(lg)                               # une ligne par référence
    mat = sum(v for k, v in c["detail"].items() if k in ("profilés", "joints", "quincaillerie", "accessoires"))
    assert sum(x["total"] for x in lg) == pytest.approx(mat, abs=0.05)
    p13 = [x for x in lg if x["groupe"] == "P13" and x["brut"]]
    assert p13 and all(x["remise_pct"] == 35 and x["total"] == pytest.approx(x["brut"] * 0.65, abs=0.01) for x in p13)
    assert lg[0]["poste"] == "profilés" and lg[0]["unite"] == "m"
