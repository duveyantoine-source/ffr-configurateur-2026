# Projet soft FFR — configurateur de châssis (Unico, Presto)

Base de données et règles de calcul du configurateur : on choisit une figure figée, on saisit les cotes,
le moteur sort la nomenclature de la position (profilés débités, parcloses, vitrages, joints, ferrures, accessoires).
Les règles sont **déduites des exports LogiKal** et **vérifiées en recalculant chacune des 77 positions exportées**.

## Application (v0.2)

Interface web locale façon LogiKal : on crée une affaire, on importe des positions depuis la bibliothèque (64 positions types),
on les ouvre, modifie (cotes, passage libre, DIN, paumelles, classement effraction / anti-panique → pack de quincaillerie,
épaisseur de remplissage → parclose et joints, articles retirés / ajoutés), on valide, puis on sort les documents de l'affaire.

```bash
pip install -r requirements.txt
python app/serveur.py          # http://localhost:8765   (Windows : double-clic sur lancer.bat)
```

| Sortie | Contenu |
|---|---|
| Offre de prix (PDF) | vues extérieures, descriptions, prix ; annexe interne : coût de revient détaillé par position |
| Besoin matière (PDF) | profilés en barres (issu du débit optimisé), joints en rouleaux optimisés, quincaillerie en UV, prix |
| Bons d'atelier (PDF) | par position : élévation avec repères de coupe, planche des coupes, puis par champ : profilés, coupes, orientations, parcloses, vitrages, ferrures, joints |
| Débit optimisé (PDF) | optimisation globale multi-châssis, barres dessinées, chutes réutilisables |
| Plans (PDF) | une page par position façon LogiKal : cartouche, élévation vue extérieure avec traits de coupe A-A, B-B…, coupe horizontale et coupe(s) verticale(s) cotées (cotes recalculées), ferrures + remplissages |

Parcloses : `data/parclosage.json` reprend les tableaux Forster de vitrage à sec (presto VP 3.8.22-23, unico 6.7.2-6.7.3).
Dans l'éditeur (Remplissage), l'épaisseur et la matière (aluminium / acier / inox) donnent automatiquement la parclose,
les joints de vitrage extérieur et intérieur et, en Unico, le pont de feuillure ; les autres solutions du tableau sont proposées.
Presto aluminium : déduit par largeur de parclose (le tableau Presto ne donne que l'acier).

Page Positions de l'affaire : la case **Doc.** de chaque position indique si elle entre dans la génération des documents
(PDF, Excel, DXF, dossier). Une position décochée reste dans l'affaire.
| Excel | positions, nomenclature, besoin matière, débit (format provisoire : `src/ffr/excel.py`) |
| DXF | élévations de toutes les positions (calques DORMANT / VANTAIL / VITRAGE / COTES) |

**Version navigateur (test)** : https://duveyantoine-source.github.io/ffr-configurateur-2026/web/ — sans serveur, le code Python
tourne dans la page (Pyodide). Premier chargement ≈ 15-30 s ; affaires stockées dans le navigateur (Exporter / Importer
en `.ffr.json` pour les échanger). La logique d'API est commune aux deux modes (`src/ffr/routeur.py`).

Chaque référence article des PDF, de l'Excel et de l'interface est un lien vers sa page Docu Portal
(`docuportal_base` + référence, réglable dans `config.local.json` ou `FFR_DOCUPORTAL_BASE`).

Stockage : un JSON par affaire dans `data/projets/` (ou `FFR_PROJETS`). `StockageFichiers` (src/ffr/projet.py) est l'interface
à réimplémenter pour Supabase. Polices Faktum : copier les .otf dans `web/assets/fonts/` (non versionnées, licence) ; repli Arial.

| Module | Rôle |
|---|---|
| `src/ffr/position.py` | position + options → nomenclature, contrôles, poids |
| `src/ffr/catalogue.py` | figures, bibliothèque, packs, abaque vitrage (`data/vitrages.json`) |
| `src/ffr/debit.py` | débit 1D (Best-Fit Decreasing + amélioration), trait de scie, chutes |
| `src/ffr/matiere.py` | besoin matière conditionné, rouleaux de joints, coût de revient |
| `src/ffr/documents.py`, `elevation.py`, `excel.py` | PDF (reportlab), élévations SVG/PDF/DXF, Excel |
| `src/ffr/coupes.py` | coupes catalogue de la position : repères recalés, liste des coupes, notes |
| `app/serveur.py`, `web/` | API Flask et interface (HTML/CSS/JS sans build) |


## Coupes (catalogues de coupe LogiKal)

Les catalogues `Catalogue de coupe unico.pdf` / `presto.pdf` (32 élévations repérées + 33 / 28 coupes) sont traités par
`python outils/coupes_catalogue.py` (PDF à placer dans `sources/catalogue_coupe/`, non versionnés) :

- `web/assets/coupes/<série>/coupe-NN.svg` (interface, vectoriel) et `.png` (PDF) ;
- `data/coupes.json` : repères de chaque figure (numéro, ligne de coupe, « ’ » = vue symétrique) et références lues sur chaque coupe.

`src/ffr/coupes.py` recale les repères sur l'élévation de la position chiffrée (interpolation par zones : dormant, fixes,
vantaux, imposte ; distance conservée près des profilés). Éditeur : repères cliquables sur l'élévation, onglet **Coupes**
(références liées à Docu Portal, en gras si chiffrées dans la position). Bons d'atelier : mêmes repères + planche
des coupes à échelle commune. Les dessins sont ceux du catalogue (remplissage 24 mm Unico, 9 mm Presto) : une note le
signale si le remplissage, la DIN ou des traverses intermédiaires diffèrent. Mode navigateur : les PNG des coupes ne sont
téléchargés qu'à la première génération de plans / bons d'atelier.

