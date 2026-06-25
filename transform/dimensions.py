# transform/dimensions.py
# ─────────────────────────────────────────────────────────────
# Construction des tables de dimensions à partir de F_Ventes
# D_Client, D_Produit, D_Laboratoire
# ─────────────────────────────────────────────────────────────

from datetime import datetime, timedelta

import pandas as pd

from config.settings import CLIENT_ACTIF_JOURS, CLIENT_DORMANT_JOURS
from config.utils import get_logger, parse_categorie_produit

logger = get_logger("transform.dimensions")


def build_d_client(
    df_ventes: pd.DataFrame,
    df_ref_clients: pd.DataFrame = None,
    df_ref_implantation: pd.DataFrame = None,
) -> pd.DataFrame:
    """
    Construit D_Client depuis F_Ventes + référentiel manuel optionnel.

    df_ref_clients : fichier Excel/CSV rempli manuellement avec
                     potentiel, commercial affecté, statut DN cible, etc.
    df_ref_implantation : plan d'implantation cible (pharmacie × produit).
                     Sert à marquer dn_cible="oui" uniquement pour les
                     pharmacies présentes dans ce plan (univers cible DROM).
    """
    logger.info("Construction D_Client...")

    # Agrégation depuis les ventes
    today = datetime.today()

    # ref_partenaire manquante → fallback sur le nom du partenaire (slugifié)
    df_ventes = df_ventes.copy()
    mask_sans_ref = df_ventes["ref_partenaire"].isna() | (df_ventes["ref_partenaire"] == "")
    df_ventes.loc[mask_sans_ref, "ref_partenaire"] = (
        "SANS_REF_" + df_ventes.loc[mask_sans_ref, "partenaire"]
        .str.upper().str.replace(r"[^A-Z0-9]", "_", regex=True)
    )

    agg = (
        df_ventes[df_ventes["ca_net"] > 0]
        .groupby("ref_partenaire")          # ← clé unique = ref_partenaire seule
        .agg(
            partenaire=("partenaire", "first"),   # nom le plus fréquent
            territoire=("territoire", "first"),
            pays=("pays", "first"),
            groupement=("groupement", "first"),
            potentiel=("potentiel", "first"),
            zone=("zone", "first"),
            nb_factures=("numero_facture", "nunique"),
            ca_total=("ca_net", "sum"),
            date_premiere_commande=("date_facturation", "min"),
            date_derniere_commande=("date_facturation", "max"),
        )
        .reset_index()
    )

    agg["date_derniere_commande"] = pd.to_datetime(agg["date_derniere_commande"])
    agg["date_premiere_commande"] = pd.to_datetime(agg["date_premiere_commande"])

    # Statut client calculé
    agg["jours_sans_commande"] = (today - agg["date_derniere_commande"]).dt.days

    agg["statut_client"] = agg["jours_sans_commande"].apply(
        lambda j: _calculer_statut(j)
    )

    # dn_cible : "oui" seulement si la pharmacie figure dans le plan d'implantation
    # (univers cible DROM = 179 pharmacies). Sinon "non". Si pas de plan → fallback "oui".
    refs_cibles = set()
    if df_ref_implantation is not None and not df_ref_implantation.empty:
        # Trouve la colonne ref_partenaire (robuste au BOM/espaces éventuels)
        # Normalisation insensible au BOM / caractères non-ASCII éventuels en tête de colonne
        def _norm(col):
            return str(col).encode("ascii", "ignore").decode("ascii").strip()
        col_ref = next(
            (c for c in df_ref_implantation.columns if _norm(c) == "ref_partenaire"),
            None,
        )
        if col_ref is not None:
            refs_cibles = set(
                df_ref_implantation[col_ref].dropna().astype(str).str.strip()
            )
    if refs_cibles:
        agg["dn_cible"] = agg["ref_partenaire"].isin(refs_cibles).map({True: "oui", False: "non"})
        logger.info(f"dn_cible : {len(refs_cibles)} pharmacies cibles (plan d'implantation)")
    else:
        agg["dn_cible"] = "oui"  # pas de plan d'implantation → tout le monde cible (fallback)

    # Enrichissement depuis référentiel manuel si fourni
    if df_ref_clients is not None and not df_ref_clients.empty:
        logger.info("Enrichissement depuis référentiel clients manuel...")
        cols_ref = [c for c in ["ref_partenaire", "potentiel", "commercial", "dn_cible", "statut_client"]
                    if c in df_ref_clients.columns]
        if "ref_partenaire" in cols_ref:
            agg = agg.merge(
                df_ref_clients[cols_ref],
                on="ref_partenaire",
                how="left",
                suffixes=("", "_ref")
            )
            # Priorité au référentiel pour les colonnes en conflit
            for col in ["potentiel", "dn_cible", "statut_client"]:
                col_ref = f"{col}_ref"
                if col_ref in agg.columns:
                    agg[col] = agg[col_ref].fillna(agg[col])
                    agg.drop(columns=[col_ref], inplace=True)

    # Panier moyen et durée relation
    agg["panier_moyen"]       = (agg["ca_total"] / agg["nb_factures"]).round(2)
    agg["mois_sans_commande"] = (agg["jours_sans_commande"] / 30).apply(lambda x: max(0, round(x)))

    # ── Segmentation RFM ─────────────────────────────────────────
    # Récence (R) : score 0-3 selon jours depuis dernière commande
    def _score_r(j):
        if j <= 30:   return 3
        if j <= 90:   return 2
        if j <= 180:  return 1
        return 0

    # Fréquence (F) : score 0-3 selon nombre de factures
    def _score_f(n):
        if n >= 12:  return 3
        if n >= 6:   return 2
        if n >= 2:   return 1
        return 0

    # Montant (M) : score 0-3 par quartile de CA
    ca_q = agg["ca_total"].quantile([0.25, 0.50, 0.75])
    def _score_m(ca):
        if ca >= ca_q[0.75]: return 3
        if ca >= ca_q[0.50]: return 2
        if ca >= ca_q[0.25]: return 1
        return 0

    agg["score_r"]   = agg["jours_sans_commande"].apply(_score_r)
    agg["score_f"]   = agg["nb_factures"].apply(_score_f)
    agg["score_m"]   = agg["ca_total"].apply(_score_m)
    agg["score_rfm"] = agg["score_r"] + agg["score_f"] + agg["score_m"]

    def _segment_rfm(score):
        if score >= 8: return "VIP"
        if score >= 6: return "Or"
        if score >= 4: return "Argent"
        if score >= 2: return "Bronze"
        return "Inactif"

    agg["segment_rfm"] = agg["score_rfm"].apply(_segment_rfm)

    # ── Classe Pareto A/B/C/D ────────────────────────────────────
    # A = 80% du CA cumulé, B = 80-95%, C = 95-99%, D = 99-100%
    agg_sorted   = agg.sort_values("ca_total", ascending=False)
    ca_cum_pct   = agg_sorted["ca_total"].cumsum() / agg_sorted["ca_total"].sum()
    agg_sorted["classe_ca"] = pd.cut(
        ca_cum_pct,
        bins=[-0.001, 0.80, 0.95, 0.99, 1.001],
        labels=["A", "B", "C", "D"]
    )
    agg = agg.merge(agg_sorted[["ref_partenaire", "classe_ca"]], on="ref_partenaire", how="left")

    df_client = agg[[
        "ref_partenaire",
        "partenaire",
        "territoire",
        "pays",
        "zone",
        "groupement",
        "potentiel",
        "statut_client",
        "dn_cible",
        "segment_rfm",
        "score_rfm",
        "classe_ca",
        "nb_factures",
        "ca_total",
        "panier_moyen",
        "mois_sans_commande",
        "jours_sans_commande",
        "date_premiere_commande",
        "date_derniere_commande",
    ]].copy()

    df_client = df_client.rename(columns={"ref_partenaire": "id_client", "partenaire": "nom_pharmacie"})

    # Log distribution
    dist = df_client["segment_rfm"].value_counts().to_dict()
    pareto = df_client["classe_ca"].value_counts().sort_index().to_dict()
    logger.info(f"D_Client : {len(df_client)} clients — RFM {dist} — Pareto {pareto}")
    return df_client


