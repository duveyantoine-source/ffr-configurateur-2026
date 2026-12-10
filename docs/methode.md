# Méthode de construction des règles

## 1. Données sources

| Export LogiKal | Positions | Rôle |
|---|---|---|
| Dossier de fabrication Unico (30/11/2026) | 32 (16 figures × int/ext) | positions standard PL 900 × 2100 |
| Dossier de fabrication Presto (30/11/2026) | 32 | idem |
| Unico « avec cote spé » | 5 | variations : PL 800 et 1000, fixe +100, imposte +100, 2 vantaux asymétriques 820/1185 |
| Presto « avec cote spé » | 4 | PL 800 et 1000, fixe + imposte agrandis, 2 vantaux 893/1093 |
| Presto « int spé » | 4 | ouverture intérieure : fixe +100, imposte +100, vantail +100 en hauteur, +100 en largeur |

Le lecteur (`src/ffr/parse_logikal.py`) reprend 100 % des lignes de pièces des bons d'atelier (contrôle : nombre de
lignes « quantité (quantité) unité référence » du texte = nombre de pièces lues).

## 2. Paramètres d'une position

`W`, `H` (hors tout dormant), `Hv` (hauteur vantail), `Wvs` (vantail de service, le plus large), `Wvf` (semi-fixe).
Les largeurs de fixes et hauteurs d'impostes s'en déduisent (fixes égaux quand il y en a deux).

## 3. Profilés, parcloses, vitrages

Pour chaque pièce, recherche exhaustive d'une formule `a·W + b·H + c·Hv + d·Wvs + e·Wvf + k` avec a…e ∈ {−1, −½, 0, ½, 1},
qui reproduit **toutes** les observations à ±0,1 mm (vitrages ±0,5 mm). Entre plusieurs formules possibles, la plus simple
(moins de termes, puis constante la plus faible) est retenue.

- **Mutualisation** : une même pièce (même article, même orientation, mêmes coupes, même rang) qui se retrouve dans plusieurs
  figures doit suivre la même formule ; si une formule unique reproduit toutes les figures, elle est retenue partout.
  C'est ce qui permet de propager aux 16 figures ce que les positions « spé » ont démontré sur 4 d'entre elles.
- **Statut** : « validée » si la formule a été confirmée par une variation de cote (directement ou par mutualisation),
  « déduite » si elle repose seulement sur les positions standard.
- LogiKal ne numérote pas toujours les champs fixes dans le même ordre : les champs sont réalignés automatiquement
  (permutation qui rend toutes les cotes cohérentes).

## 4. Joints

LogiKal compte la longueur de joint avec un allongement d'environ 3 %. Modèle : `longueur = facteur × base + par_vantail × n + constante`
où la base est physique (somme des parcloses du champ, périmètre des vantaux, largeur des vitrages…). Le facteur est contraint
entre 0,95 et 1,10. Résultat à ±6 mm sur toutes les positions (édition LogiKal au cm).
Exception : joints de dormant (905.306 Presto, 985.304 Unico) — formule linéaire par figure, statut « approchée » (±10 mm).

Chiffrage des joints : les rouleaux disponibles par article sont dans `data/articles.json` (`rouleaux`). L'optimisation
retient la combinaison de rouleaux la moins chère couvrant le besoin (à implémenter avec le module d'analyse matière).

## 5. Accessoires et ferrures

- Quantités fixes par figure (statut « constante »).
- Boutons autotaraudeurs 906.579 : nombre par parclose selon sa longueur (`regles/boutons.json`), seuils au milieu
  de deux longueurs observées.
- Douilles d'écoulement 900.100 sur vantail : 3 par vantail, 2 si vantail < 860 mm (seuil provisoire, 1 seule observation).
- Paumelles : 3 par vantail par défaut, option 2 ; contrôle par l'abaque PDF320_0003 (`regles/figures.json`).

## 6. Décisions intégrées

- Joint de battue Unico : 975.301F.ND (omnia) au lieu de 985.301F.ND.
- Serrure Unico : FFR018FND conservée.
- 987702 (inactif) remplacé par 987.004 + 987.005 + 987.006 sur les portes 2 vantaux Unico.
- Fixes : demi-périmètre ≤ 5 m par vitrage.
