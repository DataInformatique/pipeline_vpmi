# transform/objectifs.py
# ─────────────────────────────────────────────────────────────
# Transformation du fichier Excel objectifs VPMI DROM
# Feuille PREV 26       → F_Objectifs (CA mensuel par territoire/labo)
# Feuille ORG TERRIT.   → D_Labo_Territoires (présence labos) + D_Groupements
# ─────────────────────────────────────────────────────────────

import pandas as pd
from pathlib import Path
from config.utils import get_logger

logger = get_logger("transform.objectifs")

MOIS_NUM = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3,
    "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "août": 8, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}

MOIS_TRIMESTRE = {
    1: "T1", 2: "T1", 3: "T1",
    4: "T2", 5: "T2", 6: "T2",
    7: "T3", 8: "T3", 9: "T3",
    10: "T4", 11: "T4", 12: "T4",
}

TERRITOIRE_NORM = {
    "GUADELOUPE":  "Guadeloupe",
    "MARTINIQUE":  "Martinique",
    "GUYANE":      "Guyane française",
}


def _trouver_ligne_header(df_raw: pd.DataFrame, mot_cle: str) -> int | None:
    """Cherche la première ligne qui contient mot_cle dans n'importe quelle colonne."""
    for i in range(len(df_raw)):
        for j in range(len(df_raw.columns)):
            val = str(df_raw.iloc[i, j]).strip().upper()
            if val == mot_cle.upper():
                return i
    return None


