# Base de connaissances : dossiers de fabrication ForsterPro

Source : dossiers de fabrication (bons d'atelier LogiKal) et plans des affaires ForsterPro (noms des affaires et des clients retirés), analysés le 10/12/2026 (183 PDF, 164 dossiers d'affaires).
Périmètre : **116 dossiers exploités, 484 châssis** (dernière version de chaque affaire, lots distincts conservés). Les 5 documents CEL sont des plans clients hors format LogiKal et n'ont pas été exploités.
Plans : 60 positions extraites. Les plans des autres affaires n'ont pas été rapatriés.
Règles chiffrées : `regles/regles_affaires.json`. Contrôle du moteur : `data/affaires/controle_affaires.json`.
Ces données issues des affaires viennent en complément : les exports LogiKal de référence (gabarits du configurateur) restent la base.

Convention : **cote de débit = portée + constante** (mm). Statuts :
- *confirmée* : au moins 3 occurrences sur au moins 2 positions, et au moins 90 % identiques à ±0,5 mm ;
- *observée* : homogène, mais trop peu d'occurrences ;
- *variable* : moins de 70 % identiques, donc la règle dépend d'une option non identifiée.

---

## 1. Structure d'un dossier de fabrication

| Bloc | Contenu | Usage configurateur |
|---|---|---|
| En-tête position | Série (avec matière, mode de vitrage joint ou silicone, PV), taille L × H, quantité, poids, modèle | famille / typologie |
| **Dormant** | Profils périphériques D, G, H, B, meneaux (Ha) et traverses (La) | profils_dormant |
| **Éléments `N: typologie`** | fixe, porte 1 ou 2 vantaux, ouvrant, soufflet, oscillo-battant, croisée, repliable, coulissant | découpage de la figure |
| **Vantail 1.x** | Taille Wv × Hv, profils, parcloses, vitrage, ferrures, joints, accessoires | liens vantail ↔ dormant |
| Débit optimisé | Barres de 6000 mm (3000 mm pour seuils et recouvrements), lame de 8 ou 10 mm, chute d'extrémité de 20, 40 ou 60 mm, chute réutilisable à partir de 600 mm | debit_optimise |
| Profilés cintrés | Profils `réf ,cintré` avec angles quelconques (presto XS 36.512, 37.512, 37.523…) | — |

Les profils de dormant et de vantail sont **débités à la cote hors tout, en onglet à 45°**. Les traverses basses de vantail, seuils, renvois d'eau, parcloses et renforts sont coupés **à 90°**.

---

## 2. Familles de châssis rencontrées

| Famille | Châssis | Typologies principales | Caractéristiques |
|---|---|---|---|
| unico | 180 | fixes, porte 1 et 2 vantaux, soufflet, française | série isolée 70 mm ; acier ou alu ; vitrage joint ou silicone (écart 12 mm) |
| unico XS | 45 | fixes, ouvrants française, croisées OB | ouvrants fins, quincaillerie cachée |
| presto 50 | 50 | fixes, portes | non isolé 50 mm ; acier, inox 304, alu |
| La Sécuritive (BETA) | 43 | porte 1 vantail + fixe | anti-effraction, ventouse ; acier ou alu |
| presto 50 protection feu | 27 | portes 2 vantaux surtout | Σ Wv = L − 50 confirmé sur 19 châssis |
| unico E30/EW30 | 24 | fixes, portes 2 vantaux | pare-flamme ; plaque de fixation 987.081 |
| fuego light EI30 / EI60 / EI120 | 55 | fixes, portes | coupe-feu ; vitrage collé silicone, écart 15 mm |
| presto XS | 17 | fixes, ouvrants, croisées, portes | presto fin, souvent cintré |
| unico pliante (BETA) | 26 | repliable | ferrure FMF150 |
| presto 60S | 4 | portes 2 vantaux | plinthe 1140 |
| thermfix vario / light | 5 | façade (fixes, remplissage de portes) | mur-rideau, hors périmètre du configurateur |
| norm 34 / 40 | 4 | fixes | — |
| presto XS coulissant automatique | 2 | porte 2 vantaux + fixes | — |
| **unico pare-balles FB4** | 2 | portes 1 et 2 vantaux + fixes | voir § 3 |

---

## 3. Châssis pare-balles et châssis classique

Les données viennent de deux affaires : une **porte 1 vantail** 1000 × 2500 (152 kg) et un **ensemble** 3620 × 2470 (491 kg : 1 porte 1 vantail, 1 porte 2 vantaux et 5 fixes). L'une des affaires et son lot sont nommés « FB6 », mais la série LogiKal est **« unico pare balle FB4 »**. Il faut vérifier si le niveau FB6 est obtenu par le remplissage.

Base : profils unico standard en acier ZM (dormant 533.751 / 531.751, vantail 533.752 / 533.753, traverse 531.752). On y ajoute :