def build_d_produit(df_ventes: pd.DataFrame, df_catalogue: pd.DataFrame = None) -> pd.DataFrame:
    """
    Construit D_Produit.

    Si df_catalogue est fourni (catalogue Odoo complet), D_Produit couvre TOUS
    les produits vendables — y compris les non vendus — ce qui permet les
    indicateurs « produits non vendus » et « total catalogue » dans Power BI.
    Sinon, fallback : D_Produit est construit depuis les seuls produits vendus.
    """
    logger.info("Construction D_Produit...")

    if df_catalogue is not None and not df_catalogue.empty:
        cat = df_catalogue.copy()
        cat["code_produit"] = cat["code_produit"].fillna("").astype(str).str.strip()
        cat = cat[cat["code_produit"] != ""].drop_duplicates(subset=["code_produit"], keep="first")

        # Laboratoire / gamme depuis la catégorie produit (Distribution / LABO / GAMME)
        parsed = cat["categorie_produit"].apply(parse_categorie_produit)
        df_cats = pd.DataFrame(list(parsed))
        cat = pd.concat([cat.reset_index(drop=True), df_cats.reset_index(drop=True)], axis=1)
        cat["laboratoire"] = cat["laboratoire"].fillna("Non rattaché").replace("", "Non rattaché")
        cat["gamme"]       = cat["gamme"].fillna("Non rattaché").replace("", "Non rattaché")

        # Flag « vendu » : le produit a-t-il généré du CA sur la période chargée ?
        codes_vendus = set(
            df_ventes.loc[df_ventes["ca_net"] > 0, "code_produit"].dropna().astype(str)
        )
        cat["vendu"] = cat["code_produit"].isin(codes_vendus)

        cols = ["code_produit", "nom_produit", "ean", "laboratoire", "gamme",
                "cout_produit", "prix_vente", "statut", "vendu"]
        df_prod = cat[[c for c in cols if c in cat.columns]].copy()

        # Intégrité : ajouter les produits VENDUS absents du catalogue actif
        # (produits archivés/supprimés dans Odoo mais présents dans l'historique
        # de ventes) — sinon leurs ventes deviennent orphelines dans les visuels.
        codes_catalogue = set(df_prod["code_produit"])
        vendus_hors_cat = (
            df_ventes[df_ventes["code_produit"].astype(str).isin(codes_vendus - codes_catalogue)]
            .sort_values("date_facturation", ascending=False)
            .drop_duplicates(subset=["code_produit"], keep="first")
            [["code_produit", "nom_produit", "ean", "laboratoire", "gamme", "cout_produit"]]
            .copy()
        )
        if len(vendus_hors_cat) > 0:
            vendus_hors_cat["prix_vente"] = 0
            vendus_hors_cat["statut"]     = "Hors catalogue"
            vendus_hors_cat["vendu"]      = True
            df_prod = pd.concat([df_prod, vendus_hors_cat], ignore_index=True)
            logger.info(f"{len(vendus_hors_cat)} produits vendus hors catalogue actif réintégrés (statut Hors catalogue)")

        logger.info(
            f"D_Produit (catalogue complet) : {len(df_prod)} produits | "
            f"{int(df_prod['vendu'].sum())} vendus / {int((~df_prod['vendu']).sum())} non vendus"
        )
    else:
        df_prod = (
            df_ventes[df_ventes["nom_produit"].notna()
                      & df_ventes["code_produit"].notna()
                      & (df_ventes["code_produit"].astype(str).str.strip() != "")]
            .sort_values("date_facturation", ascending=False)
            .drop_duplicates(subset=["code_produit"], keep="first")
            [["code_produit", "nom_produit", "ean", "laboratoire", "gamme", "cout_produit"]]
            .copy()
        )
        df_prod["vendu"] = True
        logger.info(f"D_Produit (depuis ventes) : {len(df_prod)} produits vendus")

    # Flag si produit sans laboratoire
    df_prod["sans_laboratoire"] = df_prod["laboratoire"].isin(["Non rattaché", None, ""])
    nb_sans_labo = df_prod["sans_laboratoire"].sum()
    if nb_sans_labo > 0:
        logger.warning(f"{nb_sans_labo} produits sans laboratoire rattaché")

    return df_prod


