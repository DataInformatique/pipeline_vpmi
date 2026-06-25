# run_pipeline.py
# ─────────────────────────────────────────────────────────────
# Point d'entrée unique du pipeline VPMI DROM
# Lance : python run_pipeline.py
#
# Sources de données :
#   API Odoo  — automatique si .env est configuré (recommandé)
#   CSV local — fallback si API indisponible, ou avec --source csv
#
# Options :
#   --source auto    (défaut) API si configurée, sinon CSV
#   --source api     force l'API Odoo
#   --source csv     force les fichiers locaux dans data_sources/
#   --no-archive     désactive la copie horodatée des outputs
# ─────────────────────────────────────────────────────────────

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import odoo_est_configure, DATA_DIR, REF_DIR
from config.utils import get_logger
from extract.csv_loader import load_ventes, load_charges, load_referentiel, load_catalogue
from transform.ventes import transform_ventes
from transform.dimensions import (
    build_d_client, build_d_produit, build_d_laboratoire, build_d_date,
    build_d_geographie, build_d_delegue,
)
from transform.charges import transform_charges
from transform.objectifs import transform_objectifs_excel
from load.writer import save_all

import pandas as pd

logger = get_logger("pipeline")


def _source_effective(source_arg: str) -> str:
    if source_arg == "api":
        return "api"
    if source_arg == "csv":
        return "csv"
    if odoo_est_configure():
        logger.info("API Odoo configurée — extraction automatique activée")
        return "api"
    logger.info("API Odoo non configurée — mode CSV (dépôt manuel dans data_sources/)")
    return "csv"


def _extraire_via_api() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from extract.odoo_extractor import OdooExtractor
    extractor   = OdooExtractor()
    df_ventes   = extractor.get_invoice_lines_as_df()
    df_charges  = extractor.get_charges_as_df()
    try:
        df_catalogue = extractor.get_catalogue_produits_as_df()
    except Exception as e:
        logger.warning(f"Catalogue produits non extrait via API : {e}")
        df_catalogue = pd.DataFrame()
    return df_ventes, df_charges, df_catalogue


def _extraire_via_csv() -> tuple[pd.DataFrame, pd.DataFrame | None]:
    logger.info("Chargement fichiers CSV depuis data_sources/...")

    ventes_files = (
        list(DATA_DIR.glob("*PRODUIST*.csv")) +
        list(DATA_DIR.glob("*ventes*.csv"))   +
        list(DATA_DIR.glob("*VENTES*.csv"))
    )
    charges_files = (
        list(DATA_DIR.glob("*CHARGES*.xlsx"))       +
        list(DATA_DIR.glob("*charges*.xlsx"))        +
        list(DATA_DIR.glob("*CHARGES*.csv"))         +
        list(DATA_DIR.glob("*charges*.csv"))         +
        list(DATA_DIR.glob("*COMPTABILITE*.csv"))    +
        list(DATA_DIR.glob("*comptabilite*.csv"))    +
        list(DATA_DIR.glob("*ANALYTIQUE*.csv"))      +
        list(DATA_DIR.glob("*analytique*.csv"))      +
        list(DATA_DIR.glob("*ANALYSE*.csv"))         +
        list(DATA_DIR.glob("*analyse*.csv"))
    )

    if not ventes_files:
        logger.error(f"Aucun fichier ventes trouvé dans {DATA_DIR}")
        logger.error("Renomme ton export Odoo en 'ventes_YYYYMMDD.csv' et dépose-le dans data_sources/")
        sys.exit(1)

    df_ventes  = load_ventes(str(sorted(ventes_files)[-1]))
    df_charges = load_charges(str(sorted(charges_files)[-1])) if charges_files else None

    if not charges_files:
        logger.warning("Aucun fichier charges trouvé — F_Charges sera vide")

    return df_ventes, df_charges