## Plans façon LogiKal (coupes horizontale et verticale)

Les plans LogiKal des positions types (`Plans unico.pdf`, `Plans presto.pdf` : une page par figure, élévation repérée
A-A, B-B…, coupe horizontale sous l'élévation, coupes verticales à droite, avec interruptions) sont traités par
`python outils/plans_logikal.py` (PDF dans `sources/catalogue_coupe/`, non versionnés) :

- `web/assets/plans/<série>/<sens>-<figure>-<lettres>.png` : chaque coupe, les cotes qui dépendent des dimensions
  (≥ 200 mm) effacées ;
- `data/plans.json` : traits de coupe de l'élévation (mm), et pour chaque coupe les cotes effacées (position du texte,
  extrémités réelles en mm retrouvées en résolvant les chaînes de cotes du plan type), échelle.

`src/ffr/plans.py` recale les traits et les extrémités des cotes sur la position chiffrée (même recalage que les
coupes catalogue) et réécrit les valeurs : la cote hors tout suit la largeur / hauteur, les cotes de zones se
répartissent comme dans l'élévation. Les cotes de profilés (< 200 mm) sont celles du dessin. Une figure sans plan
type garde l'ancienne présentation (élévation + coupes de principe).

## Import d'une demande de devis (mail analysé par Claude)

1. Dans Claude, avec le skill `extraction-demande-ffr` (`skills/extraction-demande-ffr/SKILL.md`), donner le mail
   (.msg, .eml ou texte) : Claude relève les faits (cases du formulaire Forster, croquis, cotes) et produit un JSON
   `ffr-demande-chiffrage` (`schemas/demande_chiffrage.schema.json`).
2. soft FFR → Affaires → **Importer une demande (mail analysé)** → Analyser : `src/ffr/demande.py` applique les règles
   Forster (cases → Unico / Presto / Fuego Light / XS, cotes → hors-tout, pointe du triangle → DIN) et affiche
   positions retenues, positions à chiffrer à la main (systèmes hors configurateur), alertes et questions au client.
