"""Demande de chiffrage (mail client analysé par le skill Claude) -> affaire du configurateur.

Partage du travail :
  - le skill Claude LIT le mail et ses pièces jointes et relève les faits tels qu'ils sont écrits
    (cases cochées du formulaire Forster, croquis, cotes), au format `schemas/demande_chiffrage.schema.json` ;
  - ce module APPLIQUE les règles Forster (cases -> système, cotes -> W/H, DIN...) de façon déterministe
    et sépare les positions chiffrables par le configurateur (Unico, Presto) de celles à chiffrer à la main.

Règles du formulaire « Demande de devis menuiserie acier » (décisions du 10/12/2026) :
  série isolée -> Unico ; série non isolée -> Presto ; + série fine -> Unico XS / Presto XS ;
  châssis pare-balles -> Unico pare-balles ; anti-effraction coché seul -> Unico (par défaut) ;
  classification E -> série cochée ; classification EI (toute durée) -> Fuego Light ;
  mur rideau, pose en intérieur / extérieur du bloc feu, inox : ignorés.
"""
from __future__ import annotations

import copy

from . import catalogue as cat
from .position import nouvelle
from .projet import nouveau_projet

FORMAT = "ffr-demande-chiffrage"
SYSTEMES_CONFIGURATEUR = ("unico", "presto")
LIBELLES = {"unico": "Unico", "presto": "Presto", "unico_xs": "Unico XS", "presto_xs": "Presto XS",
            "unico_pare_balles": "Unico pare-balles", "fuego_light": "Fuego Light"}
DELTA_PL = {"unico": {"l1": 103, "l2": 186, "h": 25}, "presto": {"l1": 93, "l2": 156, "h": 20}}

# figure du configurateur : (nb vantaux, fixe latéral vue extérieure, imposte) -> code
FIGURES = {
    (1, "aucun", False): "001", (1, "aucun", True): "002",
    (1, "droite", False): "003", (1, "gauche", False): "003b",
    (1, "droite", True): "004", (1, "gauche", True): "004b",
    (1, "deux", False): "005", (1, "deux", True): "006",
    (2, "aucun", False): "007", (2, "aucun", True): "008",
    (2, "droite", False): "009", (2, "gauche", False): "009b",
    (2, "droite", True): "010", (2, "gauche", True): "010b",
    (2, "deux", False): "011", (2, "deux", True): "012",
}


def _b(x) -> bool:
    return bool(x) and x not in ("non", "false", "0")


def systeme(form: dict, feu: str | None) -> tuple[str | None, list[str]]:
    """Cases cochées -> système Forster. Retourne (système ou None, notes)."""
    notes = []
    feu = (feu or "").upper().replace(" ", "")
    if feu.startswith("EI"):
        return "fuego_light", [f"classification {feu} : Fuego Light (toute classification EI)"]
    if _b(form.get("pare_balles")):
        return "unico_pare_balles", ["châssis pare-balles : Unico pare-balles"]
    iso, non_iso = _b(form.get("serie_isolee")), _b(form.get("serie_non_isolee"))
    if iso and non_iso:
        return None, ["série isolée ET non isolée cochées : à clarifier"]
    if iso:
        base = "unico"
    elif non_iso:
        base = "presto"
    elif _b(form.get("anti_effraction")):
        base = "unico"
        notes.append("anti-effraction coché sans série : Unico par défaut")
    else:
        return None, ["aucune série cochée (isolée / non isolée)"]
    if _b(form.get("serie_fine")):
        return base + "_xs", notes + [f"série fine : {LIBELLES[base + '_xs']}"]
    return base, notes


def _figure(pos: dict) -> str | None:
    fl = (pos.get("fixe_lateral") or "aucun").lower()
    return FIGURES.get((int(pos.get("nb_vantaux") or 1), fl, _b(pos.get("imposte"))))


def _cotes(serie: str, figure: str, sens: str, pos: dict, alertes: list) -> dict:
    """Cotes de la demande -> W, H (hors tout dormant) et éventuellement Wvs / Hv."""
    L, Hd = pos.get("largeur_mm"), pos.get("hauteur_mm")
    if not L or not Hd:
        alertes.append("cotes absentes : cotes standard de la bibliothèque conservées")
        return {}
    L, Hd = float(L), float(Hd)
    typ = pos.get("type_cotes") or "inconnu"
    if pos.get("cotes_approx"):
        alertes.append(f"cotes indiquées « environ » ({L:.0f} × {Hd:.0f})")
    if typ == "passage_libre":
        liens = cat.gabarits()[f"{serie}|{sens}|{figure}"].get("liens", {})
        if "Wv" not in liens or "Hv" not in liens:
            alertes.append("cotes en passage libre sur une figure avec fixe ou imposte : "
                           "conversion en hors-tout impossible, cotes prises comme hors-tout (à reprendre)")
            return {"W": L, "H": Hd}
        d = DELTA_PL[serie]
        deux = int(pos.get("nb_vantaux") or 1) == 2
        vantaux = L + (d["l2"] if deux else d["l1"])
        Hv = Hd + d["h"]
        return {"W": round(vantaux + liens["Wv"]["c"], 1), "H": round(Hv + liens["Hv"]["c"], 1)}
    if typ != "hors_tout":
        alertes.append(f"cotes de type « {typ} » prises comme hors-tout dormant (jeu de pose non déduit)")
    return {"W": L, "H": Hd}


