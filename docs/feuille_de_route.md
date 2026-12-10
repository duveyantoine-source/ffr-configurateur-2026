# Feuille de route

## Fait (v0.1)
- [x] Lecture des bons d'atelier LogiKal (Unico, Presto, standard + cotes spé)
- [x] Règles de débit des 64 gabarits (2 séries × 2 sens × 16 figures)
- [x] Moteur de calcul d'une position
- [x] Vérification sur les 77 positions exportées (0 écart non expliqué)
- [x] Base articles 2026 (Masterlist + tarif complémentaire) avec rouleaux de joints
- [x] Packs de quincaillerie CR2/CR3 Unico
- [x] Contrôles : abaque paumelles, demi-périmètre des fixes ≤ 5 m

## Fait (v0.2 — application)
- [x] Interface locale : affaires, bibliothèque, éditeur de position avec aperçu et coût en direct, validation
- [x] Options : DIN, paumelles 2/3, packs CR2/CR3 / anti-panique, épaisseur de remplissage → parclose et joints, ajouts / retraits
- [x] Besoin matière (barres, rouleaux optimisés, UV, prix), débit optimisé multi-châssis, coût de revient et offre
- [x] PDF offre, besoin matière, bons d'atelier, débit, plans ; Excel ; DXF ; liens Docu Portal partout

## À faire
1. Abaque vitrage complet (épaisseurs → parclose, joints, pont de feuillure) dans `data/vitrages.json`.
2. Format Excel cible (gabarit à fournir) → adapter `src/ffr/excel.py`.
3. Packs feu (EI30/60/90) et règles de compatibilité PV.
4. Hauteur de feuillure exacte pour les packs (aujourd'hui : hauteur vantail).
5. ~~Coupes dans les plans~~ (fait : catalogues de coupe LogiKal dans l'éditeur et les bons d'atelier ; plans façon LogiKal
   avec cartouche, coupes horizontale / verticale cotées pour la position) ; reste : coupes des traverses
   intermédiaires ajoutées, coupes redessinées à l'épaisseur de remplissage retenue, comparaison débit avec LogiKal.
6. Temps de fabrication réels pour le coût de revient (aujourd'hui : forfait heures / vantail / fixe).
7. Phase 2 : Supabase (stockage, auth) + Vercel.

## Questions ouvertes
- Abaque paumelles : nombre de paumelles auquel correspond le tableau (hypothèse : 2). Les packs CR prévoient 2 paumelles.
- Prix manquants : 986.451, 986.453, 986.455 (serrures FUHR Autosafe 855).
- Poids du vitrage pour le contrôle paumelles : 25 kg/m² provisoire, en attente de la liste des vitrages.
- Figures validées uniquement sur cotes standard (1 148 lignes « déduites ») : une position spé par figure 005/006/009/010/011/012
  confirmerait les déductions des fixes.
