"""Coupes catalogue : données complètes, recalage des repères, présence dans les documents."""
from ffr import catalogue as cat
from ffr.coupes import coupes_position, donnees, chemin_png
from ffr.elevation import svg
from ffr.position import calculer_position, depuis_bibliotheque, normaliser
from ffr.observations import RACINE


def _calc(gid, **kw):
    p = normaliser(depuis_bibliotheque(gid, "T"))
    p.update(kw)
    return calculer_position(normaliser(p))


def test_toutes_les_figures_ont_leurs_coupes():
    d = donnees()
    for b in cat.bibliotheque():
        g = d[b["serie"]]["gabarits"][b["id"]]
        assert g["reperes"], b["id"]
        for r in g["reperes"]:
            c = d[b["serie"]]["coupes"][str(r["n"])]
            assert (RACINE / "web" / c["svg"]).exists() and (RACINE / c["png"]).exists()


def test_recalage_identite_sur_position_type():
    for b in cat.bibliotheque():
        ref = donnees()[b["serie"]]["gabarits"][b["id"]]["reperes"]
        cp = coupes_position(_calc(b["id"]))["reperes"]
        for r, o in zip(cp, ref):
            for k in ("a", "b", "label"):
                assert abs(r[k][0] - o[k][0]) < 0.2 and abs(r[k][1] - o[k][1]) < 0.2, (b["id"], r, o)


def test_recalage_suit_les_cotes():
    # Unico int 004 (porte + fixe + impostes) agrandie : la coupe de traverse d'imposte (6) reste sur la traverse
    c = _calc("unico|int|004", W=3000, H=3200)
    hv = c["position"]["Hv"]
    r6 = next(r for r in coupes_position(c)["reperes"] if r["n"] == 6)
    assert min(r6["a"][1], r6["b"][1]) < hv + 100 < max(r6["a"][1], r6["b"][1])
    # coupes de montants : à l'extérieur gauche du dormant quelle que soit la largeur
    r2 = next(r for r in coupes_position(c)["reperes"] if r["n"] == 2)
    assert r2["a"][0] < 0 < r2["b"][0] < 300


def test_notes_et_svg():
    c = _calc("presto|ext|012", din="D")
    c["position"]["vitrage"]["epaisseur"] = 24
    cp = coupes_position(c)
    assert any("DIN" in n for n in cp["notes"]) and any("remplissage" in n for n in cp["notes"])
    s = svg(c, coupes=True)
    assert s.count('class="repere-coupe"') == len(cp["reperes"])
    assert 'class="repere-coupe"' not in svg(c)
    assert all(r["ref"] for x in cp["liste"] for r in x["refs"] if r["code"] in ("032800", "032855"))
    assert all(chemin_png(x).exists() for x in cp["liste"])


def test_documents_contiennent_les_coupes():
    from ffr import documents
    from ffr.projet import calculer_affaire
    p = normaliser(depuis_bibliotheque("unico|int|002", "P1"))
    p["id"] = "p1"
    a = calculer_affaire({"id": "t", "nom": "Essai", "positions": [p]})
    from pypdf import PdfReader
    import io
    for f in (documents.plans, documents.bons_atelier):
        txt = "".join(pg.extract_text() for pg in PdfReader(io.BytesIO(f(a))).pages)
        assert "Coupe 2" in txt and "Coupe 6" in txt, f.__name__