def _champ_porte(serie, sens, figure):
    g = cat.gabarits()[f"{serie}|{sens}|{figure}"]
    return next((e["champ"] for e in g["pieces"] if e.get("type_champ") == "porte"
                 and e["cat"] in ("vitrage_l", "vitrage_h")), None)


def analyser(demande: dict) -> dict:
    """Demande -> rapport : positions converties (configurateur) ou à chiffrer à la main, alertes, manquants."""
    if not isinstance(demande, dict) or demande.get("format") != FORMAT:
        raise ValueError(f"fichier de demande invalide (format « {FORMAT} » attendu)")
    form = demande.get("formulaire") or {}
    commun = demande.get("commun") or {}
    vp = commun.get("vantail_principal") or {}
    manquant = list(demande.get("manquant") or [])
    hypotheses = list(demande.get("hypotheses") or [])
    retenues, manuelles = [], []

    if _b(form.get("anti_effraction")) and not form.get("classe_anti_effraction"):
        manquant.append("anti-effraction coché sans classe (CR2, CR3…)")

    for i, src in enumerate(demande.get("positions") or [], 1):
        alertes = []
        feu = src.get("classification_feu") or form.get("classification_feu")
        sys_, notes = systeme({**form, **(src.get("formulaire") or {})}, feu)
        ouverture = src.get("ouverture") or commun.get("ouverture")
        sens = {"interieure": "int", "exterieure": "ext"}.get(ouverture or "")
        figure = _figure(src)
        repere = src.get("repere") or f"Pos {i:02d}"
        ligne = {"repere": repere, "quantite": int(src.get("quantite") or 1), "systeme": sys_,
                 "systeme_libelle": LIBELLES.get(sys_, "à déterminer"), "figure": figure,
                 "notes_regles": notes, "alertes": alertes, "citation": src.get("citation", ""),
                 "confiance": src.get("confiance", ""), "source": src}
        if sys_ not in SYSTEMES_CONFIGURATEUR:
            ligne["motif"] = ("système non déterminé" if sys_ is None
                              else f"{LIBELLES[sys_]} : hors configurateur (Unico et Presto uniquement)")
            manuelles.append(ligne)
            continue
        if figure is None:
            ligne["motif"] = "figure sans équivalent dans le configurateur"
            manuelles.append(ligne)
            continue
        if not sens:
            sens = "int"
            alertes.append("sens d'ouverture non coché : intérieure par défaut")
            manquant.append(f"{repere} : ouverture intérieure ou extérieure")

        pos = {"repere": repere, "quantite": ligne["quantite"], "serie": sys_, "sens": sens, "figure": figure}
        g = cat.bibliotheque()
        std = next(x for x in g if x["serie"] == sys_ and x["sens"] == sens and x["figure"] == figure)
        pos.update({k: std[k] for k in ("W", "H", "Hv", "Wvs", "Wvf")})
        pos.update(_cotes(sys_, figure, sens, src, alertes))

        nbv = int(src.get("nb_vantaux") or 1)
        cote = src.get("cote_vantail_service_vue_ext") if nbv == 2 else src.get("cote_paumelles_vue_ext")
        pointe = src.get("pointe_triangle_vue_ext")
        if nbv == 1 and pointe in ("gauche", "droite"):
            # convention des élévations (elevation.py) : les traits partent des paumelles, la pointe est côté serrure
            deduit = "droite" if pointe == "gauche" else "gauche"
            if cote and cote != deduit:
                alertes.append(f"côté paumelles indiqué ({cote}) contraire au croquis (pointe à {pointe}) : "
                               f"croquis retenu, paumelles à {deduit}")
            cote = deduit
        if cote in ("gauche", "droite"):
            pos["din"] = "G" if cote == "gauche" else "D"
        else:
            alertes.append("côté des paumelles non déterminé : DIN par défaut de la figure")
            manquant.append(f"{repere} : côté des paumelles (vue extérieure)")

        classement = {"effraction": "", "feu": "", "antipanique": _b(vp.get("anti_panique"))}
        cl = (src.get("classe_anti_effraction") or form.get("classe_anti_effraction") or "").upper()
        if cl:
            if cl in ("CR2", "CR3"):
                classement["effraction"] = cl
            else:
                alertes.append(f"classe anti-effraction {cl} : pas de pack dans la base (CR2, CR3)")
        if feu:
            f = feu.upper().replace(" ", "")
            if f in ("E30", "EI30", "EI60", "EI90"):
                classement["feu"] = f
            else:
                alertes.append(f"classification feu {f} non proposée dans le configurateur")
        pos["classement"] = classement
        if classement["effraction"] or classement["antipanique"]:
            alertes.append("classement demandé : pack de quincaillerie à choisir dans l'éditeur")

        ep = src.get("epaisseur_remplissage_mm") or commun.get("epaisseur_remplissage_mm")
        if ep:
            pos["vitrage"] = {"epaisseur": float(ep)}

        trs = src.get("traverses_vantail") or []
        if trs:
            champ = _champ_porte(sys_, sens, figure)
            pos["traverses"] = [{"champ": champ, "cote": t.get("hauteur_mm")} for t in trs if champ]
            if any(t.get("hauteur_mm") in (None, "") for t in trs):
                alertes.append("traverse intermédiaire sans cote : à positionner dans l'éditeur")

        equip = _equipements(commun)
        if equip:
            pos["notes"] = "Demande : " + equip
        ligne["position"] = pos
        retenues.append(ligne)

    return {"retenues": retenues, "manuelles": manuelles, "manquant": manquant, "hypotheses": hypotheses,
            "client": demande.get("client") or {}, "affaire": demande.get("affaire") or {},
            "source": demande.get("source") or {}, "remarques": demande.get("remarques") or []}


