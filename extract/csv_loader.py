# extract/csv_loader.py
# ─────────────────────────────────────────────────────────────
# Chargement des exports CSV Odoo (mode manuel, sans API)
# À utiliser tant que l'API n'est pas configurée
# ─────────────────────────────────────────────────────────────

from pathlib import Path

import pandas as pd

from config.settings import CSV_ENCODING, DATA_DIR
from config.utils import get_logger

logger = get_logger("csv_loader")

# Mapping colonnes Odoo export → noms internes normalisés
COLONNES_VENTES = {
    "ID": "id_ligne",
    "Partenaire/Référence": "ref_partenaire",
    "Numéro": "numero_facture",
    "Date de facturation": "date_facturation",
    "Partenaire/Pays": "pays",
    "Société": "societe",
    "Partenaire": "partenaire",
    "Partenaire/Liste Étiquettes": "etiquettes_analytiques",
    "Catégorie de produits": "categorie_produit",
    "Produit/Code-barres": "ean",
    "Produit": "produit_raw",
    "Quantité": "quantite_raw",
    "Produit/Coût": "cout_produit_raw",
    "Prix unitaire": "prix_unitaire_raw",
    "Remise (%)": "remise_raw",
    "Crédit": "credit_raw",
    "Débit": "debit_raw",
    "Partenaire/Liste Comptes analytiques": "comptes_analytiques",
    "Référence": "reference",
    "Journal": "journal",
    # Alias noms tronqués (export Grand Livre Analytique)
    "Socit": "societe",
    "Partenaire/Liste tiquettes": "etiquettes_analytiques",
}

COLONNES_CHARGES = {
    # Export standard Odoo (Pièces comptables / Livre journal)
    "Date": "date_charge",
    "Société": "societe",
    "Numéro": "numero_piece",
    "Compte": "compte_comptable",
    "Partenaire": "partenaire",
    "Libellé": "libelle",
    "Débit": "debit_raw",
    "Crédit": "credit_raw",
    "Montant en devise": "montant_devise_raw",
    "Journal": "journal",
    "Liste Compte analytique de répartition": "analytique_raw",
    "Partenaire/Pays": "pays",
    # Alias format Grand Livre Analytique (noms de colonnes tronqués ou renommés)
    "Socit": "societe",
    "Libell": "libelle",
    "compte analytique ligne facture": "analytique_ligne",
    "compte analytique fiche client": "analytique_client",
}


# Colonnes analytiques pré-parsées (format Grand Livre Analytique Odoo)
# Présentes quand les niveaux A/B/C/D/E sont déjà séparés en colonnes distinctes
_COLS_ANALYTIQUES_PATRON: list[tuple[str, str]] = [
    ("A - ZONE",        "A"),
    ("B - PAYS",        "B"),
    ("C - TYPE CHARGE", "C"),
    ("D - TYPOLOGIE",   "D"),
    ("E - TYPOLOGIE 2", "E"),
]

# Préfixes numéros de pièce Odoo → nom de journal déduit
_PREFIXES_JOURNAL: dict[str, str] = {
    "BILL":   "Factures fournisseurs",
    "RFACTU": "Avoir fournisseurs",
    "FACT":   "Factures clients",
    "RVEN":   "Avoir clients",
    "OD":     "Opérations diverses",
    "STJ":    "Ajustements de stock",
    "INV":    "Inventaire",
    "MOVE":   "Mouvements",
}


def _deriver_journal_depuis_piece(num: str) -> str:
    """Déduit le journal depuis le préfixe du numéro de pièce (ex: BILL/2026/00042 → Factures fournisseurs)."""
    if not isinstance(num, str) or not num.strip():
        return ""
    prefix = num.split("/")[0].strip().upper()
    for key, journal in _PREFIXES_JOURNAL.items():
        if prefix == key or prefix.startswith(key):
            return journal
    if prefix.startswith("BNK"):
        return "Banque"
    return prefix


