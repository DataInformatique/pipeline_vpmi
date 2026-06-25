# load/writer.py
# ─────────────────────────────────────────────────────────────
# Écriture des tables propres dans output_data/
# Power BI se connecte directement à ce dossier
# ─────────────────────────────────────────────────────────────

from datetime import datetime
from pathlib import Path

import pandas as pd

from config.settings import OUTPUT_FILES, OUTPUT_DIR
from config.utils import get_logger

logger = get_logger("load.writer")


def _nettoyer_texte(df: pd.DataFrame) -> pd.DataFrame:
    """Supprime les sauts de ligne dans les colonnes texte pour éviter de casser le CSV."""
    df = df.copy()
    for col in df.select_dtypes(include="object").columns:
        df[col] = (
            df[col].astype(str)
            .str.replace(r"[\r\n]+", " ", regex=True)
            .str.strip()
            .replace("nan", "")
        )
    return df


def save_table(df: pd.DataFrame, nom: str, avec_horodatage: bool = False) -> Path:
    """
    Sauvegarde une table propre en CSV UTF-8 pour Power BI.

    nom : clé dans OUTPUT_FILES (ex: "ventes", "clients", "produits")
    avec_horodatage : si True, garde aussi une copie horodatée dans archives/
    """
    if nom not in OUTPUT_FILES:
        raise ValueError(f"Nom '{nom}' inconnu. Clés valides : {list(OUTPUT_FILES.keys())}")

    df = _nettoyer_texte(df)
    chemin = OUTPUT_FILES[nom]
    try:
        df.to_csv(chemin, index=False, encoding="utf-8-sig", sep=";", date_format="%Y-%m-%d")
    except PermissionError:
        raise PermissionError(
            f"Impossible d'écrire '{chemin.name}' — le fichier est ouvert dans un autre programme "
            f"(Excel, Power BI, éditeur de code…). Ferme-le puis relance le pipeline."
        )
    logger.info(f"Sauvegardé : {chemin.name} ({len(df)} lignes)")

    if avec_horodatage:
        archive_dir = OUTPUT_DIR / "archives"
        archive_dir.mkdir(exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        archive_path = archive_dir / f"{nom}_{ts}.csv"
        df.to_csv(archive_path, index=False, encoding="utf-8-sig", sep=";", date_format="%Y-%m-%d")
        logger.info(f"Archive : {archive_path.name}")

    return chemin


def save_all(tables: dict[str, pd.DataFrame], avec_horodatage: bool = True) -> None:
    """
    Sauvegarde toutes les tables en une fois.
    tables : {"ventes": df_ventes, "clients": df_clients, ...}
    """
    logger.info(f"Sauvegarde de {len(tables)} tables...")
    erreurs = []
    for nom, df in tables.items():
        if df is not None and not df.empty:
            try:
                save_table(df, nom, avec_horodatage=avec_horodatage)
            except PermissionError as e:
                logger.error(str(e))
                erreurs.append(nom)
        else:
            logger.warning(f"Table '{nom}' vide ou None — ignorée")

    if erreurs:
        raise PermissionError(
            f"Tables non sauvegardées (fichiers verrouillés) : {erreurs}\n"
            f"Ferme ces fichiers dans Excel / Power BI / l'éditeur, puis relance le pipeline."
        )

    logger.info("Sauvegarde terminée")
    _ecrire_rapport_execution(tables)


def _ecrire_rapport_execution(tables: dict[str, pd.DataFrame]) -> None:
    """Écrit un fichier de contrôle lisible par Power BI ou Excel."""
    rapport = []
    for nom, df in tables.items():
        rapport.append({
            "table": nom,
            "nb_lignes": len(df) if df is not None else 0,
            "nb_colonnes": len(df.columns) if df is not None else 0,
            "derniere_maj": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "statut": "OK" if (df is not None and not df.empty) else "VIDE",
        })

    df_rapport = pd.DataFrame(rapport)
    chemin = OUTPUT_DIR / "_rapport_pipeline.csv"
    df_rapport.to_csv(chemin, index=False, encoding="utf-8-sig", sep=";")
    logger.info(f"Rapport pipeline : {chemin}")