def run(source: str = "auto", avec_archive: bool = True):
    debut = datetime.now()
    logger.info(f"{'='*60}")
    logger.info(f"PIPELINE VPMI DROM — démarrage {debut.strftime('%Y-%m-%d %H:%M')}")
    logger.info(f"{'='*60}")

    toutes_anomalies = []

    # ── EXTRACTION ────────────────────────────────────────────
    source_reelle = _source_effective(source)
    logger.info(f"Source : {source_reelle.upper()}")

    df_catalogue_raw = pd.DataFrame()
    if source_reelle == "api":
        try:
            df_ventes_raw, df_charges_raw, df_catalogue_raw = _extraire_via_api()
        except Exception as e:
            logger.error(f"API Odoo échouée : {e}")
            logger.warning("Bascule automatique vers les fichiers CSV...")
            df_ventes_raw, df_charges_raw = _extraire_via_csv()
        # Fallback charges : si l'API n'a rien retourné, on charge le fichier local
        if df_charges_raw is None or df_charges_raw.empty:
            from extract.csv_loader import _find_latest_charges_file
            charges_local = _find_latest_charges_file()
            if charges_local:
                logger.info(f"Charges API vides → chargement fichier local : {charges_local.name}")
                df_charges_raw = load_charges(str(charges_local))
    else:
        df_ventes_raw, df_charges_raw = _extraire_via_csv()

    # Catalogue produits : fallback CSV si l'API n'a rien retourné
    if df_catalogue_raw is None or df_catalogue_raw.empty:
        df_catalogue_raw = load_catalogue()

    # ── RÉFÉRENTIELS (SharePoint synchronisé ou dossier local) ─
    logger.info(f"Référentiels depuis : {REF_DIR}")
    df_ref_clients      = load_referentiel("clients")
    df_ref_implantation = load_referentiel("implantation")

    # Objectifs : fichier Excel du DG (détection automatique)
    import glob as _glob
    fichiers_obj_xlsx = sorted(_glob.glob(str(REF_DIR / "OBJECTIFS*.xlsx")), reverse=True)
    if fichiers_obj_xlsx:
        logger.info(f"Fichier objectifs Excel : {Path(fichiers_obj_xlsx[0]).name}")
        df_ref_objectifs, df_labo_territoires, df_groupements = \
            transform_objectifs_excel(fichiers_obj_xlsx[0])
    else:
        logger.warning("Aucun fichier OBJECTIFS*.xlsx trouvé — chargement CSV de secours")
        df_ref_objectifs    = load_referentiel("objectifs")
        df_labo_territoires = pd.DataFrame()
        df_groupements      = pd.DataFrame()

    # ── TRANSFORMATION ────────────────────────────────────────
    logger.info("Transformation F_Ventes...")
    df_ventes, anomalies_ventes = transform_ventes(df_ventes_raw)
    toutes_anomalies.append(anomalies_ventes)

    logger.info("Construction des dimensions...")
    df_clients  = build_d_client(df_ventes, df_ref_clients, df_ref_implantation)
    df_produits = build_d_produit(df_ventes, df_catalogue_raw)
    df_labos    = build_d_laboratoire(df_ventes)
    df_date     = build_d_date(date_min="2023-01-01", date_max="2027-12-31")

    df_charges, anomalies_charges = pd.DataFrame(), pd.DataFrame()
    if df_charges_raw is not None and not df_charges_raw.empty:
        logger.info("Transformation F_Charges...")
        df_charges, anomalies_charges = transform_charges(df_charges_raw)
        toutes_anomalies.append(anomalies_charges)

    # Dimensions transverses pour Power BI (géographie + délégués/RLS)
    df_geographie = build_d_geographie(df_ventes, df_charges)
    df_delegue    = build_d_delegue(df_ref_objectifs)

    df_anomalies = pd.concat([a for a in toutes_anomalies if not a.empty], ignore_index=True)
    if not df_anomalies.empty:
        df_anomalies["date_detection"] = datetime.now().date().isoformat()
        logger.warning(f"TOTAL ANOMALIES : {len(df_anomalies)} — voir Journal_Anomalies.csv")

    # ── CHARGEMENT ────────────────────────────────────────────
    logger.info("Sauvegarde des tables pour Power BI...")
    save_all(
        tables={
            "ventes":           df_ventes,
            "clients":          df_clients,
            "produits":         df_produits,
            "charges":          df_charges            if not df_charges.empty            else None,
            "objectifs":        df_ref_objectifs      if not df_ref_objectifs.empty      else None,
            "implantation":     df_ref_implantation   if not df_ref_implantation.empty   else None,
            "labo_territoires": df_labo_territoires   if not df_labo_territoires.empty   else None,
            "groupements":      df_groupements        if not df_groupements.empty        else None,
            "date":             df_date,
            "geographie":       df_geographie,
            "delegue":          df_delegue,
            "anomalies":        df_anomalies          if not df_anomalies.empty          else None,
        },
        avec_horodatage=avec_archive,
    )

    # ── RÉSUMÉ ────────────────────────────────────────────────
    duree = (datetime.now() - debut).total_seconds()
    logger.info(f"{'='*60}")
    logger.info(f"PIPELINE TERMINÉ en {duree:.1f}s  |  Source : {source_reelle.upper()}")
    logger.info(f"  F_Ventes     : {len(df_ventes):>7} lignes")
    logger.info(f"  D_Client     : {len(df_clients):>7} clients")
    logger.info(f"  D_Produit    : {len(df_produits):>7} produits")
    logger.info(f"  D_Labo       : {len(df_labos):>7} laboratoires")
    logger.info(f"  F_Charges    : {len(df_charges):>7} lignes")
    logger.info(f"  Anomalies    : {len(df_anomalies):>7} entrées")
    logger.info(f"  Tables dans  : output_data/")
    logger.info(f"{'='*60}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline VPMI DROM")
    parser.add_argument(
        "--source",
        choices=["auto", "csv", "api"],
        default="auto",
        help="Source des données (défaut: auto)"
    )
    parser.add_argument(
        "--no-archive",
        action="store_true",
        default=False,
        help="Désactive la copie horodatée dans archives/"
    )
    args = parser.parse_args()
    run(source=args.source, avec_archive=not args.no_archive)
