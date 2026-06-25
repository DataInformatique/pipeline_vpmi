# config/utils.py
# ─────────────────────────────────────────────────────────────
# Fonctions utilitaires partagées dans tout le pipeline
# ─────────────────────────────────────────────────────────────

import logging
import re
from datetime import datetime
from pathlib import Path

from config.settings import LOG_DIR


def get_logger(name: str) -> logging.Logger:
    """Logger centralisé : console + fichier horodaté."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")

    # Console
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # Fichier
    log_file = LOG_DIR / f"pipeline_{datetime.now().strftime('%Y%m%d')}.log"
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def normalize_amount(value) -> float:
    """
    Convertit un montant texte Odoo en float.
    Gère : '1 234,56' → 1234.56 / '25,71' → 25.71 / '374,26 ?' → 374.26 / None → 0.0
    Le symbole € peut être dégradé en '?' selon l'encodage de l'export Odoo.
    """
    if value is None:
        return 0.0
    s = str(value).strip()
    if s in ("", "nan", "NaN"):
        return 0.0
    s = re.sub(r'[€$£¥?]', '', s)
    s = s.replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def normaliser_ordre_analytique(tag: str) -> tuple[str, bool]:
    """
    Réordonne les niveaux analytiques dans l'ordre officiel A→B→C→D→E.

    Odoo garantit cet ordre dans l'interface, mais les exports CSV peuvent
    retourner les niveaux dans n'importe quel ordre (ex: C, A, B, D, E).

    Retourne (tag_réordonné, a_été_corrigé).
    Exemples :
      "C - PHARMACIE, A - DROM, B - GUADELOUPE"
      → ("A - DROM, B - GUADELOUPE, C - PHARMACIE", True)
    """
    if not isinstance(tag, str) or not tag.strip():
        return tag, False

    pattern = r'\b([A-E])\s*-\s*([^,]+)'
    matches = re.findall(pattern, tag)
    if not matches:
        return tag, False

    keys = [m[0] for m in matches]
    if keys == sorted(keys):          # déjà dans l'ordre
        return tag.strip(), False

    reordered = ", ".join(f"{k} - {v.strip()}" for k, v in sorted(matches, key=lambda m: m[0]))
    return reordered, True


def parse_etiquette_analytique(tag: str) -> dict:
    """
    Parse le champ multi-valeurs Odoo en colonnes structurées.

    Exemples gérés :
      "A - DROM, B - GUADELOUPE, C - PHARMACIE, D - GPT LPC, E - POT A"
      "TRANSPORT, A - DROM, B - GUADELOUPE"
      "AFRIQUE, SENEGAL, GROSSISTE"
    """
    result = {
        "zone": None,
        "territoire": None,
        "type_client": None,
        "groupement": None,
        "potentiel": None,
    }

    if not isinstance(tag, str) or not tag.strip():
        return result

    pattern = r'\b([A-E])\s*-\s*([^,]+)'
    mapping = {
        "A": "zone",
        "B": "territoire",
        "C": "type_client",
        "D": "groupement",
        "E": "potentiel",
    }

    for match in re.finditer(pattern, tag):
        key = match.group(1)
        value = match.group(2).strip()
        if key in mapping and result[mapping[key]] is None:
            result[mapping[key]] = value

    # Normaliser le potentiel : "POT A" → "A"
    if result["potentiel"]:
        pot = result["potentiel"].upper().replace("POT", "").strip()
        result["potentiel"] = pot if pot in ("A", "B", "C", "D") else result["potentiel"]

    # Normaliser le territoire
    from config.settings import TERRITOIRES_LABELS
    if result["territoire"]:
        t = result["territoire"].upper().strip()
        result["territoire"] = TERRITOIRES_LABELS.get(t, result["territoire"])

    return result


def parse_categorie_produit(categorie: str) -> dict:
    """
    Parse "Distribution / BIODERMA / ATODERM"
    → {"type_distrib": "Distribution", "laboratoire": "BIODERMA", "gamme": "ATODERM"}
    """
    result = {"type_distrib": None, "laboratoire": None, "gamme": None}
    if not isinstance(categorie, str):
        return result
    parts = [p.strip() for p in categorie.split("/")]
    if len(parts) >= 1:
        result["type_distrib"] = parts[0]
    if len(parts) >= 2:
        result["laboratoire"] = parts[1]
    if len(parts) >= 3:
        result["gamme"] = parts[2]
    return result


_ORTHOGRAPHE_OFFICIELLE: dict[str, str] = {
    "GROSSISTE":       "GROSSISTES",
    "DISTRIBUTEUR":    "DISTRIBUTEURS",
    "RCI":             "COTE D IVOIRE",
    "COTE D'IVOIRE":   "COTE D IVOIRE",
    "E-COMMERCE":      "ECOMMERCE",
    "ECOM":            "ECOMMERCE",
    "PHARMACIES":      "PHARMACIE",
    "BOUTIQUE BEAUTE": "BOUTIQUE BB",
    "GUYANE FRANCAISE":"GUYANE",
    "GUADELOUPE":      "GUADELOUPE",   # conservé pour contrôle
    "MARTINIQUE":      "MARTINIQUE",
}


def normaliser_valeur_analytique(valeur: str) -> tuple[str, bool]:
    """
    Corrige l'orthographe selon le référentiel officiel VPMI.
    Retourne (valeur_normalisée, a_été_corrigée).
    """
    if not isinstance(valeur, str):
        return valeur, False
    upper = valeur.upper().strip()
    if upper in _ORTHOGRAPHE_OFFICIELLE:
        corrected = _ORTHOGRAPHE_OFFICIELLE[upper]
        return corrected, corrected != valeur.strip()
    return valeur.strip(), False


def parse_produit_code(produit: str) -> dict:
    """
    Parse "[D42011A60] HYGIENE INTIME QUOTIDIENNE B/500ml"
    → {"code_produit": "D42011A60", "nom_produit": "HYGIENE INTIME QUOTIDIENNE B/500ml"}
    """
    result = {"code_produit": None, "nom_produit": None}
    if not isinstance(produit, str):
        return result
    match = re.match(r'^\[([^\]]+)\]\s*(.*)', produit.strip())
    if match:
        result["code_produit"] = match.group(1).strip()
        result["nom_produit"] = match.group(2).strip()
    else:
        result["nom_produit"] = produit.strip()
    return result