def transform_objectifs_excel(filepath) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Lit le fichier Excel objectifs et retourne 3 DataFrames :
        df_objectifs     : F_Objectifs — CA mensuel par territoire/labo
        df_labo_terr     : présence OUI/NON des labos par territoire
        df_groupements   : groupements avec territoire et tarifs
    """
    path = Path(filepath)
    if not path.exists():
        logger.warning(f"Fichier objectifs introuvable : {path}")
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    xl = pd.ExcelFile(path)
    logger.info(f"Feuilles détectées : {xl.sheet_names}")

    df_objectifs   = _parse_prev26(xl)
    df_labo_terr, df_groupements = _parse_organisation(xl)

    return df_objectifs, df_labo_terr, df_groupements


def _parse_prev26(xl: pd.ExcelFile) -> pd.DataFrame:
    """Feuille PREV 26 → F_Objectifs propre."""
    sheet = "PREV 26"
    df_raw = xl.parse(sheet, header=None)

    # ── 1. Extraire les délégués depuis le tableau latéral ────
    delegues = {}
    for i in range(min(10, len(df_raw))):
        if df_raw.shape[1] <= 7:
            break
        terr_val = df_raw.iloc[i, 6]
        name_val = df_raw.iloc[i, 7]
        if pd.notna(terr_val) and pd.notna(name_val):
            terr = str(terr_val).strip().lower()
            name = str(name_val).strip()
            if terr in ("guadeloupe", "martinique", "guyane") and name.lower() not in ("nan", ""):
                delegues[terr] = name

    logger.info(f"Délégués extraits : {delegues}")

    # ── 2. Trouver la ligne d'en-tête ─────────────────────────
    header_row = _trouver_ligne_header(df_raw, "TERRITOIRE")
    if header_row is None:
        logger.error("Colonne TERRITOIRE introuvable dans PREV 26")
        return pd.DataFrame()

    # ── 3. Parser depuis la bonne ligne ───────────────────────
    df = xl.parse(sheet, header=header_row, usecols=[0, 1, 2, 3, 4])
    df.columns = ["territoire", "laboratoire", "periode", "ca_objectif", "objectif_qualitatif"]

    # ── 4. Nettoyer ───────────────────────────────────────────
    df = df.dropna(subset=["territoire", "laboratoire", "periode"])
    df["territoire_upper"] = df["territoire"].astype(str).str.strip().str.upper()
    df = df[df["territoire_upper"].isin(TERRITOIRE_NORM)]
    df["territoire"] = df["territoire_upper"].map(TERRITOIRE_NORM)
    df["laboratoire"] = df["laboratoire"].astype(str).str.strip().str.upper()

    # ── 5. Mois, trimestre, année ─────────────────────────────
    df["periode_norm"] = df["periode"].astype(str).str.strip().str.lower()
    df["mois"]      = df["periode_norm"].map(MOIS_NUM).fillna(0).astype(int)
    df["trimestre"] = df["mois"].map(lambda m: MOIS_TRIMESTRE.get(m, "Annuel"))
    df["annee"]     = 2026

    # ── 6. Montants et objectif qualitatif ────────────────────
    df["ca_objectif"]          = pd.to_numeric(df["ca_objectif"], errors="coerce").fillna(0)
    df["objectif_qualitatif"]  = df["objectif_qualitatif"].fillna("").astype(str).str.strip()

    # ── 7. Délégué par territoire ─────────────────────────────
    delegu_map = {
        "Guadeloupe":      delegues.get("guadeloupe", ""),
        "Martinique":      delegues.get("martinique", ""),
        "Guyane française": delegues.get("guyane", ""),
    }
    df["delegue"] = df["territoire"].map(delegu_map)

    df_clean = df[[
        "annee", "territoire", "laboratoire", "mois", "trimestre",
        "ca_objectif", "objectif_qualitatif", "delegue",
    ]].copy()

    logger.info(f"F_Objectifs : {len(df_clean)} lignes "
                f"({df_clean['territoire'].nunique()} territoires, "
                f"{df_clean['laboratoire'].nunique()} labos)")
    return df_clean


def _parse_organisation(xl: pd.ExcelFile) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Feuille ORGANISATION TERRITOIRES → D_Labo_Territoires + D_Groupements."""
    sheet = "ORGANISATION TERRITOIRES"
    df_raw = xl.parse(sheet, header=None)

    # ── Partie 1 : Labos par territoire ───────────────────────
    labo_header = _trouver_ligne_header(df_raw, "LABORATOIRE")
    df_labo = pd.DataFrame()
    if labo_header is not None:
        df_l = xl.parse(sheet, header=labo_header)
        # Garder colonnes utiles et lignes non vides
        cols_labo = [c for c in df_l.columns if str(c).strip().upper()
                     in ("LABORATOIRE", "GUADELOUPE", "MARTINIQUE", "GUYANE")]
        if cols_labo:
            df_labo = df_l[cols_labo].dropna(subset=[cols_labo[0]])
            df_labo = df_labo[df_labo[cols_labo[0]].astype(str).str.strip() != ""]
            df_labo.columns = [str(c).strip().upper() for c in df_labo.columns]
            df_labo = df_labo.rename(columns={"LABORATOIRE": "laboratoire"})
            df_labo["laboratoire"] = df_labo["laboratoire"].astype(str).str.strip().str.upper()
            # Garder uniquement les lignes où GUADELOUPE vaut OUI ou NON
            if "GUADELOUPE" in df_labo.columns:
                df_labo = df_labo[df_labo["GUADELOUPE"].astype(str).str.strip().str.upper().isin(["OUI", "NON"])]
            logger.info(f"D_Labo_Territoires : {len(df_labo)} labos")

    # ── Partie 2 : Groupements avec tarifs ────────────────────
    grp_header = _trouver_ligne_header(df_raw, "GROUPEMENT")
    # Parfois "GROUPEMENT " avec espace — chercher aussi
    if grp_header is None:
        grp_header = _trouver_ligne_header(df_raw, "GROUPEMENT ")
    df_grp = pd.DataFrame()
    if grp_header is not None:
        df_g = xl.parse(sheet, header=grp_header)
        df_g.columns = [str(c).strip().upper() for c in df_g.columns]
        # Renommer colonnes
        rename_map = {}
        for c in df_g.columns:
            cu = c.strip().upper()
            if "GROUPEMENT" in cu:   rename_map[c] = "groupement"
            elif "TERRITOIRES" in cu or "TERRITOIRE" in cu: rename_map[c] = "territoire"
            elif "LOCAL" in cu:      rename_map[c] = "tarif_local"
            elif "FCA" in cu:        rename_map[c] = "tarif_fca"
        df_g = df_g.rename(columns=rename_map)
        if "groupement" in df_g.columns:
            df_grp = df_g[["groupement", "territoire", "tarif_local", "tarif_fca"]].dropna(
                subset=["groupement"]
            )
            df_grp = df_grp[df_grp["groupement"].astype(str).str.strip().str.upper()
                            != "NAN"]
            df_grp["groupement"] = df_grp["groupement"].astype(str).str.strip().str.upper()
            logger.info(f"D_Groupements : {len(df_grp)} groupements")

    return df_labo, df_grp
