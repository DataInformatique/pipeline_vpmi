# transform/ventes.py
# ─────────────────────────────────────────────────────────────
# Nettoyage et structuration de la table F_Ventes
# ─────────────────────────────────────────────────────────────

import re
from collections import Counter

import pandas as pd

from config.utils import (
    get_logger,
    normalize_amount,
    normaliser_ordre_analytique,
    normaliser_valeur_analytique,
    parse_etiquette_analytique,
    parse_categorie_produit,
    parse_produit_code,
)

logger = get_logger("transform.ventes")


def transform_ventes(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Nettoie et transforme le DataFrame brut des ventes Odoo.

    Retourne :
        df_clean    : table F_Ventes propre pour Power BI
        df_anomalies: lignes avec problèmes identifiés
    """
    logger.info(f"Transformation ventes — {len(df)} lignes en entrée")
    anomalies = []

    # ── 0. Normalisation des noms de pays (Odoo retourne l'anglais) ──
    _PAYS_FR = {
        # DROM / France
        "French Guiana":       "Guyane française",
        "Guadeloupe":          "Guadeloupe",
        "Martinique":          "Martinique",
        "France":              "France",
        "Reunion":             "La Réunion",
        "Mayotte":             "Mayotte",
        "New Caledonia":       "Nouvelle-Calédonie",
        "French Polynesia":    "Polynésie française",
        "Saint Martin":        "Saint-Martin",
        "Saint Barthélemy":    "Saint-Barthélemy",
        # AFRIQUE
        "Senegal":             "Sénégal",
        "Ivory Coast":         "Côte d'Ivoire",
        "Côte d'Ivoire":       "Côte d'Ivoire",
        "Cameroon":            "Cameroun",
        "Gabon":               "Gabon",
        "Mali":                "Mali",
        "Burkina Faso":        "Burkina Faso",
        "Congo":               "Congo",
        "Democratic Republic of the Congo": "RDC",
        "Madagascar":          "Madagascar",
        "Rwanda":              "Rwanda",
        "Togo":                "Togo",
        "Benin":               "Bénin",
        "Guinea":              "Guinée",
        "Djibouti":            "Djibouti",
        "Mauritania":          "Mauritanie",
        "Niger":               "Niger",
    }
    df["pays"] = df["pays"].map(lambda p: _PAYS_FR.get(p, p) if isinstance(p, str) else p)

    # ── 1. Périmètre : toutes zones (DROM + AFRIQUE + GROUPE) ────
    zones = df["societe"].value_counts().to_dict() if "societe" in df.columns else {}
    logger.info(f"Périmètre groupe : {len(df)} lignes — sociétés : {zones}")

    # ── 1b. Filtre journal : ventes uniquement ────────────────
    # Exclure OD, transferts inter-société, mouvements de stock.
    # En export API, ce filtre est déjà appliqué (journal_id.type="sale").
    # En export CSV, on filtre ici sur le nom du journal.
    _JOURNAL_EXCLU = re.compile(
        r'\bOD\b|opérations? diverses?|interco|inter.?soc|transfert|transfer|'
        r'stock|inventaire|valorisation|ajustement|régularisation|extourne',
        re.IGNORECASE
    )
    if "journal" in df.columns:
        df["journal"] = df["journal"].fillna("").astype(str).str.strip()
        masque_exclu = df["journal"].apply(
            lambda j: bool(_JOURNAL_EXCLU.search(j)) if j else False
        )
        df_hors_journal = df[masque_exclu].copy()
        df = df[~masque_exclu].copy()
        if len(df_hors_journal) > 0:
            logger.warning(
                f"{len(df_hors_journal)} lignes exclues (journal non-vente : "
                f"{df_hors_journal['journal'].unique().tolist()})"
            )
            for _, row in df_hors_journal.iterrows():
                anomalies.append({
                    "source":          "F_Ventes",
                    "criticite":       "Info",
                    "statut":          "Exclu automatiquement",
                    "societe":         row.get("societe", ""),
                    "numero_facture":  row.get("numero_facture", ""),
                    "date":            "",
                    "partenaire":      row.get("partenaire", ""),
                    "ref_partenaire":  row.get("ref_partenaire", ""),
                    "produit":         row.get("produit_raw", ""),
                    "territoire":      "",
                    "montant":         0,
                    "colonne_odoo":    "Écriture comptable > Journal",
                    "anomalie":        f"Ligne exclue — journal '{row.get('journal', '')}' n'est pas un journal de vente (OD, transfert ou stock)",
                    "valeur_actuelle": row.get("journal", ""),
                    "valeur_attendue": "Journal Ventes (type sale)",
                    "action_odoo":     "Vérifier si cette écriture doit être reclassée en journal Ventes ou si c'est bien un transfert/OD à ignorer",
                    "id_ligne":        row.get("id_ligne", ""),
                })
    else:
        logger.info("Colonne 'journal' absente — filtre journal ignoré (ajoutez-la à l'export CSV)")

    # ── 2. Dates ──────────────────────────────────────────────
    df["date_facturation"] = pd.to_datetime(df["date_facturation"], errors="coerce")
    nb_dates_nulles = df["date_facturation"].isna().sum()
    if nb_dates_nulles > 0:
        logger.warning(f"{nb_dates_nulles} lignes avec date invalide")
        anomalies.extend(_build_anomalies(
            df[df["date_facturation"].isna()],
            "Date de facturation invalide ou manquante",
            "HAUTE",
            colonne_odoo="Facture > Date de facturation",
            action_odoo="Ouvrir la facture dans Odoo et corriger la date de facturation",
        ))

    df["annee"]            = df["date_facturation"].dt.year
    df["mois"]             = df["date_facturation"].dt.month
    df["trimestre"]        = df["date_facturation"].dt.quarter
    df["annee_mois"]       = df["date_facturation"].dt.strftime("%Y-%m")
    df["trimestre_label"]  = df["annee"].astype(str) + "-T" + df["trimestre"].astype(str)

    # ── 3. Montants ───────────────────────────────────────────
    for col_raw, col_clean in [
        ("credit_raw", "credit"),
        ("debit_raw", "debit"),
        ("quantite_raw", "quantite"),
        ("prix_unitaire_raw", "prix_unitaire"),
        ("remise_raw", "remise_pct"),
        ("cout_produit_raw", "cout_produit"),
    ]:
        if col_raw in df.columns:
            df[col_clean] = df[col_raw].apply(normalize_amount)

    # ── 4. Type de document et CA net ────────────────────────
    # L'export Odoo est un grand livre : chaque facture génère des lignes
    # en crédit (produits vendus) ET en débit (contrepartie client 411).
    # Les lignes sans produit = contreparties comptables → à isoler.
    # CA net = crédit des lignes avec produit - débit des lignes avec produit (avoirs produits)
    df["type_document"] = df.apply(
        lambda r: "Avoir" if r.get("debit", 0) > 0 and r.get("credit", 0) == 0
        else "Facture", axis=1
    )
    df["ca_net"] = (df["credit"] - df["debit"]).round(2)

    # Marge brute et indicateurs commerciaux (fillna(0) pour éviter les NA sur champs numériques)
    cout   = pd.to_numeric(df["cout_produit"],  errors="coerce").fillna(0)
    qte    = pd.to_numeric(df["quantite"],       errors="coerce").fillna(0)
    pu     = pd.to_numeric(df["prix_unitaire"],  errors="coerce").fillna(0)
    remise = pd.to_numeric(df["remise_pct"],     errors="coerce").fillna(0)
    ca     = pd.to_numeric(df["ca_net"],         errors="coerce").fillna(0)

    df["marge_brute"]  = (ca - cout * qte).round(2)
    df["taux_marge"]   = (df["marge_brute"] / ca.replace(0, float("nan"))).round(4).fillna(0)
    df["remise_euros"] = (pu * remise / 100 * qte).round(2)

    # ── 5. Choix source analytique + correction ordre ────────
    # "Liste Comptes analytiques" (comptes_analytiques) est plus fiable que les
    # étiquettes partenaire. On la préfère quand elle contient les niveaux A/B/C.
    # Dans les deux cas, on corrige l'ordre avant parsing (exports CSV peuvent
    # retourner les niveaux dans le désordre : C, A, B au lieu de A, B, C).
    def _choisir_source_analytique(row: pd.Series) -> str:
        comptes  = str(row.get("comptes_analytiques", "") or "")
        etiq     = str(row.get("etiquettes_analytiques", "") or "")
        # Préférer comptes_analytiques si contient des niveaux A-E explicites
        if re.search(r'\b[A-E]\s*-\s*\S', comptes):
            return comptes
        if re.search(r'\b[A-E]\s*-\s*\S', etiq):
            return etiq
        # Sinon garder comptes_analytiques par défaut (plus fiable selon comptable)
        return comptes if comptes.strip() else etiq

    df["source_analytique"] = df.apply(_choisir_source_analytique, axis=1)

    # Correction d'ordre : détecter et logguer les lignes désordonnées
    corrections_ordre = []
    def _normaliser_et_corriger(row: pd.Series):
        val_orig = row["source_analytique"]
        val_norm, corrigee = normaliser_ordre_analytique(val_orig)
        if corrigee:
            date_val = row.get("date_facturation")
            try:
                date_str = str(date_val)[:10] if pd.notna(date_val) else ""
            except Exception:
                date_str = ""
            corrections_ordre.append({
                "source":          "F_Ventes",
                "criticite":       "Info",
                "statut":          "Corrigé automatiquement",
                "societe":         row.get("societe", ""),
                "numero_facture":  row.get("numero_facture", ""),
                "date":            date_str,
                "partenaire":      row.get("partenaire", ""),
                "ref_partenaire":  row.get("ref_partenaire", ""),
                "produit":         row.get("produit_raw", ""),
                "territoire":      "",
                "montant":         round(float(row.get("ca_net", 0) or 0), 2),
                "colonne_odoo":    "Fiche contact > Comptes analytiques (ordre des niveaux A/B/C/D/E)",
                "anomalie":        f"Ordre analytique corrigé : '{val_orig}' → '{val_norm}'",
                "valeur_actuelle": val_orig,
                "valeur_attendue": val_norm,
                "action_odoo":     "Correction automatique appliquée. Mettre à jour dans Odoo pour éviter la correction à chaque import : respecter l'ordre A / B / C / D / E",
                "id_ligne":        row.get("id_ligne", ""),
            })
        return val_norm

    df["source_analytique"] = df.apply(_normaliser_et_corriger, axis=1)
    if corrections_ordre:
        logger.info(f"{len(corrections_ordre)} lignes avec ordre analytique corrigé")
        anomalies.extend(corrections_ordre)

    # ── 5a. Parsing des niveaux A→E ──────────────────────────
    parsed_tags = df["source_analytique"].apply(parse_etiquette_analytique)
    df_tags = pd.DataFrame(list(parsed_tags))
    df = pd.concat([df.reset_index(drop=True), df_tags.reset_index(drop=True)], axis=1)

    sans_territoire = df[df["territoire"].isna() | (df["territoire"] == "")]
    if len(sans_territoire) > 0:
        logger.warning(f"{len(sans_territoire)} lignes sans territoire parsé")

    # ── 5b. Normalisation orthographe officielle (type_client, groupement) ──
    corrections_ortho = []
    for col in ["type_client", "groupement"]:
        if col not in df.columns:
            continue
        for idx, val in df[col].items():
            norm, corrigee = normaliser_valeur_analytique(str(val) if pd.notna(val) else "")
            if corrigee:
                df.at[idx, col] = norm
                date_val2 = df.at[idx, "date_facturation"] if "date_facturation" in df.columns else None
                try:
                    date_str2 = str(date_val2)[:10] if pd.notna(date_val2) else ""
                except Exception:
                    date_str2 = ""
                corrections_ortho.append({
                    "source":          "F_Ventes",
                    "criticite":       "Info",
                    "statut":          "Corrigé automatiquement",
                    "societe":         df.at[idx, "societe"] if "societe" in df.columns else "",
                    "numero_facture":  df.at[idx, "numero_facture"] if "numero_facture" in df.columns else "",
                    "date":            date_str2,
                    "partenaire":      df.at[idx, "partenaire"] if "partenaire" in df.columns else "",
                    "ref_partenaire":  df.at[idx, "ref_partenaire"] if "ref_partenaire" in df.columns else "",
                    "produit":         df.at[idx, "produit_raw"] if "produit_raw" in df.columns else "",
                    "territoire":      df.at[idx, "territoire"] if "territoire" in df.columns else "",
                    "montant":         round(float(df.at[idx, "ca_net"] or 0), 2) if "ca_net" in df.columns else 0,
                    "colonne_odoo":    f"Fiche contact > Étiquettes (colonne '{col}')",
                    "anomalie":        f"Orthographe corrigée : '{val}' → '{norm}' (niveau {col})",
                    "valeur_actuelle": val,
                    "valeur_attendue": norm,
                    "action_odoo":     f"Mettre à jour dans Odoo : remplacer '{val}' par '{norm}' dans les étiquettes du partenaire pour éviter la correction à chaque import",
                    "id_ligne":        df.at[idx, "id_ligne"] if "id_ligne" in df.columns else "",
                })
    if corrections_ortho:
        logger.info(f"{len(corrections_ortho)} corrections d'orthographe appliquées")
        anomalies.extend(corrections_ortho)

    # ── 5c. Anomalie : type_client manquant ──────────────────
    mask_sans_type = df["type_client"].isna() | (df["type_client"] == "") | (df["type_client"] == "Non renseigné")
    if mask_sans_type.any():
        logger.warning(f"{mask_sans_type.sum()} lignes sans type client (C manquant)")
        anomalies.extend(_build_anomalies(
            df[mask_sans_type],
            "Type client manquant — niveau C absent",
            "Avertissement",
            colonne_odoo="Fiche contact > Étiquettes (niveau C manquant)",
            action_odoo="Fiche contact du partenaire > onglet Ventes & Achats > Étiquettes > Ajouter : C - PHARMACIE (ou GROSSISTES, GMS, BOUTIQUE BB, ECOMMERCE…)",
            valeur_attendue="C - PHARMACIE / C - GROSSISTES / C - GMS…",
        ))

    # ── 5d. Anomalie : potentiel manquant pour les lignes DROM ──
    mask_sans_pot = (
        df["potentiel"].isna() | (df["potentiel"] == "") | (df["potentiel"] == "À qualifier")
    ) & df["territoire"].isin(["Guadeloupe", "Martinique", "Guyane française"])
    if mask_sans_pot.any():
        logger.warning(f"{mask_sans_pot.sum()} lignes DROM sans potentiel (E manquant)")
        anomalies.extend(_build_anomalies(
            df[mask_sans_pot],
            "Potentiel client manquant — niveau E absent (POT A/B/C/D attendu pour DROM)",
            "Info",
            colonne_odoo="Fiche contact > Étiquettes (niveau E manquant)",
            action_odoo="Fiche contact > Étiquettes > Ajouter : E - POT A (ou B, C, D selon le potentiel estimé)",
            valeur_attendue="E - POT A / E - POT B / E - POT C / E - POT D",
        ))

    # ── 5e. Groupement D manquant pour les lignes DROM ───────
    mask_sans_grp = (
        df["groupement"].isna() | (df["groupement"] == "") | (df["groupement"] == "Indépendant")
    ) & df["territoire"].isin(["Guadeloupe", "Martinique", "Guyane française"])
    if mask_sans_grp.any():
        logger.info(f"{mask_sans_grp.sum()} lignes DROM sans groupement (D absent)")
        anomalies.extend(_build_anomalies(
            df[mask_sans_grp],
            "Groupement manquant — niveau D absent pour un client DROM",
            "Info",
            colonne_odoo="Fiche contact > Étiquettes (niveau D manquant ou vide)",
            action_odoo="Si le client appartient à un groupement connu : Fiche contact > Étiquettes > Ajouter : D - GPT LPC (ou GPT PHARMAGUYANE, GPT WINOULA…)",
            valeur_attendue="D - GPT LPC / D - GPT PHARMAGUYANE / D - GPT WINOULA…",
        ))

    # ── 5f. Ancienne nomenclature (étiquettes sans préfixe A/B/C) ──
    mask_sans_prefixe = (
        df["source_analytique"].notna() &
        (df["source_analytique"].str.strip() != "") &
        ~df["source_analytique"].str.contains(r'\b[A-E]\s*-\s*', regex=True, na=False)
    )
    if mask_sans_prefixe.any():
        logger.warning(f"{mask_sans_prefixe.sum()} lignes avec étiquettes sans préfixe A/B/C/D/E")
        anomalies.extend(_build_anomalies(
            df[mask_sans_prefixe],
            "Ancienne nomenclature — étiquette sans préfixe A-/B-/C-",
            "Avertissement",
            colonne_odoo="Fiche contact > Comptes analytiques (format sans préfixe A-/B-/C-)",
            action_odoo="Fiche contact > Comptes analytiques > Mettre à jour avec le format officiel : A - DROM / B - GUADELOUPE / C - PHARMACIE",
            valeur_attendue="Format : A - DROM / B - [TERRITOIRE] / C - [TYPE]",
        ))

    # ── 5g. Multiples D ou E (plusieurs groupements ou potentiels) ──
    def _doublons_niveaux_v(tag: str) -> str:
        if not isinstance(tag, str) or not tag.strip():
            return ""
        letters = re.findall(r'\b([A-E])\s*-\s*', tag)
        counts = Counter(letters)
        return ", ".join(f"{k} ({v}×)" for k, v in sorted(counts.items()) if v > 1)

    df["_doublons_v"] = df["source_analytique"].apply(_doublons_niveaux_v)
    mask_doublons_v = df["_doublons_v"] != ""
    if mask_doublons_v.any():
        logger.warning(f"{mask_doublons_v.sum()} lignes avec niveaux analytiques en doublon")
        for _, row in df[mask_doublons_v].iterrows():
            date_val = row.get("date_facturation")
            try:
                date_str = str(date_val)[:10] if pd.notna(date_val) else ""
            except Exception:
                date_str = ""
            anomalies.append({
                "source":          "F_Ventes",
                "criticite":       "Avertissement",
                "statut":          "À arbitrer",
                "societe":         row.get("societe", ""),
                "numero_facture":  row.get("numero_facture", ""),
                "date":            date_str,
                "partenaire":      row.get("partenaire", ""),
                "ref_partenaire":  row.get("ref_partenaire", ""),
                "produit":         row.get("produit_raw", ""),
                "territoire":      row.get("territoire", ""),
                "montant":         round(float(row.get("ca_net", 0) or 0), 2),
                "colonne_odoo":    "Fiche contact > Étiquettes (niveau en doublon)",
                "anomalie":        f"Niveaux analytiques en doublon : {row['_doublons_v']} — arbitrage requis",
                "valeur_actuelle": row.get("source_analytique", ""),
                "valeur_attendue": "Un seul D (groupement) et un seul E (potentiel) par client",
                "action_odoo":     "Fiche contact > Étiquettes > Supprimer les étiquettes en doublon, conserver une seule valeur par niveau (D et E)",
                "id_ligne":        row.get("id_ligne", ""),
            })
    df = df.drop(columns=["_doublons_v"])

    # ── 5h. Pays incohérent avec zone ────────────────────────
    _DROM_TERR = {"Guadeloupe", "Martinique", "Guyane française"}

    def _zone_incoherente(row: pd.Series) -> bool:
        zone = str(row.get("zone") or "").strip().upper()
        terr = str(row.get("territoire") or "").strip()
        if not zone or zone in ("GROUPE", "NON RENSEIGNÉ", "NON RENSEIGNE", ""):
            return False
        if zone == "AFRIQUE" and terr in _DROM_TERR:
            return True
        if zone == "DROM" and terr and terr not in _DROM_TERR and terr not in ("Non classifié", "DROM commun"):
            return True
        return False

    mask_zone_incoh = df.apply(_zone_incoherente, axis=1)
    if mask_zone_incoh.any():
        logger.warning(f"{mask_zone_incoh.sum()} lignes avec zone/territoire incohérents")
        for _, row in df[mask_zone_incoh].iterrows():
            date_val = row.get("date_facturation")
            try:
                date_str = str(date_val)[:10] if pd.notna(date_val) else ""
            except Exception:
                date_str = ""
            anomalies.append({
                "source":          "F_Ventes",
                "criticite":       "HAUTE",
                "statut":          "À arbitrer",
                "societe":         row.get("societe", ""),
                "numero_facture":  row.get("numero_facture", ""),
                "date":            date_str,
                "partenaire":      row.get("partenaire", ""),
                "ref_partenaire":  row.get("ref_partenaire", ""),
                "produit":         row.get("produit_raw", ""),
                "territoire":      row.get("territoire", ""),
                "montant":         round(float(row.get("ca_net", 0) or 0), 2),
                "colonne_odoo":    "Fiche contact > Étiquettes (niveaux A et B incohérents)",
                "anomalie":        f"Zone/territoire incohérents — zone '{row.get('zone')}' mais territoire '{row.get('territoire')}'",
                "valeur_actuelle": f"A = {row.get('zone', '')} / B = {row.get('territoire', '')}",
                "valeur_attendue": "A et B cohérents (ex : A - DROM avec B - GUADELOUPE/MARTINIQUE/GUYANE)",
                "action_odoo":     "Arbitrage direction obligatoire avant correction. Vérifier si le client est DROM ou AFRIQUE, puis corriger A et B sur la fiche contact",
                "id_ligne":        row.get("id_ligne", ""),
            })

    # ── 6. Parsing catégorie produit ──────────────────────────
    parsed_cats = df["categorie_produit"].apply(parse_categorie_produit)
    df_cats = pd.DataFrame(list(parsed_cats))
    df = pd.concat([df, df_cats.reset_index(drop=True)], axis=1)

    # ── 6b. Catégorie produit vide (ligne de CA sans labo/gamme) ──
    # Toute ligne de vente avec CA > 0 sans laboratoire = analyse labo/gamme impossible.
    mask_cat_vide = (
        (df["ca_net"] > 0) &
        (df["laboratoire"].isna() | (df["laboratoire"] == "") | (df["laboratoire"] == "Non rattaché"))
    )
    if mask_cat_vide.any():
        logger.warning(f"{mask_cat_vide.sum()} lignes de CA sans laboratoire/gamme")
        anomalies.extend(_build_anomalies(
            df[mask_cat_vide],
            "Catégorie produit vide — ligne de CA sans laboratoire ni gamme",
            "Avertissement",
            colonne_odoo="Produit > Catégorie interne",
            action_odoo="Fiche produit > Catégorie interne > Rattacher à Distribution / [LABORATOIRE] / [GAMME] (ou Services / [LABO] / [NATURE] pour les prestations)",
            valeur_attendue="Distribution / [LABORATOIRE] / [GAMME]",
        ))

    # ── 6c. Avoir ou remise non rattaché ─────────────────────
    mask_avoir_sans_cat = (
        (df["type_document"] == "Avoir") &
        (df["laboratoire"].isna() | (df["laboratoire"] == "") | (df["laboratoire"] == "Non rattaché"))
    )
    if mask_avoir_sans_cat.any():
        logger.warning(f"{mask_avoir_sans_cat.sum()} avoirs sans catégorie produit")
        anomalies.extend(_build_anomalies(
            df[mask_avoir_sans_cat],
            "Avoir sans catégorie produit — reprendre la catégorie de la facture d'origine",
            "Avertissement",
            colonne_odoo="Avoir > Lignes > Produit / Catégorie produit",
            action_odoo="Ouvrir l'avoir dans Odoo > chaque ligne doit avoir un produit avec la même catégorie que la facture d'origine (Distribution / Labo / Gamme)",
            valeur_attendue="Même catégorie que la facture d'origine",
        ))

    # ── 7. Parsing code produit ───────────────────────────────
    parsed_prods = df["produit_raw"].apply(parse_produit_code)
    df_prods = pd.DataFrame(list(parsed_prods))
    df = pd.concat([df, df_prods.reset_index(drop=True)], axis=1)

    # ── 8. Isoler les lignes sans produit ─────────────────────
    # Dans un export grand livre Odoo, les lignes sans produit sont les
    # contreparties comptables (compte 411 client). Elles ne représentent
    # pas des ventes individuelles → on les met de côté proprement.
    masque_avec_produit = df["produit_raw"].notna() & (df["produit_raw"].str.strip() != "")
    df_sans_produit = df[~masque_avec_produit].copy()
    df = df[masque_avec_produit].copy()

    nb_contreparties = len(df_sans_produit)
    logger.info(f"Lignes contrepartie comptable (sans produit) isolées : {nb_contreparties}")

    # Signaler si des lignes sans produit ont un crédit significatif (inhabituel)
    montant_credit_sans_produit = df_sans_produit["credit"].sum()
    if montant_credit_sans_produit > 1000:
        logger.warning(f"Attention : {montant_credit_sans_produit:,.2f} EUR de crédit sur lignes sans produit")
        anomalies.extend(_build_anomalies(
            df_sans_produit[df_sans_produit["credit"] > 100],
            "Crédit significatif sur ligne sans produit — vérifier avec comptabilité",
            "Avertissement",
            colonne_odoo="Facture > Lignes comptables (ligne sans produit rattaché)",
            action_odoo="Vérifier avec la comptabilité si cette écriture est normale ou s'il manque un produit sur la ligne de la facture",
        ))

    # ── 9. Sélection et renommage colonnes finales ────────────
    df_clean = df[[
        "id_ligne",
        "numero_facture",
        "date_facturation",
        "annee",
        "mois",
        "annee_mois",
        "trimestre",
        "trimestre_label",
        "type_document",
        "societe",
        "partenaire",
        "ref_partenaire",
        "pays",
        "zone",
        "territoire",
        "type_client",
        "groupement",
        "potentiel",
        "ean",
        "code_produit",
        "nom_produit",
        "laboratoire",
        "gamme",
        "quantite",
        "prix_unitaire",
        "remise_pct",
        "remise_euros",
        "cout_produit",
        "credit",
        "debit",
        "ca_net",
        "marge_brute",
        "taux_marge",
        "reference",
    ]].copy()

    # Remplacer NaN textuels
    df_clean = df_clean.fillna({
        "territoire":      "Non classifié",
        "groupement":      "Indépendant",
        "potentiel":       "À qualifier",
        "laboratoire":     "Non rattaché",
        "gamme":           "Non rattaché",
        "pays":            "Non renseigné",
        "zone":            "Non renseigné",
        "type_client":     "Non renseigné",
        "ref_partenaire":  "",
        "code_produit":    "",
        "ean":             "",
        "reference":       "",
    })
    # Chaînes vides résiduelles sur champs texte critiques
    for col in ["pays", "zone", "type_client"]:
        df_clean[col] = df_clean[col].replace("", "Non renseigné")

    # Clé client de repli quand ref_partenaire est absente dans Odoo
    # (clients Afrique, distributeurs, WCBI…). Appliquée ici pour garantir
    # la cohérence F_Ventes ↔ D_Client : même clé de jointure des deux côtés,
    # sinon ce CA tombe dans la catégorie (Vide) des visuels par client.
    mask_sans_ref = df_clean["ref_partenaire"].fillna("").astype(str).str.strip() == ""
    if mask_sans_ref.any():
        df_clean.loc[mask_sans_ref, "ref_partenaire"] = (
            "SANS_REF_" + df_clean.loc[mask_sans_ref, "partenaire"]
            .fillna("INCONNU").astype(str).str.upper().str.replace(r"[^A-Z0-9]", "_", regex=True)
        )
        logger.info(f"{int(mask_sans_ref.sum())} lignes sans ref_partenaire → clé de repli SANS_REF_<nom>")

    # Clé produit de repli quand code_produit est absent (prestations/services
    # refacturés : commissions, frais marketing, intérêts… sans fiche produit).
    # Garantit la cohérence F_Ventes ↔ D_Produit (pas de ligne orpheline en (Vide)).
    mask_sans_code = df_clean["code_produit"].fillna("").astype(str).str.strip() == ""
    if mask_sans_code.any():
        df_clean.loc[mask_sans_code, "code_produit"] = (
            "SANS_CODE_" + df_clean.loc[mask_sans_code, "nom_produit"]
            .fillna("INCONNU").astype(str).str.upper()
            .str.replace(r"[^A-Z0-9]", "_", regex=True).str[:40]
        )
        logger.info(f"{int(mask_sans_code.sum())} lignes sans code_produit → clé de repli SANS_CODE_<nom>")

    logger.info(f"F_Ventes produite : {len(df_clean)} lignes, {len(anomalies)} anomalies")
    return df_clean, _anomalies_to_df(anomalies)


def _build_anomalies(
    df_subset: pd.DataFrame,
    message: str,
    criticite: str,
    colonne_odoo: str = "",
    action_odoo: str = "",
    valeur_attendue: str = "",
    statut: str = "À corriger dans Odoo",
) -> list:
    rows = []
    for _, row in df_subset.iterrows():
        date_val = row.get("date_facturation")
        try:
            date_str = str(date_val)[:10] if pd.notna(date_val) else ""
        except Exception:
            date_str = ""
        rows.append({
            "source":          "F_Ventes",
            "criticite":       criticite,
            "statut":          statut,
            "societe":         row.get("societe", ""),
            "numero_facture":  row.get("numero_facture", ""),
            "date":            date_str,
            "partenaire":      row.get("partenaire", ""),
            "ref_partenaire":  row.get("ref_partenaire", ""),
            "produit":         row.get("produit_raw", "") or row.get("nom_produit", ""),
            "territoire":      row.get("territoire", ""),
            "montant":         round(float(row.get("ca_net", 0) or 0), 2),
            "colonne_odoo":    colonne_odoo,
            "anomalie":        message,
            "valeur_actuelle": "",
            "valeur_attendue": valeur_attendue,
            "action_odoo":     action_odoo,
            "id_ligne":        row.get("id_ligne", ""),
        })
    return rows


_ANOMALIE_COLS = [
    "source", "criticite", "statut",
    "societe", "numero_facture", "date",
    "partenaire", "ref_partenaire",
    "produit", "territoire", "montant",
    "colonne_odoo", "anomalie",
    "valeur_actuelle", "valeur_attendue", "action_odoo",
    "id_ligne",
]


def _anomalies_to_df(anomalies: list) -> pd.DataFrame:
    if not anomalies:
        return pd.DataFrame(columns=_ANOMALIE_COLS)
    df = pd.DataFrame(anomalies)
    for col in _ANOMALIE_COLS:
        if col not in df.columns:
            df[col] = ""
    return df[_ANOMALIE_COLS].fillna("")