def _find_latest_csv(prefix: str) -> Path:
    """Trouve le fichier CSV le plus récent correspondant au préfixe."""
    files = sorted(DATA_DIR.glob(f"{prefix}*.csv"), reverse=True)
    if not files:
        raise FileNotFoundError(
            f"Aucun fichier CSV trouvé dans {DATA_DIR} avec le préfixe '{prefix}'.\n"
            f"Dépose ton export Odoo dans le dossier : {DATA_DIR}"
        )
    logger.info(f"Fichier utilisé : {files[0].name}")
    return files[0]


def _find_latest_charges_file() -> Path | None:
    """Trouve le fichier charges le plus récent (.xlsx prioritaire, puis .csv)."""
    xlsx_files = sorted(
        list(DATA_DIR.glob("*CHARGES*.xlsx"))    +
        list(DATA_DIR.glob("*charges*.xlsx"))     +
        list(DATA_DIR.glob("charges*.xlsx")),
        reverse=True,
    )
    if xlsx_files:
        logger.info(f"Fichier charges Excel trouvé : {xlsx_files[0].name}")
        return xlsx_files[0]

    csv_files = sorted(
        list(DATA_DIR.glob("*CHARGES*.csv"))      +
        list(DATA_DIR.glob("*charges*.csv"))       +
        list(DATA_DIR.glob("*COMPTABILITE*.csv"))  +
        list(DATA_DIR.glob("*comptabilite*.csv"))  +
        list(DATA_DIR.glob("*ANALYTIQUE*.csv"))    +
        list(DATA_DIR.glob("*analytique*.csv"))    +
        list(DATA_DIR.glob("*ANALYSE*.csv"))       +
        list(DATA_DIR.glob("*analyse*.csv")),
        reverse=True,
    )
    if csv_files:
        logger.info(f"Fichier charges CSV trouvé : {csv_files[0].name}")
        return csv_files[0]

    return None


def load_ventes(filepath: str = None) -> pd.DataFrame:
    """
    Charge l'export ventes Odoo.
    filepath : chemin exact (optionnel) — sinon prend le plus récent dans data_sources/
    """
    path = Path(filepath) if filepath else _find_latest_csv("ventes")
    logger.info(f"Chargement ventes : {path}")

    df = pd.read_csv(
        path,
        sep=None,
        engine="python",
        encoding=CSV_ENCODING,
        dtype=str,           # tout en str — la conversion se fait dans transform
       
    )

    # Renommer les colonnes connues
    df = df.rename(columns={k: v for k, v in COLONNES_VENTES.items() if k in df.columns})
    logger.info(f"Ventes chargées : {len(df)} lignes, {len(df.columns)} colonnes")
    return df


def load_charges(filepath: str = None) -> pd.DataFrame:
    """Charge l'export charges Odoo (.xlsx ou .csv)."""
    if filepath:
        path = Path(filepath)
    else:
        path = _find_latest_charges_file()
        if path is None:
            raise FileNotFoundError(
                f"Aucun fichier charges trouvé dans {DATA_DIR}.\n"
                f"Dépose ton export Odoo (charges.xlsx ou charges.csv) dans : {DATA_DIR}"
            )
    logger.info(f"Chargement charges : {path}")

    if path.suffix.lower() == ".xlsx":
        df = pd.read_excel(path, dtype=str)
    else:
        df = pd.read_csv(
            path, sep=None, engine="python", encoding=CSV_ENCODING, dtype=str
        )

    df = df.rename(columns={k: v for k, v in COLONNES_CHARGES.items() if k in df.columns})

    # ── Post-traitement format Grand Livre Analytique ─────────────────────────
    # 1. Reconstruction analytique_raw depuis colonnes A/B/C/D/E pré-parsées
    cols_pre_parsees = [col for col, _ in _COLS_ANALYTIQUES_PATRON if col in df.columns]
    if "analytique_raw" not in df.columns:
        if cols_pre_parsees:
            logger.info("Reconstruction analytique_raw depuis colonnes pré-parsées A/B/C/D/E")
            def _build_analytique(row: pd.Series) -> str:
                parties = []
                for col, prefixe in _COLS_ANALYTIQUES_PATRON:
                    if col in df.columns:
                        val = str(row.get(col, "")).strip()
                        if val and val.lower() not in ("nan", "none", ""):
                            parties.append(f"{prefixe} - {val}")
                return ", ".join(parties)
            df["analytique_raw"] = df.apply(_build_analytique, axis=1)
        else:
            df["analytique_raw"] = ""

    # 2. Fallback analytique_raw vide → compte analytique ligne facture
    if "analytique_ligne" in df.columns:
        df["analytique_raw"] = df["analytique_raw"].fillna("")
        mask_vide = df["analytique_raw"].str.strip() == ""
        if mask_vide.any():
            df.loc[mask_vide, "analytique_raw"] = df.loc[mask_vide, "analytique_ligne"].fillna("")

    # 3. Fallback analytique_raw encore vide → compte analytique fiche client
    if "analytique_client" in df.columns:
        mask_vide2 = df["analytique_raw"].str.strip() == ""
        if mask_vide2.any():
            df.loc[mask_vide2, "analytique_raw"] = df.loc[mask_vide2, "analytique_client"].fillna("")

    # 4. Dérivation du journal depuis le numéro de pièce si colonne absente
    if "journal" not in df.columns and "numero_piece" in df.columns:
        logger.info("Colonne 'Journal' absente — dérivation depuis le numéro de pièce")
        df["journal"] = df["numero_piece"].apply(_deriver_journal_depuis_piece)

    logger.info(f"Charges chargées : {len(df)} lignes")
    return df