def build_d_laboratoire(df_ventes: pd.DataFrame) -> pd.DataFrame:
    """Construit D_Laboratoire depuis F_Ventes."""
    logger.info("Construction D_Laboratoire...")

    df_labo = (
        df_ventes[df_ventes["laboratoire"] != "Non rattaché"]
        .groupby("laboratoire")
        .agg(
            nb_produits=("code_produit", "nunique"),
            ca_total=("ca_net", "sum"),
            nb_clients=("ref_partenaire", "nunique"),
        )
        .reset_index()
    )

    df_labo["statut"] = "Actif"
    df_labo["priorite_commerciale"] = "À qualifier"

    logger.info(f"D_Laboratoire : {len(df_labo)} laboratoires")
    return df_labo


def build_d_date(date_min: str = "2023-01-01", date_max: str = None) -> pd.DataFrame:
    """
    Génère la table calendrier complète.
    Toujours générer en DAX dans Power BI si possible —
    ce fichier sert de fallback ou de documentation.
    """
    if date_max is None:
        date_max = (datetime.today() + timedelta(days=365)).strftime("%Y-%m-%d")

    dates = pd.date_range(start=date_min, end=date_max, freq="D")
    df = pd.DataFrame({"date": dates})

    df["annee"] = df["date"].dt.year
    df["mois"] = df["date"].dt.month
    df["mois_nom"] = df["date"].dt.strftime("%B")
    df["trimestre"] = df["date"].dt.quarter
    df["trimestre_label"] = "T" + df["trimestre"].astype(str)
    df["semaine"] = df["date"].dt.isocalendar().week.astype(int)
    df["jour_semaine"] = df["date"].dt.dayofweek + 1
    df["annee_trimestre"] = df["annee"].astype(str) + "-" + df["trimestre_label"]
    df["annee_mois"] = df["date"].dt.strftime("%Y-%m")
    df["est_dernier_jour_mois"] = df["date"] == df["date"] + pd.offsets.MonthEnd(0)

    logger.info(f"D_Date : {len(df)} jours générés ({date_min} → {date_max})")
    return df


