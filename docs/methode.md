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

Chaque cote débitée = **une portée réelle + une constante de déduction**, à ±0,1 mm (vitrages ±0,5 mm) sur toutes les observations.
Portées admises selon le rôle de la pièce :

| Pièce | Largeur | Hauteur |
|---|---|---|
| vantail (profilés, parcloses, vitrage) | vantail de service, semi-fixe ou total | Hv |
| fixe latéral (1 fixe) | W − Wv | H, Hv ou H − Hv |
| fixes latéraux (2 fixes égaux) | (W − Wv) / 2 | idem |
| imposte au-dessus de la porte | Wv | H − Hv |
| dormant : traverse haute pleine | W | — |
| dormant : seuil, traverse d'imposte de porte (profils « à joint ») | Wv | — |
| dormant : traverses des fixes | W − Wv ou (W − Wv)/2 | H, Hv ou H − Hv |

Contrôle automatique (`tests/test_coherence.py`) : élargir un fixe de 400 mm ne modifie aucune pièce de la porte et
élargit les vitrages de fixe de 400 (ou 200 × 2) ; rehausser l'imposte de 300 mm ne modifie pas la porte.
Liens entre cotes (`liens` dans gabarits.json) : sans fixe latéral, Wv = W − c ; sans imposte, Hv = H − c.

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
Joints de dormant (905.306 Presto, 985.304 Unico) : 1,028 × somme des profilés de dormant « à joint » (533.75x / 032.80x) + 10 mm (±7 mm).

Chiffrage des joints : les rouleaux disponibles par article sont dans `data/articles.json` (`rouleaux`). L'optimisation
retient la combinaison de rouleaux la moins chère couvrant le besoin (à implémenter avec le module d'analyse matière).

## 5. Accessoires et ferrures

- Quantités fixes par figure (statut « constante »).
- Boutons autotaraudeurs 906.579 : nombre par parclose selon sa longueur (`regles/boutons.json`), seuils au milieu
  de deux longueurs observées.
- Douilles d'écoulement 900.100 (fiche de montage Forster : trous Ø10 à 80 mm des extrémités, entraxe max 500 mm) :
  n = ⌈(L − 160) / 500⌉ + 1 par traverse basse drainée, L ≈ largeur du vitrage − 40 mm (constante calée sur les 77 positions,
  intervalle admissible −77 à −14 mm). Vantaux : sur le champ porte ; fixes et impostes : sur le dormant.
- Pièces d'étanchéité du vantail semi-fixe Unico (fiche « Montage du joint, étanchéité porte ») : 985.631 ×2 si le semi-fixe
  est à gauche, 985.632 ×2 s'il est à droite (DIN G → 985.632, DIN D → 985.631), jamais les deux.
- Paumelles : 3 par vantail par défaut, option 2 ; contrôle par l'abaque PDF320_0003 (`regles/figures.json`).

## 6. Décisions intégrées

- Joint de battue Unico : 975.301F.ND (omnia) au lieu de 985.301F.ND.
- Serrure Unico : FFR018FND conservée.
- 987702 (inactif) remplacé par 987.004 + 987.005 + 987.006 sur les portes 2 vantaux Unico.
- Fixes : demi-périmètre ≤ 5 m par vitrage.

## 7. Articles et prix

`data/articles.json` : Masterlist FR 2026 prioritaire, puis « Tarif si manquant FFR 062026 » pour les articles absents
(champ `source_prix`). Introuvables dans les deux : 986.451, 986.453, 986.455 (serrures FUHR des packs CR2).

## 8. Packs de quincaillerie classés (CR2 / CR3)

`data/packs_quincaillerie.json`, depuis « Serrure pour solution special V6.xlsx » (feuille Batimat eff, 9 configurations Unico) :
critères (série, classement, verrouillage, contrôle d'accès, organe extérieur, anti-panique), articles du vantail principal
par plage de hauteur de feuillure, articles du vantail secondaire, notes.

## Export « Zusatzartikel » (import LogiKal)

Gabarit : `sources/export/2020 - Import - EN - Zusatzartikel.xlsx` (16 colonnes, listes en `Tabelle2`).
Module : `src/ffr/export_zusatzartikel.py` — `python -m ffr.export_zusatzartikel positions.json -o sortie.xlsx [--vitrages] [--detail] [--format-ref catalogue] [--couleur X]`.

| Pièce moteur | Lenght [mm] | Quantity | Per Meter | Formula | Location | Angles | Price |
|---|---|---|---|---|---|---|---|
| profilé / parclose | longueur de coupe | qté × mult × qté position | 1 | Fixed Length | H→Top, B→Bottom, G→Left, D→Right, Ha→Free | coupe LogiKal (90/135) | €/m |
| joint | mètres × 1000 (cumul par réf.) | qté position | 1 | Fixed Length | Free | — | €/m |
| accessoire / ferrure | 0 | quantité | 1 si article au mètre | Fixed Length | Free | — | €/pce |
| vitrage (option) | largeur | quantité | — | Fixed Length | Free | — | vide |

Vitrage : Formula 2 = Fixed Height, Length 2 = hauteur (article de surface, réf. paramétrable, `VITRAGE` par défaut).
Assembly Name = repère de position. Lignes identiques regroupées par position (sauf `--detail`).
Contrôle préalable : cotes incohérentes avec les liens du gabarit (Wv = W − c, Hv = H − c) → erreur.

À confirmer côté LogiKal : format du n° d'article attendu (réf. pointée ou n° catalogue compact), valeur de « Per Meter » (1 / Yes), usage de « Extension ».