# Mapping export Odoo "Produit (product.template)" → noms internes
COLONNES_CATALOGUE = {
    "Nom":                   "nom_produit",
    "Référence interne":     "code_produit",
    "Code-barres":           "ean",
    "Coût":                  "cout_produit",
    "Prix de vente":         "prix_vente",
    "Catégorie de produits": "categorie_produit",
}


def load_catalogue(filepath: str = None) -> pd.DataFrame:
    """
    Charge le catalogue produits Odoo (export product.template) — mode CSV.
    Conserve une ligne par produit nommé (l'export répète des lignes quasi vides
    pour les taxes multiples).
    """
    if filepath:
        path = Path(filepath)
    else:
        files = sorted(
            list(DATA_DIR.glob("*roduit*.csv")) +
            list(DATA_DIR.glob("*roduct*.csv")) +
            list(DATA_DIR.glob("*atalog*.csv")),
            reverse=True,
        )
        if not files:
            logger.info("Aucun export catalogue produits (product.template) dans data_sources/")
            return pd.DataFrame()
        path = files[0]

    logger.info(f"Chargement catalogue produits : {path}")
    df = pd.read_csv(path, sep=None, engine="python", encoding=CSV_ENCODING, dtype=str)
    df = df.rename(columns={k: v for k, v in COLONNES_CATALOGUE.items() if k in df.columns})

    # Garder seulement les lignes avec un nom de produit (élimine les lignes de taxes répétées)
    if "nom_produit" in df.columns:
        df = df[df["nom_produit"].fillna("").str.strip() != ""].copy()
    for c in ["code_produit", "ean", "categorie_produit", "cout_produit", "prix_vente", "statut"]:
        if c not in df.columns:
            df[c] = ""
    logger.info(f"Catalogue produits chargé : {len(df)} produits")
    return df


def load_referentiel(nom: str, filepath: str = None) -> pd.DataFrame:
    """
    Charge un fichier de référence manuel (objectifs, implantation, clients enrichis).
    nom : "objectifs" | "implantation" | "clients"
    """
    from config.settings import REF_DIR
    path = Path(filepath) if filepath else REF_DIR / f"{nom}.csv"

    if not path.exists():
        logger.warning(f"Référentiel '{nom}' introuvable : {path} — retourne DataFrame vide")
        return pd.DataFrame()

    df = pd.read_csv(path, sep=None, engine="python", encoding=CSV_ENCODING, dtype=str,
                     on_bad_lines="skip")   # ignore les lignes INSTRUCTIONS/commentaires
    # Exclure les lignes de métadonnées insérées pour guider la saisie
    if "commercial" in df.columns:
        df = df[~df["commercial"].str.upper().str.startswith("INSTRUCTIONS", na=False)]
    logger.info(f"Référentiel '{nom}' chargé : {len(df)} lignes")
    return df