_EQUIP = {
    "vantail_principal": [("ventouses", "ventouses"), ("serrure_1_point", "serrure 1 point"),
                          ("serrure_3_points", "serrure 3 points"), ("pene_demi_tour", "pêne demi-tour"),
                          ("pene_rouleau", "pêne à rouleau"), ("ferme_porte_applique", "ferme-porte en applique"),
                          ("ferme_porte_encastre", "ferme-porte encastré"), ("pivot_linteau", "pivot linteau"),
                          ("anti_panique", "anti-panique"), ("push_bar", "push-bar")],
    "vantail_secondaire": [("cremone_pompier", "crémone pompier"), ("verrou_encastre", "verrou encastré"),
                           ("ferme_porte_applique", "ferme-porte en applique"),
                           ("ferme_porte_encastre", "ferme-porte encastré"), ("pivot_linteau", "pivot linteau"),
                           ("anti_panique", "anti-panique"), ("push_bar", "push-bar")],
}


def _equipements(commun: dict) -> str:
    parts = []
    for bloc, lst in _EQUIP.items():
        v = commun.get(bloc) or {}
        sel = [lib for k, lib in lst if _b(v.get(k))]
        if sel:
            parts.append(f"{'vantail principal' if bloc == 'vantail_principal' else 'vantail secondaire'} : "
                         + ", ".join(sel))
    if commun.get("paumelles_type"):
        parts.append(f"paumelles {commun['paumelles_type']}")
    if commun.get("parclose"):
        parts.append(f"parclose {commun['parclose']}")
    if commun.get("anti_pince_doigts"):
        parts.append("anti-pince-doigts " + ", ".join(commun["anti_pince_doigts"]))
    return " ; ".join(parts)


def creer_projet(demande: dict) -> dict:
    """Demande -> nouvelle affaire (positions au statut brouillon) + rapport conservé dans l'affaire."""
    r = analyser(demande)
    aff, cli, src = r["affaire"], r["client"], r["source"]
    nom = aff.get("reference_chantier") or src.get("objet") or "Demande importée"
    pr = nouveau_projet(nom, client=cli.get("societe", ""), reference=aff.get("reference_chantier", ""))
    for l in r["retenues"]:
        pr["positions"].append(nouvelle(**copy.deepcopy(l["position"])))
    pr["demande"] = {
        "source": src, "client": cli, "affaire": aff,
        "manquant": r["manquant"], "hypotheses": r["hypotheses"], "remarques": r["remarques"],
        "alertes": [{"repere": l["repere"], "alertes": l["alertes"], "notes": l["notes_regles"]}
                    for l in r["retenues"] if l["alertes"] or l["notes_regles"]],
        "chiffrage_manuel": [{k: l[k] for k in ("repere", "quantite", "systeme_libelle", "figure", "motif",
                                                 "notes_regles", "citation")}
                             | {"cotes": [l["source"].get("largeur_mm"), l["source"].get("hauteur_mm")]}
                             for l in r["manuelles"]],
    }
    return pr


def resume(r: dict) -> dict:
    """Rapport allégé pour l'écran de validation (sans la demande source)."""
    def l_(l):
        out = {k: l.get(k) for k in ("repere", "quantite", "systeme_libelle", "figure", "notes_regles", "alertes",
                                     "citation", "confiance", "motif")}
        p = l.get("position")
        if p:
            out |= {k: p.get(k) for k in ("sens", "W", "H", "din")} | {"classement": p.get("classement")}
        else:
            out["cotes"] = [l["source"].get("largeur_mm"), l["source"].get("hauteur_mm")]
        return out
    return {"retenues": [l_(l) for l in r["retenues"]], "manuelles": [l_(l) for l in r["manuelles"]],
            "manquant": r["manquant"], "hypotheses": r["hypotheses"], "client": r["client"],
            "affaire": r["affaire"], "source": r["source"], "remarques": r["remarques"]}