def build_d_geographie(df_ventes: pd.DataFrame, df_charges: pd.DataFrame = None) -> pd.DataFrame:
    """
    Dimension géographique (zone → territoire → pays) commune aux ventes,
    charges et objectifs. Sert d'axe unique pour comparer CA, charges et
    objectifs par territoire dans Power BI.

    Clé : territoire (granularité métier des délégués). La zone est l'attribut
    parent ; le pays principal est conservé pour l'analyse Afrique.
    """
    logger.info("Construction D_Geographie...")

    sources = [df_ventes[["zone", "territoire", "pays"]].copy()]
    if df_charges is not None and not df_charges.empty:
        c = df_charges.rename(columns={"partie_a": "zone"})[["zone", "territoire", "pays"]].copy()
        sources.append(c)
    geo = pd.concat(sources, ignore_index=True)

    geo["zone"] = geo["zone"].fillna("Non renseigné").replace("", "Non renseigné")
    geo["territoire"] = geo["territoire"].fillna("Non classifié").replace("", "Non classifié")
    geo["pays"] = geo["pays"].fillna("Non renseigné").replace("", "Non renseigné")

    # Zone dominante par territoire (résout l'ambiguïté ex : "TOUT PAYS")
    zone_par_terr = (
        geo.groupby("territoire")["zone"]
        .agg(lambda s: s.value_counts().index[0])
        .to_dict()
    )

    d_geo = (
        pd.DataFrame({"territoire": sorted(geo["territoire"].unique())})
        .assign(zone=lambda d: d["territoire"].map(zone_par_terr))
    )

    # Regroupement DROM / AFRIQUE / GROUPE pour les filtres de haut niveau
    _DROM = {"Guadeloupe", "Martinique", "Guyane française"}
    # "DROM commun" = charges DROM non ventilées par île → rattachées à la zone DROM
    _DROM_COMMUN = "DROM commun"
    # Force la zone DROM pour le bucket commun (sinon classé "Non renseigné")
    d_geo.loc[d_geo["territoire"] == _DROM_COMMUN, "zone"] = "DROM"
    d_geo["est_drom"] = d_geo["territoire"].isin(_DROM) | (d_geo["territoire"] == _DROM_COMMUN)
    d_geo["niveau_geo"] = d_geo.apply(
        lambda r: "DROM" if r["est_drom"]
        else ("AFRIQUE" if r["zone"] == "AFRIQUE" else r["zone"]),
        axis=1,
    )

    # Axe d'analyse prêt pour Power BI : 3 DROM séparés + Afrique regroupée
    # (les 15 pays africains fusionnés en un seul "Afrique"). Évite d'avoir
    # le détail pays sur la page "CA par territoire". Les charges DROM non
    # ventilées tombent dans "DROM (commun)".
    _RENOMME_DROM = {"Guyane française": "Guyane"}
    def _regrouper(row: pd.Series) -> str:
        if row["territoire"] == _DROM_COMMUN:
            return "DROM (commun)"
        if row["est_drom"]:
            return _RENOMME_DROM.get(row["territoire"], row["territoire"])
        if row["zone"] == "AFRIQUE":
            return "Afrique"
        if row["zone"] == "GROUPE":
            return "Groupe"
        return "Non classé"

    d_geo["territoire_regroupe"] = d_geo.apply(_regrouper, axis=1)
    d_geo = d_geo[["territoire", "zone", "niveau_geo", "est_drom", "territoire_regroupe"]]
    logger.info(f"D_Geographie : {len(d_geo)} territoires")
    return d_geo


