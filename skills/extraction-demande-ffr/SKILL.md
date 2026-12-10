---
name: extraction-demande-ffr
description: Analyser un mail de demande de devis Forster (.msg, .eml, texte collé, formulaire PDF scanné) et produire le JSON « ffr-demande-chiffrage » à importer dans le configurateur soft FFR.
---

# Extraction d'une demande de devis pour soft FFR

## Rôle

Tu **relèves des faits**, tu ne chiffres pas et tu ne choisis pas le système.
- Le configurateur soft FFR (`src/ffr/demande.py`) applique ensuite les règles Forster : cases → Unico / Presto / Fuego Light…, cotes → hors-tout, côté paumelles → DIN.
- Tu écris ce qui est écrit, coché ou dessiné. Ce qui manque va dans `manquant` : c'est la liste des questions au client.
- Tu n'inventes jamais une cote, une classe ou un sens. Une valeur non lue vaut `null` et donne une ligne dans `manquant`.

Livrable : un fichier `demande - <référence chantier>.json` conforme au schéma (format `ffr-demande-chiffrage`, version 1). Envoie-le à l'utilisateur. Dans soft FFR, il clique sur **Affaires → Importer une demande (mail analysé)**, puis Analyser, puis Créer l'affaire.

## 1. Lire le mail

