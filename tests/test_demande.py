"""Import d'une demande de chiffrage (mail analysé par le skill Claude)."""
import copy
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from ffr import demande as D  # noqa: E402
from ffr.projet import calculer_affaire  # noqa: E402
from ffr.routeur import traiter  # noqa: E402


def charger(nom):
    return json.loads((RACINE / "exemples" / nom).read_text(encoding="utf-8"))


@pytest.mark.parametrize("cases,feu,attendu", [
    ({"serie_isolee": True}, None, "unico"),
    ({"serie_non_isolee": True}, None, "presto"),
    ({"serie_isolee": True, "serie_fine": True}, None, "unico_xs"),
    ({"serie_non_isolee": True, "serie_fine": True}, None, "presto_xs"),
    ({"pare_balles": True}, None, "unico_pare_balles"),
    ({"anti_effraction": True}, None, "unico"),
    ({"anti_effraction": True, "serie_non_isolee": True}, None, "presto"),
    ({"serie_isolee": True}, "E30", "unico"),
    ({"serie_non_isolee": True}, "E60", "presto"),
    ({"serie_non_isolee": True}, "EI30", "fuego_light"),
    ({"serie_isolee": True}, "EI120", "fuego_light"),
    ({}, None, None),
])
def test_regles_formulaire(cases, feu, attendu):
    assert D.systeme(cases, feu)[0] == attendu


def test_grasse_fuego_light_hors_configurateur():
    r = D.analyser(charger("demande_grasse.json"))
    assert not r["retenues"]
    assert [(l["repere"], l["quantite"], l["systeme"]) for l in r["manuelles"]] == [
        ("NB3", 3, "fuego_light"), ("NB5", 5, "fuego_light")]
    assert any("traverse" in m for m in r["manquant"])
    pr = D.creer_projet(charger("demande_grasse.json"))
    assert pr["positions"] == [] and len(pr["demande"]["chiffrage_manuel"]) == 2


def test_variante_unico_cotes_din_traverses():
    pr = D.creer_projet(charger("demande_test_unico.json"))
    a = calculer_affaire(pr)
    assert not a["erreurs"]
    p = {c["position"]["repere"]: c["position"] for c in a["calculs"]}
    # NB3 : hors-tout, pointe du triangle à gauche -> paumelles à droite -> DIN D ; traverse cotée
    assert (p["NB3"]["W"], p["NB3"]["H"], p["NB3"]["din"]) == (1100.0, 2100.0, "D")
    assert p["NB3"]["traverses"] == [{"champ": "1", "cote": 1000.0}]
    # NB5 : passage libre 900 x 2050 Unico 1 vantail -> vantail 1003 x 2075 (PL + 103 / + 25)
    assert (p["NB5"]["Wvs"], p["NB5"]["Hv"], p["NB5"]["din"]) == (1003.0, 2075.0, "G")
    assert p["NB5"]["classement"]["effraction"] == "CR2"
    assert pr["demande"]["chiffrage_manuel"][0]["systeme_libelle"] == "Unico XS"


def test_croquis_prioritaire_sur_cote_paumelles():
    d = charger("demande_test_unico.json")
    d["positions"][0]["cote_paumelles_vue_ext"] = "gauche"   # contraire au croquis (pointe à gauche)
    r = D.analyser(d)
    l = r["retenues"][0]
    assert l["position"]["din"] == "D" and any("contraire au croquis" in a for a in l["alertes"])


def test_sens_absent_et_format_invalide():
    d = charger("demande_test_unico.json")
    d["commun"]["ouverture"] = None
    r = D.analyser(d)
    assert r["retenues"][0]["position"]["sens"] == "int"
    assert any("ouverture" in m for m in r["manquant"])
    with pytest.raises(ValueError):
        D.analyser({"positions": []})


class Stock:
    def __init__(self):
        self.d = {}

    def ecrire(self, p):
        self.d[p["id"]] = copy.deepcopy(p)
        return p

    def lire(self, pid):
        return copy.deepcopy(self.d[pid])

    def lister(self):
        return list(self.d.values())


def test_api_analyse_et_import():
    st = Stock()
    r = traiter("POST", "/api/demandes/analyse", {}, charger("demande_test_unico.json"), st)
    assert r.statut == 200 and len(json.loads(r.contenu)["retenues"]) == 2 and not st.d
    r = traiter("POST", "/api/demandes/import", {}, charger("demande_test_unico.json"), st)
    pr = json.loads(r.contenu)
    assert r.statut == 201 and len(pr["positions"]) == 2 and pr["demande"]["chiffrage_manuel"]
    # la demande suit l'affaire à l'export / réimport
    exp = json.loads(traiter("GET", f"/api/projets/{pr['id']}/documents/json", {}, None, st).contenu)
    r = traiter("POST", "/api/projets/import", {}, exp, st)
    assert json.loads(r.contenu)["demande"]["source"] == pr["demande"]["source"]
    r = traiter("POST", "/api/demandes/analyse", {}, {"format": "autre"}, st)
    assert r.statut == 400
