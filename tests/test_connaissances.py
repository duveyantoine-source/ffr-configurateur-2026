"""Base de connaissances : lecture du document des dossiers de fabrication et comparaison avec le moteur."""
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from ffr.connaissances import SOURCE, analyser, comparaison, connaissances  # noqa: E402
from ffr.routeur import traiter  # noqa: E402


def test_document_decoupe_en_sections_et_tableaux():
    d = connaissances()
    assert d["titre"].startswith("Base de connaissances")
    assert len(d["sections"]) == 8
    tables = [b for s in d["sections"] for b in s["blocs"] if b["type"] == "table"]
    assert len(tables) == 8
    hv = next(t for t in tables if t["colonnes"] == ["Famille", "Raccord / plinthe", "c", "Statut"])
    assert len(hv["lignes"]) == 16 and all(len(l) == 4 for l in hv["lignes"])
    # liste imbriquée (traverses basses) et liste numérotée (points à intégrer)
    s6 = d["sections"][5]["blocs"][0]
    assert s6["type"] == "liste" and len(s6["items"][1]["sous"]) == 6
    s7 = [b for b in d["sections"][6]["blocs"] if b["type"] == "liste"]
    assert s7[1]["ordonnee"] and len(s7[1]["items"]) == 7


def test_analyseur_markdown():
    md = "# T\n\nIntro\nsuite\n\n## A\n\n| x | y |\n|---|---|\n| 1 | 2 |\n\n- a\n  - a1\n- b\n"
    d = analyser(md)
    assert d["intro"] == [{"type": "para", "texte": "Intro\nsuite"}]
    assert d["sections"][0]["blocs"] == [
        {"type": "table", "colonnes": ["x", "y"], "lignes": [["1", "2"]]},
        {"type": "liste", "ordonnee": False, "items": [{"texte": "a", "sous": ["a1"]}, {"texte": "b", "sous": []}]},
    ]


def test_comparaison_lue_dans_le_moteur():
    c = {(l["sujet"], l["famille"]): l for l in comparaison()}
    assert c[("Hauteur vantail Hv = H + c", "unico porte (10017-01, 10018)")]["verdict"] == "conforme"
    pl = c[("Passage libre 1 vantail = Wvs − c", "unico / XS / E30")]
    assert pl["dossiers"] == "−102,5" and pl["configurateur"] == "−103" and pl["verdict"] == "écart"
    assert {l["verdict"] for l in c.values()} <= {"conforme", "écart", "à vérifier"}


def test_api_et_version_navigateur():
    r = traiter("GET", "/api/connaissances", {}, None, None)
    d = json.loads(r.contenu)
    assert r.statut == 200 and d["comparaison"] and d["source"] == SOURCE
    assert d["regles_chiffrees"] is None or d["regles_chiffrees"]["categories"]
    nav = (RACINE / "web/navigateur.js").read_text()
    assert '"src/ffr/connaissances.py"' in nav and f'"{SOURCE}"' in nav
    assert re.search(r'FICHIERS_OPTIONNELS = \[[^\]]*"regles/regles_affaires.json"', nav)


def test_regles_chiffrees_et_controle():
    d = connaissances()
    r, c = d["regles_chiffrees"], d["controle"]
    assert r["nb_positions"] == 484
    cats = {x["id"]: x for x in r["categories"]}
    hv = cats["liens_vantail_dormant.hauteur_vantail"]
    cols = [k for k, _ in hv["colonnes"]]
    assert {"famille", "constante", "statut", "part_mode"} <= set(cols)
    assert all(len(l) == len(cols) for l in hv["lignes"])
    # presto 50, raccord 1042.03 : −48 confirmé (base de connaissances § 4.1)
    assert any(l[cols.index("famille")].startswith("presto 50") and l[cols.index("constante")] == "-48"
               and "1042.03" in l[cols.index("raccord_au_sol")] for l in hv["lignes"])
    assert len(c["positions"]) == 78 and c["hors_catalogue"] == 406
    assert c["bilan"]["conforme"] == sum(p["bilan"].get("conforme", 0) for p in c["positions"])
    nav = (RACINE / "web/navigateur.js").read_text()
    assert '"data/affaires/controle_affaires.json"' in nav


def test_donnees_affaires_anonymisees():
    """Les fichiers publiés ne contiennent ni numéro d'affaire, ni chemin du serveur, ni nom d'affaire en clair."""
    for f in ("regles/regles_affaires.json", "data/affaires/controle_affaires.json",
              "docs/base_connaissances_dossiers_fabrication.md"):
        t = (RACINE / f).read_text(encoding="utf-8")
        assert not re.search(r"\d{4}-(ADC|XAG|JOM)-\d+", t), f
        assert "Z:\\" not in t and "BE-RAD" not in t, f
    r = json.loads((RACINE / "regles/regles_affaires.json").read_text(encoding="utf-8"))
    assert "affaires" not in r["meta"] and r["meta"]["nb_affaires"] > 100
    assert all(re.fullmatch(r"Affaire \d{3}", p["affaire"]) for p in r["positions"])
    assert not (RACINE / "data/affaires/affaires.json").exists() or "data/affaires/affaires.json" in \
        (RACINE / ".gitignore").read_text()
