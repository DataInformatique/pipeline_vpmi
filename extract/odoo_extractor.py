# extract/odoo_extractor.py
# ─────────────────────────────────────────────────────────────
# Extraction des données Odoo via API XML-RPC (natif Odoo)
# Fonctionne avec Odoo 14, 15, 16, 17 — Community et Enterprise
# ─────────────────────────────────────────────────────────────

import xmlrpc.client
from datetime import datetime

import pandas as pd

from config.settings import (
    ODOO_URL, ODOO_DB, ODOO_USER, ODOO_PASSWORD,
    DROM_SOCIETES, SOCIETE_MERE_CHARGES_KEYWORDS,
)
from config.utils import get_logger

logger = get_logger("odoo_extractor")


class OdooExtractor:
    """
    Connexion et extraction depuis l'API Odoo.
    Usage :
        extractor = OdooExtractor()
        df_ventes  = extractor.get_invoice_lines_as_df(date_from="2024-01-01")
        df_charges = extractor.get_charges_as_df(date_from="2024-01-01")
    """

    def __init__(self):
        try:
            common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
            self.uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_PASSWORD, {})
            if not self.uid:
                raise ConnectionError(
                    "Authentification Odoo échouée — vérifier ODOO_URL, ODOO_DB, "
                    "ODOO_USER et ODOO_PASSWORD dans le fichier .env"
                )
            self.models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")

            # Récupérer toutes les sociétés LISIBLES (pour résoudre les noms → IDs)
            companies = self.models.execute_kw(
                ODOO_DB, self.uid, ODOO_PASSWORD,
                "res.company", "search_read", [[]],
                {"fields": ["id", "name"]}
            )

            # Périmètre AUTORISÉ de l'utilisateur (res.users.company_ids).
            # NE PAS utiliser toutes les sociétés lisibles : un compte admin peut
            # lire des sociétés où il n'est pas membre ; les injecter dans
            # allowed_company_ids déclenche "Access to unauthorized companies".
            user = self.models.execute_kw(
                ODOO_DB, self.uid, ODOO_PASSWORD,
                "res.users", "read", [[self.uid]],
                {"fields": ["company_ids"]}
            )
            allowed_ids = set(user[0].get("company_ids") or [])
            # Restreint aux sociétés à la fois lisibles ET autorisées
            companies = [c for c in companies if not allowed_ids or c["id"] in allowed_ids]
            self.company_ids = [c["id"] for c in companies]

            # IDs dynamiques des sociétés DROM (évite les IDs hardcodés)
            drom_set = set(DROM_SOCIETES)
            self.drom_company_ids = [c["id"] for c in companies if c["name"] in drom_set]
            if not self.drom_company_ids:
                # Fallback : correspondance partielle si les noms Odoo ont un suffixe ou variante
                self.drom_company_ids = [
                    c["id"] for c in companies
                    if any(kw in c["name"].upper() for kw in ("GUADELOUPE", "MARTINIQUE", "GUYANE"))
                ]

            # ID de la société mère (VANDROMME) qui porte toutes les charges comptables
            self.mere_company_id = next(
                (c["id"] for c in companies
                 if any(kw in c["name"].upper() for kw in SOCIETE_MERE_CHARGES_KEYWORDS)),
                None
            )

            logger.info(
                f"Connecté à Odoo ({ODOO_URL}) — UID : {self.uid} — "
                f"{len(self.company_ids)} société(s) : {[c['name'] for c in companies]}"
            )
            logger.info(f"Sociétés DROM résolues : IDs {self.drom_company_ids}")
            if self.mere_company_id:
                mere_name = next(c["name"] for c in companies if c["id"] == self.mere_company_id)
                logger.info(f"Société mère charges : ID {self.mere_company_id} ({mere_name})")
            else:
                logger.warning("Société mère (VANDROMME/AMPLAE) non trouvée — fallback filiales DROM")
        except Exception as e:
            logger.error(f"Impossible de se connecter à Odoo : {e}")
            raise

    def _search_read(self, model: str, domain: list, fields: list,
                     limit: int = 0, all_companies: bool = False,
                     context_override: dict = None) -> list:
        kwargs = {"fields": fields, "limit": limit}
        if context_override:
            kwargs["context"] = context_override
        elif all_companies:
            kwargs["context"] = {"allowed_company_ids": self.company_ids}
        return self.models.execute_kw(
            ODOO_DB, self.uid, ODOO_PASSWORD,
            model, "search_read",
            [domain],
            kwargs
        )

    # ── Récupérations par lots (évite N+1 requêtes) ───────────

    def _get_moves(self, move_ids: list) -> dict:
        moves = self._search_read(
            "account.move",
            [["id", "in", move_ids]],
            ["id", "name", "invoice_date", "date", "move_type", "company_id", "ref", "journal_id"]
        )
        return {m["id"]: m for m in moves}

    def _get_partners_detail(self, partner_ids: list) -> dict:
        """Récupère ref, pays, ville et étiquettes analytiques de chaque partenaire."""
        partners = self._search_read(
            "res.partner",
            [["id", "in", partner_ids]],
            ["id", "name", "ref", "country_id", "city", "category_id"]
        )

        # Noms des étiquettes analytiques en un seul appel
        all_tag_ids = list({tid for p in partners for tid in (p.get("category_id") or [])})
        if all_tag_ids:
            tags_raw = self._search_read(
                "res.partner.category",
                [["id", "in", all_tag_ids]],
                ["id", "name"]
            )
            tag_names = {t["id"]: t["name"] for t in tags_raw}
        else:
            tag_names = {}

        result = {}
        for p in partners:
            tag_ids = p.get("category_id") or []
            p["etiquettes_str"] = ", ".join(
                tag_names[tid] for tid in tag_ids if tid in tag_names
            )
            result[p["id"]] = p
        return result

    def _get_products_detail(self, product_ids: list) -> dict:
        """Récupère code, catégorie complète (labo/gamme), EAN et coût."""
        products = self._search_read(
            "product.product",
            [["id", "in", product_ids]],
            ["id", "name", "default_code", "barcode", "categ_id", "standard_price"]
        )

        # Chemin complet des catégories (Distribution / BIODERMA / ATODERM)
        all_categ_ids = list({p["categ_id"][0] for p in products if p.get("categ_id")})
        if all_categ_ids:
            categs = self._search_read(
                "product.category",
                [["id", "in", all_categ_ids]],
                ["id", "complete_name"]
            )
            categ_names = {c["id"]: c["complete_name"] for c in categs}
        else:
            categ_names = {}

        result = {}
        for p in products:
            categ = p.get("categ_id")
            p["categorie_str"] = categ_names.get(categ[0], "") if categ else ""

            code = p.get("default_code") or ""
            name = p.get("name") or ""
            p["produit_raw"] = f"[{code}] {name}" if code else name

            result[p["id"]] = p
        return result

    # ── API publique : DataFrames compatibles avec les transforms ─

    def get_invoice_lines_as_df(self, date_from: str = None) -> pd.DataFrame:
        """
        Extrait les lignes de vente depuis Odoo et retourne un DataFrame
        avec le même schéma de colonnes que csv_loader.load_ventes().
        """
        if date_from is None:
            date_from = "2025-01-01"

        logger.info(f"Extraction ventes API depuis {date_from}...")

        # Sociétés à inclure : DROM + VANDROMME (ventes AFRIQUE et GROUPE)
        all_ventes_cids = self.drom_company_ids + (
            [self.mere_company_id] if self.mere_company_id else []
        )
        logger.info(f"Extraction ventes — sociétés : IDs {all_ventes_cids}")

        domain = [
            ["account_id.account_type", "in", ["income", "income_other"]],
            ["move_id.move_type", "in", ["out_invoice", "out_refund"]],
            ["move_id.journal_id.type", "=", "sale"],   # exclut OD, transferts inter-société
            ["move_id.invoice_date", ">=", date_from],
            ["move_id.state", "=", "posted"],
            ["move_id.company_id", "in", all_ventes_cids],
        ]
        fields = [
            "id", "move_id", "partner_id", "product_id",
            "quantity", "price_unit", "discount",
            "credit", "debit", "analytic_distribution",
        ]

        lines = self._search_read("account.move.line", domain, fields, all_companies=True)
        if not lines:
            logger.warning("Aucune ligne de vente extraite")
            return pd.DataFrame()

        logger.info(f"{len(lines)} lignes extraites — enrichissement en cours...")

        move_ids    = list({l["move_id"][0]    for l in lines if l.get("move_id")})
        partner_ids = list({l["partner_id"][0]  for l in lines if l.get("partner_id")})
        product_ids = list({l["product_id"][0]  for l in lines if l.get("product_id")})

        moves    = self._get_moves(move_ids)
        partners = self._get_partners_detail(partner_ids)
        products = self._get_products_detail(product_ids)

        rows = []
        for line in lines:
            move    = moves.get(line["move_id"][0], {})       if line.get("move_id")    else {}
            partner = partners.get(line["partner_id"][0], {}) if line.get("partner_id") else {}
            product = products.get(line["product_id"][0], {}) if line.get("product_id") else {}

            company = move.get("company_id")
            country = partner.get("country_id")

            rows.append({
                "id_ligne":               str(line["id"]),
                "ref_partenaire":         partner.get("ref") or "",
                "numero_facture":         move.get("name") or "",
                "date_facturation":       move.get("invoice_date") or "",
                "pays":                   (country[1] if isinstance(country, list) else ""),
                "societe":                (company[1] if isinstance(company, list) else ""),
                "partenaire":             partner.get("name") or "",
                "etiquettes_analytiques": partner.get("etiquettes_str") or "",
                "categorie_produit":      product.get("categorie_str") or "",
                "ean":                    product.get("barcode") or "",
                "produit_raw":            product.get("produit_raw") or "",
                "quantite_raw":           str(line.get("quantity") or 0),
                "cout_produit_raw":       str(product.get("standard_price") or 0),
                "prix_unitaire_raw":      str(line.get("price_unit") or 0),
                "remise_raw":             str(line.get("discount") or 0),
                "credit_raw":             str(line.get("credit") or 0),
                "debit_raw":              str(line.get("debit") or 0),
                "comptes_analytiques":    str(line.get("analytic_distribution") or ""),
                "reference":              move.get("ref") or "",
                "journal":                (move["journal_id"][1] if isinstance(move.get("journal_id"), list) else ""),
            })

        df = pd.DataFrame(rows)
        logger.info(f"DataFrame ventes prêt : {len(df)} lignes, {len(df.columns)} colonnes")
        return df

    def get_charges_as_df(self, date_from: str = None) -> pd.DataFrame:
        """
        Extrait les charges comptables (comptes classe 6) depuis Odoo.
        Interroge directement la société mère (VANDROMME) qui porte toutes les charges
        du groupe (DROM + AFRIQUE + GROUPE). Le filtre de périmètre est appliqué
        dans transform/charges.py via les codes analytiques A - DROM / A - AFRIQUE…
        """
        if date_from is None:
            date_from = "2025-01-01"

        logger.info(f"Extraction charges API depuis {date_from}...")

        # Société cible : VANDROMME (mère) si trouvée, sinon fallback filiales DROM
        if self.mere_company_id:
            cids_charges = [self.mere_company_id]
        elif self.drom_company_ids:
            logger.warning("Société mère non trouvée — interrogation des filiales DROM (peut retourner 0 charge)")
            cids_charges = self.drom_company_ids
        else:
            logger.error("Aucune société cible pour les charges")
            return pd.DataFrame()

        domain = [
            ["account_id.code", "=like", "6%"],
            ["move_id.journal_id.type", "in", ["purchase", "bank", "cash"]],
            ["move_id.date", ">=", date_from],
            ["move_id.state", "=", "posted"],
        ]
        fields = [
            "id", "move_id", "account_id", "partner_id",
            "name", "debit", "credit", "amount_currency",
            "analytic_distribution", "company_id",
        ]

        lines: list = []
        for cid in cids_charges:
            batch = self._search_read(
                "account.move.line", domain, fields,
                all_companies=False,
                context_override={"allowed_company_ids": [cid]},
            )
            logger.info(f"  Société id={cid} : {len(batch)} lignes classe 6")
            lines.extend(batch)

        if not lines:
            logger.warning("Aucune charge extraite")
            return pd.DataFrame()

        logger.info(f"{len(lines)} lignes de charges au total — enrichissement en cours...")

        # ── Mouvements ────────────────────────────────────────────────
        move_ids = list({l["move_id"][0] for l in lines if l.get("move_id")})
        moves_raw = self._search_read(
            "account.move",
            [["id", "in", move_ids]],
            ["id", "name", "date", "journal_id", "ref"]
        )
        moves = {m["id"]: m for m in moves_raw}

        # ── Partenaires + étiquettes analytiques ──────────────────────
        partner_ids = list({l["partner_id"][0] for l in lines if l.get("partner_id")})
        if partner_ids:
            partners_raw = self._search_read(
                "res.partner",
                [["id", "in", partner_ids]],
                ["id", "name", "country_id", "category_id"]
            )
            # Résoudre les noms d'étiquettes analytiques en un seul appel
            all_tag_ids = list({tid for p in partners_raw for tid in (p.get("category_id") or [])})
            if all_tag_ids:
                tags_raw = self._search_read(
                    "res.partner.category",
                    [["id", "in", all_tag_ids]],
                    ["id", "name"]
                )
                tag_names = {t["id"]: t["name"] for t in tags_raw}
            else:
                tag_names = {}
            for p in partners_raw:
                p["etiquettes_str"] = ", ".join(
                    tag_names[tid] for tid in (p.get("category_id") or []) if tid in tag_names
                )
            partners = {p["id"]: p for p in partners_raw}
        else:
            partners = {}

        # ── Résolution des IDs analytiques → noms (A - DROM, B - GUADELOUPE…) ──
        all_analytic_ids = set()
        for line in lines:
            dist = line.get("analytic_distribution")
            if isinstance(dist, dict):
                for key in dist:
                    for aid in str(key).split(","):
                        try:
                            all_analytic_ids.add(int(aid.strip()))
                        except ValueError:
                            pass
        if all_analytic_ids:
            analytics_raw = self._search_read(
                "account.analytic.account",
                [["id", "in", list(all_analytic_ids)]],
                ["id", "name"],
                all_companies=True
            )
            analytics_map = {a["id"]: a["name"] for a in analytics_raw}
            logger.info(f"  {len(analytics_map)} comptes analytiques résolus")
        else:
            analytics_map = {}

        def _resolve_analytic(dist) -> str:
            """Reconstitue 'A - DROM, B - GUADELOUPE, C - FRAIS RH' depuis le dict Odoo."""
            if not isinstance(dist, dict) or not analytics_map:
                return str(dist or "")
            noms = []
            for key in dist:
                for aid in str(key).split(","):
                    try:
                        name = analytics_map.get(int(aid.strip()), "")
                        if name:
                            noms.append(name)
                    except ValueError:
                        pass
            return ", ".join(dict.fromkeys(noms))  # dédupliqué, ordre conservé

        rows = []
        for line in lines:
            move    = moves.get(line["move_id"][0], {})       if line.get("move_id")    else {}
            partner = partners.get(line["partner_id"][0], {}) if line.get("partner_id") else {}

            account = line.get("account_id")
            company = line.get("company_id")
            journal = move.get("journal_id")
            country = partner.get("country_id")

            rows.append({
                "date_charge":           move.get("date") or "",
                "societe":               (company[1] if isinstance(company, list) else ""),
                "numero_piece":          move.get("name") or "",
                "numero_facture":        move.get("ref") or "",
                "compte_comptable":      (account[1] if isinstance(account, list) else ""),
                "partenaire":            partner.get("name") or "",
                "libelle":               line.get("name") or "",
                "debit_raw":             str(line.get("debit") or 0),
                "credit_raw":            str(line.get("credit") or 0),
                "montant_devise_raw":    str(line.get("amount_currency") or 0),
                "journal":               (journal[1] if isinstance(journal, list) else ""),
                "analytique_raw":        _resolve_analytic(line.get("analytic_distribution")),
                "etiquettes_analytiques": partner.get("etiquettes_str") or "",
                "pays":                  (country[1] if isinstance(country, list) else ""),
            })

        df = pd.DataFrame(rows)
        logger.info(f"DataFrame charges prêt : {len(df)} lignes, {len(df.columns)} colonnes")
        return df

    def get_catalogue_produits_as_df(self) -> pd.DataFrame:
        """
        Extrait le CATALOGUE COMPLET des produits (tous les produits vendables),
        pas seulement ceux qui ont été vendus. Sert à calculer les « produits non
        vendus » et le total catalogue dans Power BI.

        Colonnes : code_produit, nom_produit, ean, categorie_produit (labo/gamme),
        cout_produit, prix_vente, statut.
        """
        logger.info("Extraction catalogue produits (tous produits vendables)...")

        products = self._search_read(
            "product.product",
            [["sale_ok", "=", True]],
            ["id", "name", "default_code", "barcode", "categ_id",
             "standard_price", "list_price", "active"],
            all_companies=True,
        )
        if not products:
            logger.warning("Aucun produit dans le catalogue")
            return pd.DataFrame()

        # Chemin complet des catégories (Distribution / BIODERMA / ATODERM)
        all_categ_ids = list({p["categ_id"][0] for p in products if p.get("categ_id")})
        categ_names = {}
        if all_categ_ids:
            categs = self._search_read(
                "product.category",
                [["id", "in", all_categ_ids]],
                ["id", "complete_name"],
            )
            categ_names = {c["id"]: c["complete_name"] for c in categs}

        rows = []
        for p in products:
            categ = p.get("categ_id")
            rows.append({
                "code_produit":      p.get("default_code") or "",
                "nom_produit":       p.get("name") or "",
                "ean":               p.get("barcode") or "",
                "categorie_produit": categ_names.get(categ[0], "") if categ else "",
                "cout_produit":      p.get("standard_price") or 0,
                "prix_vente":        p.get("list_price") or 0,
                "statut":            "Actif" if p.get("active") else "Archivé",
            })

        df = pd.DataFrame(rows)
        logger.info(f"Catalogue produits prêt : {len(df)} produits")
        return df

