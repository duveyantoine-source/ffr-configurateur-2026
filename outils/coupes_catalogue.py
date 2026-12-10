"""Coupes des catalogues LogiKal (« Catalogue de coupe unico / presto.pdf ») -> data/coupes.json + web/assets/coupes/.

Usage :  python outils/coupes_catalogue.py [catalogue.pdf ...]
         (par défaut : sources/catalogue_coupe/Catalogue de coupe <série>.pdf, non versionnés comme tous les PDF)

Chaque catalogue contient les 32 élévations (16 figures × ouverture int / ext) avec les repères de coupe
(numéro cerclé + deux traits qui bornent la ligne de coupe), puis une page par coupe numérotée.
Sorties :
  - web/assets/coupes/<série>/coupe-NN.svg  dessin vectoriel de la coupe (affichage dans l'interface)
  - web/assets/coupes/<série>/coupe-NN.png  même dessin en niveaux de gris (PDF reportlab : plans, bons d'atelier)
  - data/coupes.json : pour chaque gabarit série|sens|figure, les repères en mm dans le repère de la position
    type de la bibliothèque (origine en bas à gauche, vue extérieure), et pour chaque coupe les références lues.
Un repère « 2’ » (prime) est la coupe 2 en version symétrique : LogiKal ne la dessine pas à part.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pdfplumber
from scipy.optimize import linear_sum_assignment

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))
from ffr import catalogue as cat  # noqa: E402

SORTIE_DATA = RACINE / "data" / "coupes.json"
SORTIE_IMG = RACINE / "web" / "assets" / "coupes"
DPI_PNG = 150
RE_REF = re.compile(r"^\d{5,6}$")


def _centre(o):
    return ((o["x0"] + o["x1"]) / 2, (o["top"] + o["bottom"]) / 2)


# ------------------------------------------------------------------ élévations : repères de coupe
def reperes_page(page) -> dict:
    """Cadre (bbox des profilés), position de la poignée et repères {n, prime, a, b, label} en points PDF."""
    cv = page.curves
    membres = [c for c in cv if max(c["x1"] - c["x0"], c["bottom"] - c["top"]) > 30]
    cadre = (min(c["x0"] for c in membres), min(c["top"] for c in membres),
             max(c["x1"] for c in membres), max(c["bottom"] for c in membres))
    def _trait(c):
        a, b = sorted((c["x1"] - c["x0"], c["bottom"] - c["top"]))
        return len(c["pts"]) <= 5 and a < 2.8 and 5 < b < 10 and b > 3 * a
    traits = [c for c in cv if _trait(c)]
    cercles = [c for c in cv if abs((c["x1"] - c["x0"]) - (c["bottom"] - c["top"])) < 0.5 and 10 < c["x1"] - c["x0"] < 30]
    mots = page.extract_words()
    # paires de traits : même orientation, alignés (même y pour des traits verticaux -> coupe horizontale)
    paires, pris = [], set()
    for i, t in enumerate(traits):
        if i in pris:
            continue
        vert = (t["bottom"] - t["top"]) > (t["x1"] - t["x0"])
        cx, cy = _centre(t)
        best, dbest = None, 1e9
        for j, u in enumerate(traits):
            if j == i or j in pris or ((u["bottom"] - u["top"]) > (u["x1"] - u["x0"])) != vert:
                continue
            ux, uy = _centre(u)
            if (abs(uy - cy) if vert else abs(ux - cx)) > 0.6:
                continue
            d = abs(ux - cx) + abs(uy - cy)
            if d < dbest:
                best, dbest = j, d
        if best is None:
            continue
        pris |= {i, best}
        a, b = sorted([(cx, cy), _centre(traits[best])])
        paires.append({"a": a, "b": b, "sens": "h" if vert else "v"})   # h : ligne de coupe horizontale
    labels = []
    for c in cercles:
        cx, cy = _centre(c)
        txt = [w["text"] for w in mots if abs((w["x0"] + w["x1"]) / 2 - cx) < 6 and abs((w["top"] + w["bottom"]) / 2 - cy) < 6]
        if txt:
            labels.append({"txt": txt[0], "c": (cx, cy)})
    if len(labels) != len(paires):
        raise ValueError(f"{len(labels)} numéros pour {len(paires)} lignes de coupe")
    # affectation numéro -> ligne : somme des distances (cercle -> extrémité la plus proche) minimale
    D = np.array([[min(np.hypot(l["c"][0] - p[k][0], l["c"][1] - p[k][1]) for k in ("a", "b")) for p in paires]
                  for l in labels])
    li, pj = linear_sum_assignment(D)
    reps = []
    for i, j in zip(li, pj):
        t = labels[i]["txt"]
        reps.append({"n": int(t.rstrip("’'")), "prime": t.endswith(("’", "'")), **paires[j], "label": labels[i]["c"]})
    hp = next((w for w in mots if w["text"].startswith("HP:")), None)
    return {"cadre": cadre, "reperes": sorted(reps, key=lambda r: r["n"]),
            "poignee_x": ((hp["x0"] + hp["x1"]) / 2) if hp else None}


def vers_mm(pt, cadre, W, H):
    """Point PDF -> mm dans le repère de la position type (origine bas gauche du dormant)."""
    x0, y0, x1, y1 = cadre
    return [round((pt[0] - x0) / (x1 - x0) * W, 1), round((y1 - pt[1]) / (y1 - y0) * H, 1)]


# ------------------------------------------------------------------ pages de coupe
def zone_dessin(page):
    """bbox (x0, top, x1, bottom) du dessin de la coupe, sans le titre ni le cartouche."""
    lignes_bas = [l for l in page.lines + page.rects if l["top"] > page.height * 0.8 and (l["x1"] - l["x0"]) > 250]
    coupure = min((l["top"] for l in lignes_bas), default=page.height * 0.85) - 2
    mots = [w for w in page.extract_words() if w["bottom"] < coupure]
    titre = [w for w in mots if w["text"] == "Coupe"]
    exclus = set()
    for t in titre:   # « Coupe » et son numéro
        exclus |= {id(w) for w in mots if abs(w["top"] - t["top"]) < 2 and w["x0"] - t["x1"] < 12}
    objs = [o for o in page.lines + page.curves + page.rects if o["bottom"] < coupure
            and (o["x1"] - o["x0"]) < page.width * 0.8 and (o["bottom"] - o["top"]) < page.height * 0.8]  # sans le cadre de page
    objs += [w for w in mots if id(w) not in exclus]
    m = 6
    return (max(min(o["x0"] for o in objs) - m, 0), max(min(o["top"] for o in objs) - m, 0),
            min(max(o["x1"] for o in objs) + m, page.width), min(max(o["bottom"] for o in objs) + m, coupure)), mots


_RE_TRAIT = re.compile(r'<path fill="none"([^>]*?) d="([^"]*)"([^>]*)/>\s*')


def _fusionner_traits(s: str) -> str:
    """L'impression PDF de LogiKal écrit chaque segment dans son propre <path> : fusion des traits consécutifs
    de même style en polylignes (÷ 10 environ sur la taille du SVG, rendu identique)."""
    out, pos, cour = [], 0, None      # cour = [attributs, morceaux de d, dernier point]

    def vider():
        if cour:
            out.append(f'<path fill="none"{cour[0][0]} d="{" ".join(cour[1])}"{cour[0][1]}/>\n')

    for m in _RE_TRAIT.finditer(s):
        if m.start() != pos:            # autre élément entre deux traits : on referme la polyligne
            vider(); cour = None
            out.append(s[pos:m.start()])
        attrs = (m.group(1), m.group(3))
        d = m.group(2).strip()
        mm = re.fullmatch(r"M ([-\d.]+ [-\d.]+) L ([-\d.]+ [-\d.]+)", d)
        if cour and cour[0] == attrs and mm and mm.group(1) == cour[2]:
            cour[1].append("L " + mm.group(2)); cour[2] = mm.group(2)
        elif cour and cour[0] == attrs:
            cour[1].append(d); cour[2] = mm.group(2) if mm else None
        else:
            vider()
            cour = [attrs, [d], mm.group(2) if mm else None]
        pos = m.end()
    vider()
    out.append(s[pos:])
    return "".join(out)


def exporter_coupe(pdf_path: Path, num_page: int, bbox, dest_svg: Path, dest_png: Path):
    x0, t0, x1, b0 = bbox
    with tempfile.TemporaryDirectory() as d:
        brut = Path(d) / "p.svg"
        subprocess.run(["pdftocairo", "-svg", "-f", str(num_page), "-l", str(num_page), str(pdf_path), str(brut)], check=True)
        s = brut.read_text(encoding="utf-8")
    s = re.sub(r"<image\b.*?(/>|</image>)", "", s, flags=re.S)           # logo du cartouche (hors cadrage)
    s = re.sub(r"-?\d+\.\d{3,}", lambda m: f"{float(m.group(0)):.2f}".rstrip("0").rstrip("."), s)  # coordonnées au 1/100 pt
    w, h = x1 - x0, b0 - t0
    s = re.sub(r'<svg([^>]*?)width="[^"]*"', rf'<svg\1width="{w:.1f}pt"', s, count=1)
    s = re.sub(r'<svg([^>]*?)height="[^"]*"', rf'<svg\1height="{h:.1f}pt"', s, count=1)
    s = re.sub(r'viewBox="[^"]*"', f'viewBox="{x0:.2f} {t0:.2f} {w:.2f} {h:.2f}"', s, count=1)
    dest_svg.write_text(_fusionner_traits(s), encoding="utf-8")
    k = DPI_PNG / 72
    subprocess.run(["pdftoppm", "-png", "-gray", "-r", str(DPI_PNG), "-f", str(num_page), "-l", str(num_page),
                    "-x", str(int(x0 * k)), "-y", str(int(t0 * k)), "-W", str(int(w * k)), "-H", str(int(h * k)),
                    "-singlefile", str(pdf_path), str(dest_png.with_suffix(""))], check=True)


def _texte_page(pdf_path: Path, i: int) -> str:
    """Texte de la page par pdftotext (lit aussi l'étiquette verticale « 24 mm » du remplissage)."""
    return subprocess.run(["pdftotext", "-f", str(i), "-l", str(i), str(pdf_path), "-"], capture_output=True,
                          text=True, check=True).stdout


# ------------------------------------------------------------------ catalogue complet
def traiter(pdf_path: Path, serie: str, biblio: dict) -> dict:
    out = {"source": pdf_path.name, "coupes": {}, "gabarits": {}}
    dossier = SORTIE_IMG / serie
    dossier.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            txt = page.extract_text() or ""
            m = re.search(r"Pos\.\s*(Int|Ext)\s*(\d{3}b?)", txt)
            if m and "Coupe" not in txt.split("\n")[0]:
                sens, fig = m.group(1).lower(), m.group(2)
                cle = f"{serie}|{sens}|{fig}"
                pos = biblio[cle]
                try:
                    r = reperes_page(page)
                except ValueError as e:
                    raise ValueError(f"{pdf_path.name} page {i} ({cle}) : {e}") from None
                cad = r["cadre"]
                out["gabarits"][cle] = {
                    "page": i, "W": pos["W"], "H": pos["H"],
                    "poignee_x": vers_mm((r["poignee_x"], 0), cad, pos["W"], pos["H"])[0] if r["poignee_x"] else None,
                    "reperes": [{"n": x["n"], "prime": x["prime"], "sens": x["sens"],
                                 "a": vers_mm(x["a"], cad, pos["W"], pos["H"]), "b": vers_mm(x["b"], cad, pos["W"], pos["H"]),
                                 "label": vers_mm(x["label"], cad, pos["W"], pos["H"])} for x in r["reperes"]]}
                continue
            mc = re.search(r"Coupe\s+(\d+)", txt)
            if not mc:
                print(f"  page {i} ignorée", file=sys.stderr)
                continue
            n = int(mc.group(1))
            bbox, mots = zone_dessin(page)
            nom = f"coupe-{n:02d}"
            exporter_coupe(pdf_path, i, bbox, dossier / f"{nom}.svg", dossier / f"{nom}.png")
            refs = []
            for w in mots:
                if RE_REF.match(w["text"]) and w["text"] not in refs:
                    refs.append(w["text"])
            out["coupes"][str(n)] = {"page": i, "svg": f"assets/coupes/{serie}/{nom}.svg", "png": f"web/assets/coupes/{serie}/{nom}.png",
                                     "refs": refs,
                                     "remplissage_mm": sorted({float(x.replace(",", ".")) for x in re.findall(
                                     r"^(\d+(?:[.,]\d+)?) mm$", _texte_page(pdf_path, i), re.M)}),
                                     "largeur_mm": round((bbox[2] - bbox[0]) * 25.4 / 72, 1),
                                     "hauteur_mm": round((bbox[3] - bbox[1]) * 25.4 / 72, 1)}
    manquantes = {x["n"] for g in out["gabarits"].values() for x in g["reperes"]} - {int(k) for k in out["coupes"]}
    if manquantes:
        raise ValueError(f"{serie} : coupes référencées mais absentes du catalogue : {sorted(manquantes)}")
    return out


def main(args):
    pdfs = [Path(a) for a in args] or sorted((RACINE / "sources" / "catalogue_coupe").glob("Catalogue de coupe *.pdf"))
    if not pdfs:
        sys.exit("aucun catalogue : placer les PDF dans sources/catalogue_coupe/ ou les passer en argument")
    biblio = {b["id"]: b for b in cat.bibliotheque()}
    data = json.loads(SORTIE_DATA.read_text(encoding="utf-8")) if SORTIE_DATA.exists() else {}
    data.setdefault("_note", "Repères de coupe des catalogues LogiKal (outils/coupes_catalogue.py). Coordonnées en mm, "
                             "repère de la position type de la bibliothèque (vue extérieure, origine bas gauche). "
                             "sens h = ligne de coupe horizontale (coupe à travers les montants), v = verticale.")
    for p in pdfs:
        serie = next(s for s in cat.SERIES if s in p.name.lower())
        print(f"{serie} : {p.name}")
        data[serie] = traiter(p, serie, biblio)
        print(f"  {len(data[serie]['gabarits'])} élévations, {len(data[serie]['coupes'])} coupes")
    SORTIE_DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
