"""Réglages de l'application (surchargeables par variables d'environnement ou config.local.json)."""
from __future__ import annotations

import json
import os

from .observations import RACINE

_DEFAUT = {
    # Lien article Docu Portal : base + référence complète (ex. .../articles/907.662F.ND)
    "docuportal_base": "https://cloud.forstersystems.com/apps/docu-portal/fr/articles/",
    "dossier_projets": str(RACINE / "data" / "projets"),
    "societe": "Forster France",
    "adresse": "Forster Systèmes de Profilés SAS, 1 rue Victor Cousin FR-77127 Lieusaint",
    "site": "www.forstersystems.com",
    # Paramètres de coût par défaut d'une nouvelle affaire
    "couts_defaut": {
        "taux_horaire": 55.0,          # EUR/h atelier
        "heures_base_position": 2.0,   # préparation, manutention
        "heures_par_vantail": 3.0,
        "heures_par_champ_fixe": 1.0,
        "heures_par_m_soudure": 0.0,
        "coef_vente": 1.35,            # prix de vente = coût de revient x coef
        "remise_matiere_pct": 0.0,     # remise fournisseur sur tarif Forster
        "vitrage_eur_m2": 0.0,         # 0 = vitrage non fourni
    },
    "debit": {"trait_scie": 8.0, "chute_extremite": 40.0, "chute_reutilisable": 600.0},
}


def config() -> dict:
    c = json.loads(json.dumps(_DEFAUT))
    local = RACINE / "config.local.json"
    if local.exists():
        c.update(json.loads(local.read_text(encoding="utf-8")))
    if os.environ.get("FFR_DOCUPORTAL_BASE"):
        c["docuportal_base"] = os.environ["FFR_DOCUPORTAL_BASE"]
    if os.environ.get("FFR_PROJETS"):
        c["dossier_projets"] = os.environ["FFR_PROJETS"]
    return c


def lien_docuportal(ref: str | None) -> str | None:
    if not ref:
        return None
    return config()["docuportal_base"] + str(ref)
