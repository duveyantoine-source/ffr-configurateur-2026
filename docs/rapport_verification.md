# Rapport de vérification des règles

Positions LogiKal recalculées : **77** — lignes comparées : **4359** — écarts non expliqués : **0** — écarts expliqués (mise à jour base LogiKal) : **96**

Tolérances : profilés et parcloses ±0,1 mm, vitrages ±1 mm, joints ±15 mm (édités au cm, allongement LogiKal ≈ 3 %).

## Statut des règles

| Statut | Nombre | Signification |
|---|---|---|
| validée | 1688 | formule confirmée par au moins une variation de cote (positions « spé » ou mutualisation entre figures) |
| déduite | 1148 | formule cohérente avec les positions standard seulement (cotes standard PL 900 × 2100) |
| constante | 598 | quantité fixe par figure (ferrures, accessoires) |
| table | 290 | boutons autotaraudeurs selon la longueur des parcloses (regles/boutons.json) |
| approchée | 0 | joints de dormant : formule linéaire ±10 mm, à confirmer |
| variable / échec | 0 | à arbitrer (voir ci-dessous) |

## Résultat par position

| Gabarit | Position | Export | Lignes | Résultat |
|---|---|---|---|---|
| presto/ext/001 | Ext 001 | presto | 25 | OK |
| presto/ext/001 | Ext 001 | presto_avec_cote_spé | 25 | OK |
| presto/ext/001 | Ext 001 - Copie | presto_avec_cote_spé | 25 | OK |
| presto/ext/002 | Ext 002 | presto | 38 | OK |
| presto/ext/003 | Ext 003 | presto | 38 | OK |
| presto/ext/003b | Ext 003b | presto | 38 | OK |
| presto/ext/004 | Ext 004 | presto | 59 | OK |
| presto/ext/004 | Ext 004 | presto_avec_cote_spé | 59 | OK |
| presto/ext/004b | Ext 004b | presto | 59 | OK |
| presto/ext/005 | Ext 005 | presto | 41 | OK |
| presto/ext/006 | Ext 006 | presto | 62 | OK |
| presto/ext/007 | Ext 007 | presto | 39 | OK |
| presto/ext/007 | Ext 007 | presto_avec_cote_spé | 39 | OK |
| presto/ext/008 | Ext 008 | presto | 52 | OK |
| presto/ext/009 | Ext 009 | presto | 52 | OK |
| presto/ext/009b | Ext 009b | presto | 52 | OK |
| presto/ext/010 | Ext 010 | presto | 73 | OK |
| presto/ext/010b | Ext 010b | presto | 73 | OK |
| presto/ext/011 | Ext 011 | presto | 55 | OK |
| presto/ext/012 | Ext 012 | presto | 76 | OK |
| presto/int/001 | Int 001 | presto | 25 | OK |
| presto/int/002 | Int 002 | presto | 38 | OK |
| presto/int/003 | Int 003 | presto | 38 | OK |
| presto/int/003b | Int 003b | presto | 38 | OK |
| presto/int/004 | Int 004 | presto | 59 | OK |
| presto/int/004 | Int 004 | presto_int_spé | 59 | OK |
| presto/int/004 | Int 004 - Copie | presto_int_spé | 59 | OK |
| presto/int/004 | Int 004 - Copie (2) | presto_int_spé | 59 | OK |
| presto/int/004 | Int 004 - Copie (3) | presto_int_spé | 59 | OK |
| presto/int/004b | Int 004b | presto | 59 | OK |
| presto/int/005 | Int 005 | presto | 41 | OK |
| presto/int/006 | Int 006 | presto | 62 | OK |
| presto/int/007 | Int 007 | presto | 39 | OK |
| presto/int/008 | Int 008 | presto | 52 | OK |
| presto/int/009 | Int 009 | presto | 52 | OK |
| presto/int/009b | Int 009b | presto | 52 | OK |
| presto/int/010 | Int 010 | presto | 73 | OK |
| presto/int/010b | Int 010b | presto | 73 | OK |
| presto/int/011 | Int 011 | presto | 55 | OK |
| presto/int/012 | Int 012 | presto | 76 | OK |
| unico/ext/001 | Ext 001 | unico | 28 | OK (2 expliqué(s)) |
| unico/ext/001 | Ext 001 | unico_avec_cote_spé | 28 | OK |
| unico/ext/001 | Ext 001 - Copie | unico_avec_cote_spé | 28 | OK |
| unico/ext/002 | Ext 002 | unico | 44 | OK (2 expliqué(s)) |
| unico/ext/003 | Ext 003 | unico | 44 | OK (2 expliqué(s)) |
| unico/ext/003b | Ext 003b | unico | 44 | OK (2 expliqué(s)) |
| unico/ext/004 | Ext 004 | unico | 71 | OK (2 expliqué(s)) |
| unico/ext/004b | Ext 004b | unico | 71 | OK (2 expliqué(s)) |
| unico/ext/005 | Ext 005 | unico | 59 | OK (2 expliqué(s)) |
| unico/ext/006 | Ext 006 | unico | 74 | OK (2 expliqué(s)) |
| unico/ext/007 | Ext 007 | unico | 47 | OK (4 expliqué(s)) |
| unico/ext/008 | Ext 008 | unico | 63 | OK (4 expliqué(s)) |
| unico/ext/009 | Ext 009 | unico | 63 | OK (4 expliqué(s)) |
| unico/ext/009b | Ext 009b | unico | 63 | OK (4 expliqué(s)) |
| unico/ext/010 | Ext 010 | unico | 90 | OK (4 expliqué(s)) |
| unico/ext/010b | Ext 010b | unico | 90 | OK (4 expliqué(s)) |
| unico/ext/011 | Ext 011 | unico | 66 | OK (4 expliqué(s)) |
| unico/ext/011 | Ext 011 | unico_avec_cote_spé | 67 | OK |
| unico/ext/012 | Ext 012 | unico | 93 | OK (4 expliqué(s)) |
| unico/int/001 | Int 001 | unico | 29 | OK (2 expliqué(s)) |
| unico/int/002 | Int 002 | unico | 45 | OK (2 expliqué(s)) |
| unico/int/003 | Int 003 | unico | 45 | OK (2 expliqué(s)) |
| unico/int/003b | Int 003b | unico | 45 | OK (2 expliqué(s)) |
| unico/int/004 | Int 004 | unico | 72 | OK (2 expliqué(s)) |
| unico/int/004b | Int 004b | unico | 72 | OK (2 expliqué(s)) |
| unico/int/004b | Int 004b | unico_avec_cote_spé | 72 | OK |
| unico/int/004b | Int 004b - Copie | unico_avec_cote_spé | 72 | OK |
| unico/int/005 | Int 005 | unico | 60 | OK (2 expliqué(s)) |
| unico/int/006 | Int 006 | unico | 75 | OK (2 expliqué(s)) |
| unico/int/007 | Int 007 | unico | 49 | OK (4 expliqué(s)) |
| unico/int/008 | Int 008 | unico | 65 | OK (4 expliqué(s)) |
| unico/int/009 | Int 009 | unico | 65 | OK (4 expliqué(s)) |
| unico/int/009b | Int 009b | unico | 65 | OK (4 expliqué(s)) |
| unico/int/010 | Int 010 | unico | 92 | OK (4 expliqué(s)) |
| unico/int/010b | Int 010b | unico | 92 | OK (4 expliqué(s)) |
| unico/int/011 | Int 011 | unico | 68 | OK (4 expliqué(s)) |
| unico/int/012 | Int 012 | unico | 95 | OK (4 expliqué(s)) |

## Écarts expliqués

- `985.631F.ND` (export bons_unico.json) : pièces d'étanchéité semi-fixe : une seule référence selon la position du semi-fixe (fiche montage), l'ancien export listait les deux
- `985.632F.ND` (export bons_unico.json) : idem 985.631
- `987702` (export bons_unico.json) : article inactif remplacé par 987.004 + 987.005 + 987.006 (analyse matière récente, décision 10/12/2026)
- `985.304F.ND` (export bons_unico.json) : base LogiKal mise à jour : longueurs 985.304 / 985.305 inversées sur le vantail (somme identique)
- `985.305F.ND` (export bons_unico.json) : base LogiKal mise à jour : longueurs 985.304 / 985.305 inversées sur le vantail (somme identique)
