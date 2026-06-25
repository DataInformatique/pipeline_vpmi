# tests/test_coherence.py
# ─────────────────────────────────────────────────────────────
# Tests de cohérence à lancer après chaque pipeline
# Lance : python tests/test_coherence.py
# ─────────────────────────────────────────────────────────────

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
from config.settings import OUTPUT_FILES
from config.utils import get_logger

logger = get_logger("tests.coherence")

RESULTATS = []


def _check(nom: str, condition: bool, message: str, valeur=None):
    statut = "OK" if condition else "ECHEC"
    RESULTATS.append({"test": nom, "statut": statut, "detail": message, "valeur": valeur})
    symbole = "✓" if condition else "✗"
    logger.info(f"  [{symbole}] {nom} : {message}" + (f" ({valeur})" if valeur is not None else ""))


def test_ventes():
    logger.info("--- Tests F_Ventes ---")
    path = OUTPUT_FILES["ventes"]
    if not path.exists():
        _check("fichier_ventes", False, "F_Ventes.csv introuvable")
        return

    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")

    _check("ventes_non_vide", len(df) > 0, f"{len(df)} lignes", len(df))
    _check("ca_net_positif", (df["ca_net"] >= 0).mean() > 0.9,
           f"{(df['ca_net'] < 0).sum()} lignes avec ca_net négatif")
    _check("territoire_present", df["territoire"].notna().all(),
           f"{df['territoire'].isna().sum()} lignes sans territoire")
    _check("date_valide", df["date_facturation"].notna().all(),
           f"{df['date_facturation'].isna().sum()} dates invalides")
    _check("labo_present", (df["laboratoire"] != "Non rattaché").mean() > 0.7,
           f"{(df['laboratoire'] == 'Non rattaché').sum()} produits sans labo")

    territories = df["territoire"].unique()
    expected = {"Guadeloupe", "Martinique", "Guyane française"}
    trouvés = expected.intersection(set(territories))
    _check("trois_territoires", len(trouvés) == 3, f"Territoires présents : {list(trouvés)}")


def test_clients():
    logger.info("--- Tests D_Client ---")
    path = OUTPUT_FILES["clients"]
    if not path.exists():
        _check("fichier_clients", False, "D_Client.csv introuvable")
        return

    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")

    _check("clients_non_vide", len(df) > 0, f"{len(df)} clients", len(df))
    _check("id_unique", df["id_client"].nunique() == len(df),
           f"{len(df) - df['id_client'].nunique()} doublons d'ID")
    _check("statut_present", df["statut_client"].notna().all(),
           f"{df['statut_client'].isna().sum()} clients sans statut")
    _check("territoire_present", df["territoire"].notna().all(),
           f"{df['territoire'].isna().sum()} clients sans territoire")


def test_produits():
    logger.info("--- Tests D_Produit ---")
    path = OUTPUT_FILES["produits"]
    if not path.exists():
        _check("fichier_produits", False, "D_Produit.csv introuvable")
        return

    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")

    _check("produits_non_vide", len(df) > 0, f"{len(df)} produits", len(df))
    sans_labo = df["sans_laboratoire"].sum() if "sans_laboratoire" in df.columns else 0
    _check("produits_avec_labo", sans_labo == 0,
           f"{sans_labo} produits sans laboratoire", sans_labo)


def test_anomalies():
    logger.info("--- Tests Journal Anomalies ---")
    path = OUTPUT_FILES["anomalies"]
    if not path.exists():
        _check("journal_anomalies", True, "Pas d'anomalies détectées")
        return

    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")
    nb_hautes = len(df[df["criticite"] == "HAUTE"]) if "criticite" in df.columns else 0
    _check("anomalies_critiques", nb_hautes == 0,
           f"{nb_hautes} anomalies de criticité HAUTE", nb_hautes)


def run_all_tests():
    logger.info("=" * 50)
    logger.info("CONTRÔLE QUALITÉ PIPELINE VPMI DROM")
    logger.info("=" * 50)

    test_ventes()
    test_clients()
    test_produits()
    test_anomalies()

    nb_ok = sum(1 for r in RESULTATS if r["statut"] == "OK")
    nb_echec = sum(1 for r in RESULTATS if r["statut"] == "ECHEC")

    logger.info("=" * 50)
    logger.info(f"RÉSULTATS : {nb_ok} OK / {nb_echec} ÉCHEC(S)")

    if nb_echec > 0:
        logger.warning("Des tests ont échoué — vérifier les données avant publication Power BI")
        return False
    else:
        logger.info("Tous les tests passent — données prêtes pour Power BI")
        return True


if __name__ == "__main__":
    ok = run_all_tests()
    sys.exit(0 if ok else 1)
