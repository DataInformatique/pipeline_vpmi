# config/settings.py
# ─────────────────────────────────────────────────────────────
# Configuration centrale du pipeline VPMI DROM
# Les credentials Odoo sont dans .env — ne jamais les écrire ici
# ─────────────────────────────────────────────────────────────

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # charge automatiquement le fichier .env à la racine

# ── Chemins ──────────────────────────────────────────────────
ROOT_DIR = Path(__file__).parent.parent
DATA_DIR = ROOT_DIR / "data_sources"        # dépôt des CSV Odoo bruts (fallback)
OUTPUT_DIR = ROOT_DIR / "output_data"       # tables propres pour Power BI
LOG_DIR = ROOT_DIR / "logs"

# Référentiels : SharePoint si configuré, sinon dossier local
_sharepoint_path = os.getenv("SHAREPOINT_REF_PATH", "").strip()
REF_DIR = Path(_sharepoint_path) if _sharepoint_path else ROOT_DIR / "referentiels"

# Crée les dossiers locaux s'ils n'existent pas
for d in [DATA_DIR, OUTPUT_DIR, ROOT_DIR / "referentiels", LOG_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── Connexion Odoo (chargée depuis .env) ─────────────────────
ODOO_URL      = os.getenv("ODOO_URL", "")
ODOO_DB       = os.getenv("ODOO_DB", "")
ODOO_USER     = os.getenv("ODOO_USER", "")
ODOO_PASSWORD = os.getenv("ODOO_PASSWORD", "")

def odoo_est_configure() -> bool:
    """Retourne True si les 4 variables Odoo sont renseignées dans .env."""
    return all([ODOO_URL, ODOO_DB, ODOO_USER, ODOO_PASSWORD])

# ── Périmètre DROM ───────────────────────────────────────────
DROM_SOCIETES = [
    "VPMI GUADELOUPE",
    "VPMI MARTINIQUE",
    "VPMI GUYANE",
]

# Société mère qui porte toutes les charges comptables (DROM + AFRIQUE + GROUPE)
# Les filiales DROM n'ont pas de charges propres dans Odoo.
SOCIETE_MERE_CHARGES_KEYWORDS = ("VANDROMME",)

DROM_PAYS = [
    "Guadeloupe",
    "Martinique",
    "Guyane française",
]

TERRITOIRES_LABELS = {
    "GUADELOUPE": "Guadeloupe",
    "MARTINIQUE": "Martinique",
    "GUYANE": "Guyane française",
}

# ── Règles métier (à valider avec la direction) ───────────────
CLIENT_ACTIF_JOURS   = 365   # client actif = commande dans les 12 derniers mois
CLIENT_DORMANT_JOURS = 90    # client dormant = sans commande depuis 90 jours

# ── Encodage des fichiers CSV Odoo (fallback) ─────────────────
CSV_ENCODING  = "latin-1"
CSV_SEPARATOR = None          # None = détection automatique

# ── Noms des fichiers de sortie (pour Power BI) ───────────────
OUTPUT_FILES = {
    "ventes":           OUTPUT_DIR / "F_Ventes.csv",
    "clients":          OUTPUT_DIR / "D_Client.csv",
    "produits":         OUTPUT_DIR / "D_Produit.csv",
    "charges":          OUTPUT_DIR / "F_Charges.csv",
    "objectifs":        OUTPUT_DIR / "F_Objectifs.csv",
    "implantation":     OUTPUT_DIR / "D_Ref_Implantation.csv",
    "labo_territoires": OUTPUT_DIR / "D_Labo_Territoires.csv",
    "groupements":      OUTPUT_DIR / "D_Groupements.csv",
    "date":             OUTPUT_DIR / "D_Date.csv",
    "geographie":       OUTPUT_DIR / "D_Geographie.csv",
    "delegue":          OUTPUT_DIR / "D_Delegue.csv",
    "anomalies":        OUTPUT_DIR / "Journal_Anomalies.csv",
}