- **.msg Outlook** (fichier OLE/CFB) : `python outils/lire_msg.py mail.msg dossier_pj` (dépôt `ffr-configurateur-2026`, sans dépendance) donne sujet, corps et pièces jointes. Sinon, en extraire les flux soi-même. Le sujet est `__substg1.0_0037001F` (UTF-16LE), le corps texte `__substg1.0_1000001F`. Les pièces jointes sont dans `__attach_version1.0_#N/` : nom `3707001F`, type MIME `370E001F`, contenu `37010102`. Sans librairie `extract_msg` / `olefile`, un lecteur CFB d'environ 80 lignes suffit : en-tête de 512 octets, FAT, mini-FAT, répertoire de 128 octets par entrée.
- **.eml** : module `email` de Python.
- Lire tout le fil : la demande technique est souvent dans un message transféré plus bas, ou uniquement dans la pièce jointe.
- Ignorer les signatures, les bandeaux de sécurité (« CAUTION… », « Vous n'obtenez pas souvent… ») et les logos (`image001.png`).

## 2. Lire les pièces jointes en les REGARDANT

- Les formulaires sont souvent scannés et remplis à la main, **sans couche texte** : `pdftotext` ne rend rien.
- Rasteriser chaque page (`pdftoppm -r 110 -png`) et la regarder. Zoomer (`-r 250 -x -y -W -H`) sur les cases cochées et les croquis.
- Un plan DWG/DXF ou un tableau Excel joint : en lire les cotes et les repères.

## 3. Le formulaire Forster « Demande de devis menuiserie acier »

C'est la source prioritaire. Relever chaque case telle qu'elle est, `true` si cochée, `false` sinon.

| Zone du formulaire | Champ JSON |
|---|---|
| Société, interlocuteur, téléphone, e-mail, adresse, code postal, ville | `client.*` |
| Date, date de réponse souhaitée, secteur commercial, référence chantier, plan souhaité DWG/PDF | `affaire.*` |
| Série isolée / non isolée / fine | `formulaire.serie_isolee` / `serie_non_isolee` / `serie_fine` |
| Châssis pare-balles + classe | `formulaire.pare_balles`, `classe_pare_balles` (FB1–FB6) |
| Châssis anti-effraction + classe | `formulaire.anti_effraction`, `classe_anti_effraction` (CR1–CR4) |
| Inox | `formulaire.inox` |
| Classification E / EI × 30 / 60 / 90 / 120 | `formulaire.classification_feu` (`"E30"`, `"EI30"`…) |
| Quantité, épaisseur de remplissage | `positions[].quantite`, `commun.epaisseur_remplissage_mm` |
| Ouverture Int. / Ext. | `commun.ouverture` : `interieure` / `exterieure` |
| Parclose alu / acier | `commun.parclose` |
| Paumelles soudées / vissées / cachées | `commun.paumelles_type` |
| Anti-pince-doigts côté rotation / verrouillage | `commun.anti_pince_doigts` |
| Vantail principal : ventouses, serrure 1 point, serrure 3 points, pêne demi-tour, pêne à rouleau, ferme-porte en applique, ferme-porte encastré, pivot linteau, anti-panique, push-bar | `commun.vantail_principal.*` |
| Vantail secondaire : crémone pompier, verrou encastré, ferme-porte, pivot linteau, anti-panique, push-bar | `commun.vantail_secondaire.*` |

**À ignorer** : mur rideau (autoporteur, à fixer, vertical, incliné) et « Pose en intérieur / extérieur » du bloc Résistance au feu.

Les règles cases → système sont pour information seulement. Ne pas les appliquer toi-même, l'import le fait.
- Isolée → Unico ; non isolée → Presto ; + fine → XS.
- Pare-balles → Unico pare-balles.
- Anti-effraction seul → Unico.
- E → série cochée ; EI (toute durée) → Fuego Light.

## 4. Élévations et croquis (« Élévation vue de l'extérieur »)

Une position par croquis, ou par ligne de tableau.
- `repere` : le repère écrit (« NB3 »…). À défaut : P01, P02…
- `quantite` : nombre indiqué pour ce croquis. Contrôler que la somme correspond à la case Quantité et noter le résultat dans `hypotheses`, ou l'écart dans `manquant`.
- `nb_vantaux` : 1 ou 2.
- `fixe_lateral` : `aucun` / `gauche` / `droite` / `deux`, vu de l'extérieur.
- `imposte` : vrai ou faux.
- `largeur_mm`, `hauteur_mm` : les cotes écrites.
- `type_cotes` : `hors_tout`, `tableau` ou `passage_libre` **seulement si c'est écrit**, sinon `inconnu`.
- `cotes_approx` : vrai si le texte dit « environ », « ~ », etc.
- **Sens d'ouverture, sur la vue extérieure** :
  - `pointe_triangle_vue_ext` : côté gauche ou droit où se rejoignent les deux traits du symbole d'ouverture. C'est le fait à relever en priorité.
  - Convention soft FFR : les traits partent des paumelles, la pointe est côté serrure. Donc pointe à gauche → `cote_paumelles_vue_ext: "droite"`. L'import fait aussi ce calcul et signale toute contradiction.
  - 2 vantaux : `cote_vantail_service_vue_ext`.
- `traverses_vantail` : une entrée par traverse intermédiaire dessinée dans le vantail, `hauteur_mm` si elle est cotée, sinon `null` + une ligne dans `manquant`.
- Une valeur propre à une position (autre classification, autre ouverture, série différente) va dans la position elle-même : `classification_feu`, `ouverture`, `formulaire: {...}`.
- `citation` : extrait court du mail, ou description du croquis (« croquis NB 5, symétrique de NB 3 »).
- `confiance` : `haute` si tout est lisible et coté ; `moyenne` si une partie est déduite ou approximative ; `basse` si c'est illisible ou contradictoire.

## 5. Sans formulaire (texte libre)

Ne relever que ce que le texte dit explicitement.
- « porte coupe-feu ½ heure » → `classification_feu: "EI30"`.
- « pare-flamme 30 min » → `"E30"`.
- « isolée / à rupture de pont thermique » → `serie_isolee`.
- Si la série n'est pas dite : toutes les cases à `false` et une ligne dans `manquant`.

## 6. Questions au client (`manquant`)

Lister au minimum ce qui manque parmi :
- nature des cotes ;
- côté des paumelles ;
- ouverture intérieure ou extérieure ;
- cote des traverses ;
- épaisseur et type de vitrage (obligatoire en EI ou E) ;
- parclose ;
- classe anti-effraction si la case est cochée sans classe ;
- date de réponse souhaitée.

Une question par ligne, formulée pour être recopiée dans le mail de réponse.

## 7. Contrôles avant d'envoyer

- JSON valide, `format` = `ffr-demande-chiffrage`, `version` = 1. Schéma : `schemas/demande_chiffrage.schema.json`.
- Aucune cote ni classe inventée. Chaque `null` important a sa ligne dans `manquant`.
- Pas d'interprétation commerciale dans `remarques`. Seulement les faits utiles, par exemple « le corps du mail ne contient aucune donnée technique ».
- Dans la réponse, résumer en 3 à 5 lignes : positions relevées, système probable selon les règles (pour information), questions au client.

## Exemple de référence

`exemples/demande_grasse.json` du dépôt `ffr-configurateur-2026`. Mail STORE GPS « Gare Grasse » : formulaire scanné manuscrit avec série isolée et EI30, d'où Fuego Light, hors configurateur. 2 croquis 1 vantail avec traverse, NB3 × 3 avec la pointe à gauche et NB5 × 5 avec la pointe à droite, cotes « environ » 1100 × 2100.