3. Créer l'affaire : positions au statut brouillon, demande d'origine conservée dans l'affaire (`demande`).

API : `POST /api/demandes/analyse` (rapport, sans écriture), `POST /api/demandes/import` (crée l'affaire).
Phase 2 : seul l'étape 1 change (appel de l'API Claude par une fonction serveur), le format reste le même.
Lecture d'un .msg sans dépendance : `python outils/lire_msg.py mail.msg dossier_pj`. Exemples : `exemples/demande_*.json`.

## Arborescence

| Dossier | Contenu |
|---|---|
| `sources/texte/` | exports LogiKal convertis en texte (`pdftotext -layout`) : dossiers d'étude, de fabrication, plans |
| `sources/masterlist/` | Masterlist FR 2026 (désignations, prix, conditionnements, poids) |
| `data/extrait/` | bons d'atelier structurés (JSON), une entrée par position |
| `data/articles.json` | base articles (Masterlist 2026 prioritaire, tarif complémentaire sinon) : prix, unité, colisage, barre, poids, rouleaux de joints |
| `data/packs_quincaillerie.json` | packs de quincaillerie des solutions classées CR2/CR3 |
| `regles/gabarits.json` | règles par gabarit `série|sens|figure` : une ligne par pièce, formule ou quantité, statut de validation |
| `regles/joints.json` | modèles de longueur des joints (base × facteur + constante) |
| `regles/boutons.json` | nombre de boutons autotaraudeurs selon la longueur de parclose |
| `regles/figures.json` | catalogue des 16 figures, passage libre ↔ vantail, contraintes (paumelles, fixes, débit) |
| `src/ffr/` | lecture LogiKal, dérivation des règles, moteur de calcul, vérification |
| `data/vitrages.json` | abaque épaisseur de remplissage → parclose, joints de vitrage (à compléter) |
| `tests/` | non-régression (pytest) |
| `docs/` | méthode, rapport de vérification, questions ouvertes |

## Utilisation

```bash
pip install numpy openpyxl pytest
export PYTHONPATH=src

python -m ffr.parse_logikal sources/texte/FFR_Dossier_de_fabrication_unico.txt > data/extrait/bons_unico.json
python -m ffr.derivation      # regénère regles/*.json
python -m ffr.quincaillerie   # regénère data/packs_quincaillerie.json
python -m ffr.articles        # regénère data/articles.json (Masterlist + tarif complémentaire)
python -m ffr.verification    # recalcule les 77 positions -> docs/rapport_verification.md
python -m pytest -q tests
```

Calcul d'une position :

```python
from ffr.moteur import calculer
# Unico, ouverture intérieure, porte 1 vantail + fixe + impostes, châssis 2126 x 2500, vantail 1003 x 2125
r = calculer("unico", "int", "004b", W=2126, H=2500, Hv=2125, Wvs=1003)
```

Paramètres : `W`, `H` hors tout dormant ; `Hv` hauteur vantail ; `Wvs` vantail de service ; `Wvf` semi-fixe (0 si 1 vantail).
Conversion passage libre → vantail : `regles/figures.json` (Unico : vantail = PL + 103, Presto : PL + 93 ; hauteur PLD + 25 / + 20).

## État de la vérification

Voir `docs/rapport_verification.md` : 77 positions, 4 359 lignes comparées, **0 écart non expliqué**.
Les écarts « expliqués » viennent de l'export standard du 30/11/2026, antérieur à la mise à jour de la base LogiKal
(joints 985.304/985.305 inversés sur vantail Unico, 987702 remplacé par 987.004/005/006, une seule pièce d'étanchéité
985.631 ou 985.632 selon le côté du semi-fixe).

## Exports

- `python -m ffr.export_zusatzartikel exemples/positions_exemple.json -o zusatzartikel.xlsx` : liste Zusatzartikel (import LogiKal), voir `docs/methode.md`.