| Élément ajouté | Référence | Règle observée |
|---|---|---|
| Renfort intérieur aluminium dans chaque profil 533.75x | **983.302** | même coupe que le profil ; dormant : profil − 2 à − 4 ; vantail : profil − 34 ; traverse La : profil − 44 |
| Renfort intérieur aluminium dans chaque profil 531.75x | **983.300** | dormant : profil − 4 ; traverse 90° : identique |
| Renfort de feuillure acier 8 × 8 | **Z-151** | côté paumelles ou serrure, Hv + 10 (dormant H = L − 100) |
| Renfort de feuillure acier 8 × 5 | **Z-152** | 2 par vantail, longueur Hv |
| Cadre de remplissage en plat acier 35 × 5 | FL 35X5 | encadre chaque remplissage, coupe à 90° |
| Parclose en tube acier 15 × 20 × 2 | **RR15/20/2** | traverses = L remplissage + 10 ; montants = H remplissage − 30 |
| Remplissage | « Panneau 38 mm » / « Sans vitrage 38 mm » (57 mm sur l'une des deux affaires) | le vitrage ou panneau balistique n'est pas chiffré dans le dossier |
| Serrure | ISEO Multiblindo E-motion 2300 (multipoint motorisée) avec gâches hautes, basses et médiane, ou KEL 709-35 en 12/24 V | rosace de protection 917.031 |
| Accessoires RC | plat acier usiné CR4 (FFR102FND), bande TESA CR4, plaque de fixation 987.081, 4 paumelles 907.662 | le classement anti-effraction CR4 est cumulé avec le pare-balles |

Différence avec le châssis classique : géométrie et cotes vantail ↔ dormant **identiques à l'unico** (vantail 910 pour L = 1000, soit L − 90 ; Hv = H − 60 avec seuil 10026). Ce qui change : profils doublés par les renforts alu 983.300 et 983.302, feuillures renforcées par Z-151 et Z-152, parcloses en tube acier, quincaillerie lourde et un poids 3 à 4 fois plus élevé. Avec 2 affaires seulement, ces règles sont au statut *observée*.

---

## 4. Règles vantail ↔ dormant

### 4.1 Hauteur vantail : Hv = H + c (selon le raccord au sol)

| Famille | Raccord / plinthe | c | Statut |
|---|---|---|---|
| presto 50 et presto feu | 2211, 1005, 1050, 1060.2, 1055 | **−50** | confirmée (> 25 châssis) |
| presto 50 | 1042.03, plinthe 1042.04 | **−48** | confirmée (11 châssis) |
| presto 50 | plinthe 1021 | −53 | confirmée |
| presto 60S | plinthe 1140 | −51 | observée |
| presto XS | 1149 / 1149-01 | −32 | confirmée |
| presto XS | plinthe 2214 | −17 | observée |
| unico porte | 10017-01, 10018 | **−57** | confirmée |
| unico porte | plinthe 10177 | −60 | confirmée |
| unico porte / E30 | plinthe 10076, 10040 | −55 | confirmée |
| unico porte | 10114 / 10017-02 | −87 / −37 | observée |
| unico pare-balles FB4 | 10026 | −60 | observée |
| La Sécuritive | plinthe 1014 / 1016 / 1010 / 1015 (2 vantaux) | −55 / −51 / −48 / −71 | 1014 confirmée |
| fuego light | plinthe 1091 / 1058 (1 vantail) ; 1051-001 (2 vantaux) | −50 / −90 | confirmée (1091) |
| fuego light fixe (cadre de vitrage) | — | −140 en L et en H | confirmée |
| unico / XS ouvrant, croisée | — | −44 | observée / variable |
| unico pliante | 50 mm / 30 mm | −56 / −36 | observée |

### 4.2 Largeur des vantaux

| Famille / typologie | Règle | Statut |
|---|---|---|
| presto 50 et presto feu, 1 vantail | Wv = L − 80 | confirmée (15 châssis) |
| presto 50 feu, 2 vantaux | Σ Wv = L − 50 | confirmée (19) ; presto 50 standard : −50 dans 78 % des cas, −49 sinon |
| presto 60S, 2 vantaux | Σ Wv = L − 48 | observée |
| presto XS, 1 vantail | L − 44 | confirmée |
| La Sécuritive, 1 vantail | **L − 100** | confirmée |
| fuego light EI60 | L − 80 / Σ L − 130 | confirmée (1 vantail) |
| unico porte 1 vantail | L − 90 | variable (69 % ; −107 à −150 selon le tableau) |
| unico porte 2 vantaux et E30 | **Σ Wv = L − 70** (−69 dans 6 cas) | confirmée en E30 |
| croisée unico / XS | Σ Wv = L − 15 | confirmée (XS) |
| repliable 50 mm | **Σ Wv = L − 110 + 20·n**, vantaux égaux | 22 positions de référence |
| repliable 30 mm et 50+30 | **Σ Wv = L − 70 + 20·n** | observée |

### 4.3 Passage libre (plans)

| Famille | PL 1 vantail | PL total 2 vantaux | PLD |
|---|---|---|---|
| presto 50 | Wvs − 93 (confirmée) | Σ − 156 (feu : −136) | Hv − 22 (confirmée) / −20 |
| unico / XS / E30 | **Wvs − 102,5** (confirmée, 19 cas) | Σ − 185,5 / −186 | Hv − 25 (confirmée) ; E30 plinthe 10076 : −10 |
| fuego EI60 | Wvs − 108 | Σ − 105,5 | ±20 |
| La Sécuritive | Wvs − 73 | — | Hv − 22 |

---

## 5. Remplissage

### 5.1 Vitrage : cote = portée + c

| Famille / zone | L | H | Statut |
|---|---|---|---|
| presto 50 / presto feu, porte | Wv − 156 | Hv − 156 (Hv − 136 avec les raccords 2211 et 1005) | confirmée |
| La Sécuritive, porte | Wv − 136 | Hv − 136 | confirmée (36 cas) |
| fuego light porte (EI30 / EI60) | Wv − 156 | Hv − 156 | confirmée |
| fixe seul presto / fuego / unico | L − 116 | H − 116 | confirmée |
| unico E30, fixe seul | L − 76 | H − 76 | observée |
| fuego fixe (cadre de vitrage) | cadre + 24 | cadre + 24 | confirmée |
| unico porte | Wv − 146 | — | confirmée |
| unico ouvrant / soufflet | −116 (70 %), sinon −90 | — | variable (selon le profil d'ouvrant) |
| unico oscillo-battant, XS ouvrant | −90 | −90 | confirmée |
| presto XS ouvrant / croisée | −56 | −56 | confirmée |
| pliante 50 mm / 30 mm | −146 / −106 | −151 / −131 | confirmée / observée |

### 5.2 Parcloses (coupe à 90°), sur environ 3 000 pièces

| Groupe | Traverses H/B | Montants D/G | Références |
|---|---|---|---|
| Parcloses « portes et fixes » 9012xx et 9013xx | **L vitrage + 16** | **H vitrage − 24** | 901.226, .227, .228, .241, .245, .246, .248, .249, 901.326, .327, .328, **.335**, .337, .338 (toutes confirmées) |
| Parcloses d'ouvrants 90135x et 901.203 | **L vitrage + 10** (+10,5 pour 901.203, +9,5 pour 901.357) | **H vitrage − 20** | 901.203, .350, .351, .352, .355, .357 |
| Tube acier pare-balles | L + 10 | H − 30 | RR15/20/2 |

La **901.335** suit la règle générale : +16 dans 90 % des 126 cas, +12,6 ou +9,6 sur une seule affaire. Le moteur l'utilise donc correctement, mais avec une constante à vérifier.

Choix de la parclose selon le remplissage (observé) : 9 mm acier → 901.246 ; 26 mm → 901.226 ; 28 mm → 901.241 ; 6 mm inox → 901.546 ; unico 32 mm → 901.227.

---

## 6. Profils de vantail et traverses basses

- Montants et traverse haute de vantail : **cote = Hv ou Wv**, constante 0, en onglet, toutes familles.
- Traverses basses à 90° :
  - presto 032.806 : Wv − 140 (1 vantail), Wv − 40 (2 vantaux) ;
  - presto 032.855 : Wv − 140 ;
  - fuego 736.856 : Wv − 100 ;
  - unico renvoi d'eau 963.302 : Wv − 50 ;
  - unico 903.301 / 903.302 : Wv − 54 ;
  - pliante 531.755 : Wv − 130 (50 mm) / Wv − 90 (30 mm).
- Traverse basse presto selon le raccord : 2211 → 032.806 ; 1005 → 032.851 ; 1042.03 → 032.852 + brosse 963.301.

---

## 7. Écarts avec le moteur actuel (`gabarits.json`)

Sur les 78 châssis recalculables (presto et unico, figures 001 et 007) :
- 344 lignes conformes ;
- 243 écarts de cote ;
- 36 coupes différentes ;
- 791 pièces absentes du moteur ;
- 744 pièces du moteur absentes des affaires.

À intégrer :
1. **Hv selon le raccord au sol** (tableau 4.1) ; le moteur applique toujours −50 en presto et −57 en unico.
2. **Choix de la parclose** selon le remplissage et la matière.
3. **Traverse basse de vantail** selon le raccord au sol.
4. **Vitrage +20 en hauteur** avec les raccords 2211 et 1005.
5. **Unico 2 vantaux : Σ Wv = L − 70**.
6. **Traverse intermédiaire de vantail** (soubassement, 531.752).
7. **Nouvelles familles** : La Sécuritive, presto XS, presto 60S, fuego EI30 / EI60 / EI120, E30, pare-balles FB4, pliante (406 châssis hors catalogue).

---

## 8. Limites

- Les plans n'ont été rapatriés que pour une partie des affaires (60 positions). Les règles de passage libre restent sur un petit échantillon.
- Le texte des plans perd la virgule décimale : les passages libres supérieurs à 3000 sont divisés par 10.
- Les règles *observées* sont à valider avant intégration. Les règles *variables* signalent une option non encore identifiée (profil d'ouvrant, tableau de porte).
- Pour le pare-balles, seul le niveau FB4 est décrit. Rien ne permet de distinguer FB6 de FB4 dans les données.
