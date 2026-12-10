# Projet soft FFR — configurateur de châssis (Unico, Presto)

Base de données et règles de calcul du configurateur : on choisit une figure figée, on saisit les cotes,
le moteur sort la nomenclature de la position (profilés débités, parcloses, vitrages, joints, ferrures, accessoires).
Les règles sont **déduites des exports LogiKal** et **vérifiées en recalculant chacune des 77 positions exportées**.

Prochaines étapes : offre, analyse matière, débit optimisé multi-châssis, plans (voir `docs/feuille_de_route.md`).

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