def build_d_delegue(df_objectifs: pd.DataFrame = None) -> pd.DataFrame:
    """
    Dimension des délégués commerciaux (porte la sécurité RLS Power BI).
    Le mapping territoire → délégué est déduit de F_Objectifs ; l'Afrique est
    ajoutée en placeholder à compléter manuellement.
    """
    logger.info("Construction D_Delegue...")

    lignes = []
    if df_objectifs is not None and not df_objectifs.empty and "delegue" in df_objectifs.columns:
        m = (
            df_objectifs.dropna(subset=["delegue", "territoire"])
            .groupby("territoire")["delegue"]
            .agg(lambda s: s.value_counts().index[0])
        )
        for territoire, delegue in m.items():
            lignes.append({
                "delegue":    str(delegue).strip().title(),
                "territoire": territoire,
                "zone":       "DROM" if territoire in ("Guadeloupe", "Martinique", "Guyane française") else "AFRIQUE",
                "email":      "",
            })

    territoires_couverts = {l["territoire"] for l in lignes}
    # Garantir les 3 DROM même si absents des objectifs
    for terr in ("Guadeloupe", "Martinique", "Guyane française"):
        if terr not in territoires_couverts:
            lignes.append({"delegue": "À compléter", "territoire": terr, "zone": "DROM", "email": ""})
    # Délégué Afrique (placeholder — couvre la zone entière)
    lignes.append({"delegue": "Délégué Afrique (à compléter)", "territoire": "AFRIQUE", "zone": "AFRIQUE", "email": ""})

    d_del = pd.DataFrame(lignes, columns=["delegue", "territoire", "zone", "email"])
    logger.info(f"D_Delegue : {len(d_del)} délégués/secteurs")
    return d_del


def _calculer_statut(jours: int) -> str:
    if jours <= CLIENT_ACTIF_JOURS:
        if jours <= 30:
            return "Actif récent"
        elif jours <= CLIENT_DORMANT_JOURS:
            return "Actif"
        else:
            return "En baisse"
    else:
        return "Dormant"
