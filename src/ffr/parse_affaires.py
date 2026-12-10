"""Parseur des dossiers de fabrication ForsterPro (bon d'atelier + débit optimisé).
Usage : python3 parse_df.py <dossier_txt> <sortie.json>
Les .txt sont produits par `pdftotext -layout`.
"""
import re, json, sys, os, glob

NUM = r"\d[\d .]*(?:,\d+)?"

def num(s):
    s = s.strip().replace(" ", "").replace("\u202f", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None

UNPARSED = []
PAGE_NOISE = re.compile(r"forsterpro I Forster|^\s+Date:\s+\d\d/|^\s*Bon d'atelier\s+Affaire:|Document édité par|^\s*Bon d'atelier\s+Date:|^\s*Affaire:\s*$|^\s*Débit optimisé\s+Date:|^\s+\d\d/\d\d/\d{4} / \d\d:\d\d\s*$|Page:\s*\d+\s*$")

RE_PROF = re.compile(r"^\s*(\d+) \((\d+)\) Pce (\S+(?: [A-Z0-9]{1,5}| ,cintré)?)\s{2,}(.*?)\s{2,}(" + NUM + r")\s+(\d+(?:,\d+)?°\s*-\s*\d+(?:,\d+)?°)\s*(.*)$")
RE_PROF_NOANGLE = re.compile(r"^\s*(\d+) \((\d+)\) Pce (\S+(?: [A-Z0-9]{1,5})?)\s{2,}(.*?)\s{2,}(" + NUM + r")\s{2,}(.*)$")
RE_VIT = re.compile(r"^\s*(\d+) \((\d+)\) Pce\s+(" + NUM + r")\s{2,}(" + NUM + r")\s{2,}(\d+,\d+)\s+(.*?)\s{2,}(\S+)\s*$")
RE_PCE = re.compile(r"^\s*(\d+) \((\d+)\) pce\s+(\S+)?\s*(.*)$", re.I)
RE_JOINT = re.compile(r"^\s*(\d+(?:,\d+)?) \((\d+(?:,\d+)?)\) m\s+(\S+)\s+(.*?)\s*$")
RE_ELEM = re.compile(r"^(\d+): (.+)$")
RE_VTL = re.compile(r"^\s*(?:Vantail:\s+)?(\d+\.\d+)\s+(?:Poids:\s+)?(" + NUM + r") kg\s+(?:Taille:\s+)?(" + NUM + r") x (" + NUM + r") mm")

SUBSECTIONS = {"Profilés": "profiles", "parcloses": "parcloses", "Vitrage": "vitrages", "Ferrure": "ferrures",
               "Joints": "joints", "Accessoires": "accessoires", "Profilés cintrés": "profiles_cintres",
               "Profilés complémentaires et accessoires": "complementaires"}


def parse_file(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    pages = txt.split("\f")
    bon, debit = [], []
    for p in pages:
        head = "\n".join(p.splitlines()[:4])
        if "Débit optimisé" in head:
            debit.append(p)
        elif "Bon d'atelier" in head:
            bon.append(p)
    lines = []
    for p in bon:
        for l in p.splitlines():
            if not PAGE_NOISE.search(l):
                lines.append(l.rstrip())
    affaire = None
    m = re.search(r"Affaire:\s*\n(?:.*\n){0,3}?\s+\d\d/\d\d/\d{4} / \d\d:\d\d\s*\n\s+(\S.*)", txt)
    if m:
        affaire = m.group(1).strip()
    m2 = re.search(r"Affaire:\s+(20\S.*)", txt)
    if m2: affaire = m2.group(1).strip()
    if affaire and re.match(r"\d\d/\d\d/\d{4}", affaire):
        affaire = None  # date captée à la place du nom : repli sur le nom de fichier
    m = re.search(r"\d\d/\d\d/\d{4} / \d\d:\d\d", txt)
    date = m.group(0) if m else None

    positions = []
    pos = None; elem = None; sub = None; last = None
    header_mode = False
    for l in lines:
        s = l.strip()
        if not s:
            continue
        m = re.match(r"^Position:\s+(.+?)\s*$", s)
        if m:
            pos = {"position": m.group(1), "quantite": None, "serie": "", "taille": None, "poids_kg": None,
                   "modele": None, "materiau": None, "drainage": None, "assemblage": None, "lot": None,
                   "messages": [], "dormant": {k: [] for k in SUBSECTIONS.values()}, "elements": []}
            positions.append(pos); elem = None; sub = None; header_mode = True
            continue
        if pos is None:
            continue
        if s.startswith("Suite de la position"):
            continue
        left = l[:64].strip()
        if header_mode:
            if left.startswith("Quantité:"):
                pos["quantite"] = num(left.split(":", 1)[1].split()[0])
            elif left.startswith("Série:"):
                pos["serie"] = left.split(":", 1)[1].strip(); pos["_serie_open"] = True
            elif left.startswith("Lot:"):
                pos["lot"] = left.split(":", 1)[1].strip()
            elif left.startswith("Modèle:"):
                pos["modele"] = left.split(":", 1)[1].strip()
            elif left.startswith("Taille:"):
                mm = re.search(r"(" + NUM + r") x (" + NUM + r") mm", left)
                if mm: pos["taille"] = [num(mm.group(1)), num(mm.group(2))]
                pos["_serie_open"] = False
            elif left.startswith("Drainage:"):
                pos["drainage"] = left.split(":", 1)[1].strip()
            elif left.startswith("Matériau:") or s.startswith("Matériau:"):
                pos["materiau"] = s.split(":", 1)[1].strip()
            elif left.startswith("Dormant-Assemblages"):
                pos["assemblage"] = left.split(":", 1)[1].strip()
            elif pos.get("_serie_open") and left and not left.startswith("("):
                pos["serie"] += " " + left
            mm = re.search(r"Poids position \(sans accessoires\):\s*(" + NUM + r")", l)
            if mm: pos["poids_kg"] = num(mm.group(1))
            if s in ("Dormant",) or RE_ELEM.match(s) or s in SUBSECTIONS:
                header_mode = False
            elif s.startswith(("Au moins", "Veuillez", "L'article", "La coupe", "ATTENTION", "Attention")):
                pos["messages"].append(s); continue
            else:
                continue
        if s == "Dormant":
            elem = None; sub = None; continue
        m = RE_ELEM.match(s)
        if m and not RE_PROF.match(l):
            elem = {"num": int(m.group(1)), "typologie": m.group(2), "params": {}, "vantaux": [],
                    **{k: [] for k in SUBSECTIONS.values()}}
            pos["elements"].append(elem); sub = None; continue
        if s in SUBSECTIONS:
            sub = SUBSECTIONS[s]; continue
        tgt = elem if elem is not None else pos["dormant"]
        mv = RE_VTL.match(l)
        if mv and elem is not None:
            elem["vantaux"].append({"id": mv.group(1), "poids_kg": num(mv.group(2)),
                                    "L": num(mv.group(3)), "H": num(mv.group(4))}); continue
        if elem is not None and sub is None:
            mm = re.match(r"^\s*(Raccord au sol|Jeu de porte[^:]*|Hauteur poignée|Ouverture|Paumelles?|Seuil)[^:]*:\s*(.*)$", l)
            if mm:
                elem["params"][mm.group(1)] = re.sub(r"\s{2,}", " ", mm.group(2)).strip(); continue
            if elem["vantaux"] == [] and not s.startswith(("Croquis",)):
                elem["params"].setdefault("_texte", []).append(re.sub(r"\s{2,}", " ", s))
            continue
        if sub in ("profiles", "parcloses", "profiles_cintres", "complementaires"):
            mp = RE_PROF.match(l)
            if mp:
                last = {"qte": int(mp.group(1)), "ref": mp.group(3), "desc": mp.group(4).strip(),
                        "longueur": num(mp.group(5)), "coupe": re.sub(r"\s", "", mp.group(6)),
                        "orient": mp.group(7).strip()}
                tgt[sub].append(last); continue
            mp = RE_PROF_NOANGLE.match(l)
            if mp and num(mp.group(5)):
                last = {"qte": int(mp.group(1)), "ref": mp.group(3), "desc": mp.group(4).strip(),
                        "longueur": num(mp.group(5)), "coupe": None, "orient": mp.group(6).strip()}
                tgt[sub].append(last); continue
            mj = RE_PCE.match(l)
            if mj and sub == "complementaires":
                last = {"qte": int(mj.group(1)), "ref": mj.group(3), "desc": mj.group(4).strip()}
                tgt[sub].append(last); continue
            ind = len(l) - len(l.lstrip())
            if last is not None and not s.startswith("Croquis") and ind >= 30 and len(s) < 50 and not re.search(r"20\d\d-|Pce|pce", s):
                last["desc"] = (last.get("desc", "") + " " + s).strip()
            elif re.search(r"\(\d+\) Pce", l):
                UNPARSED.append(l)
            continue
        if sub == "vitrages":
            mvv = RE_VIT.match(l)
            if mvv:
                last = {"qte": int(mvv.group(1)), "L": num(mvv.group(3)), "H": num(mvv.group(4)),
                        "surface": num(mvv.group(5)), "desc": mvv.group(6).strip(), "num": mvv.group(7)}
                tgt[sub].append(last)
            continue
        if sub in ("ferrures", "accessoires"):
            mj = RE_PCE.match(l)
            if mj:
                ref = mj.group(3); desc = mj.group(4).strip()
                if ref and not re.search(r"\d", ref):
                    desc = (ref + " " + desc).strip(); ref = None
                last = {"qte": int(mj.group(1)), "ref": ref, "desc": re.sub(r"\s{2,}", " ", desc)}
                tgt[sub].append(last); continue
            ind = len(l) - len(l.lstrip())
            if last is not None and sub and not s.startswith("Croquis") and "ref" in last and ind >= 30 and len(s) < 50 and not re.search(r"20\d\d-", s):
                last["desc"] = (last["desc"] + " " + re.sub(r"\s{2,}", " ", s)).strip()
            continue
        if sub == "joints":
            mj = RE_JOINT.match(l)
            if mj:
                last = {"metres": num(mj.group(1)), "ref": mj.group(3), "desc": re.sub(r"\s{2,}.*", "", mj.group(4))}
                tgt[sub].append(last)
            continue
    for p in positions:
        p.pop("_serie_open", None)
        p["serie"] = re.sub(r"\s+Poids$", "", re.sub(r"\s+", " ", p["serie"]).strip())

    # Débit optimisé : barres et paramètres
    barres = {}
    params = {}
    dtxt = "\n".join(debit)
    for m in re.finditer(r"forster (\S+(?: CRNI)?)\s{2,}(.*?)\n(?:.*\n){0,3}?.*?(\d+) Pce á (" + NUM + r") mm(?:.*\n){0,4}?.*?Largeur: (" + NUM + r") mm / Hauteur: (" + NUM + r")", dtxt):
        barres.setdefault(m.group(1), {"desc": m.group(2).strip(), "nb_barres": 0, "longueur_barre": num(m.group(4)),
                                        "section_LxH": [num(m.group(5)), num(m.group(6))]})
        barres[m.group(1)]["nb_barres"] += int(m.group(3))
    for k, rx in {"chutes_utilisables_mm": r"Chutes utilisables: (" + NUM + r") mm",
                  "lame_scie_mm": r"Epaisseur lame de scie: (" + NUM + r") mm",
                  "chutes_extremite_mm": r"Chutes d'extr\.: (" + NUM + r") mm"}.items():
        vals = sorted(set(num(x) for x in re.findall(rx, dtxt)))
        if vals: params[k] = vals
    params["debit_par_deux"] = "débit de profilés par deux" in dtxt
    if not affaire:
        mm = re.search(r"(20\d\d-[A-Z]{3}-\d{4,5}[^/]*?)(?:\.V\d|\.v\d|\.txt)", os.path.basename(path))
        affaire = mm.group(1) if mm else os.path.basename(path).split("__")[-2]
    return {"fichier": path, "affaire": affaire, "date": date, "positions": positions,
            "debit_params": params, "barres": barres}


if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    res = []
    for f in sorted(glob.glob(os.path.join(src, "*fabrication*.txt"))):
        r = parse_file(f)
        res.append(r)
        print(f"{len(r['positions']):4d} pos | {r['affaire']} | {os.path.basename(f)[:70]}")
    print("lignes Pce non reconnues:", len(UNPARSED)); [print("  ", u) for u in UNPARSED[:25]]
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
