# transform/charges.py
# ─────────────────────────────────────────────────────────────
# Nettoyage, structuration et ventilation de la table F_Charges
# Périmètre : VPMI DROM (Guadeloupe, Martinique, Guyane)
#
# Règles métier implémentées (source : REGLES_COMPTA_ANALYTIQUE) :
#   - Clé A : 42,5 % DROM-AFRIK / 42,5 % DROM / 10 % WCB / 5 % VANIBEL
#   - Clé B : 50 % DROM-AFRIK / 50 % DROM  (frais bancaires, juridiques…)
#   - Imputation directe : achats marchandises par laboratoire (pas de ventilation)
#   - Direct  : charge rattachée à un territoire DROM spécifique
#   - Indirect: charge commune (GROUPE / REGION / TOUT PAYS)
# ─────────────────────────────────────────────────────────────

from __future__ import annotations

import re

import pandas as pd

from config.utils import get_logger, normalize_amount, normaliser_ordre_analytique, normaliser_valeur_analytique

logger = get_logger("transform.charges")


# ══════════════════════════════════════════════════════════════
# 1. RÉFÉRENTIELS MÉTIER
# ══════════════════════════════════════════════════════════════

# -- 1a. Mapping type de charge depuis la partie C du code analytique --------

TYPE_ANALYTIQUE_C: dict[str, str] = {
    # Achats / Distribution
    "ACHAT DE MARCHANDISE":  "Achats / Distribution",
    "ACHAT MARCHANDISE":     "Achats / Distribution",
    "PHARMACIE":             "Achats / Distribution",
    "GROSSISTE":             "Achats / Distribution",
    "GROSSISTES":            "Achats / Distribution",
    "DISTRIBUTEURS":         "Achats / Distribution",
    "GD EXPORT":             "Achats / Distribution",
    "WCBI":                  "Achats / Distribution",
    "GMS":                   "Achats / Distribution",
    "ECOMMERCE":             "Achats / Distribution",
    "BOUTIQUE BEAUTE":       "Achats / Distribution",
    "BOUTIQUE BB":           "Achats / Distribution",
    "GROUPEMENT PHIE":       "Achats / Distribution",
    "COM LABORATOIRE":       "Achats / Distribution",
    "HOPITAL CLINIQUE":      "Achats / Distribution",
    # Transport / Logistique
    "TRANSPORT":             "Transport / Logistique",
    "FRAIS DE TRANSPORT":    "Transport / Logistique",
    # Voyages et frais véhicule : postes distincts (alignés sur le CR du comptable),
    # même si la clé reste A (gérée par _cle_repartition_regles)
    "VOYAGE":                "Voyages / Déplacements",
    "FRAIS VEHICULE":        "Frais véhicule",
    "FRAIS DEPOT EXTERNE":   "Logistique / Dépôt",
    # Marketing / Trade
    "AGENCE PROMO":          "Marketing / Trade",
    "CHARGE MARKETING":      "Marketing / Trade",
    "FRAIS DE COM":          "Marketing / Trade",
    # Charges RH
    "FRAIS RH":              "Charges RH",
    "SALAIRE":               "Charges RH",
    # Frais généraux
    "FRAIS FONCTIONNEMENT":  "Frais généraux",
    "FRAIS JURIDIQUE":       "Frais généraux",
    "HONORAIRES":            "Frais généraux",
    "FRAIS TRANSPORT":       "Transport / Logistique",  # alias sans "DE"
    "ASSURANCE":             "Frais généraux",
    "LOYERS":                "Frais généraux",
    "LOYER":                 "Frais généraux",
    "TELEPHONE":             "Frais généraux",
    "AUTRES CHARGES":        "Frais généraux",
    "FRAIS DE BOUCHE":       "Frais de représentation",
    "DONS":                  "Frais de représentation",
    # Charges financières
    "FINANCEMENT CREDIT":    "Charges financières",
    "FRAIS BANCAIRE":        "Charges financières",
    # Charges fiscales
    "IMPOT":                 "Charges fiscales",
}

# -- 1b. Fallback sur préfixe compte comptable PCG ----------------------------

TYPE_COMPTE_PREFIXE: dict[str, str] = {
    "607": "Achats / Distribution",
    "609": "Achats / Distribution",
    "602": "Achats / Distribution",
    "606": "Frais généraux",
    "611": "Frais généraux",
    "613": "Frais généraux",
    "615": "Frais généraux",
    "616": "Frais généraux",
    "622": "Frais généraux",
    "623": "Marketing / Trade",
    "626": "Frais généraux",
    "628": "Frais généraux",
    "624": "Transport / Logistique",
    "625": "Transport / Logistique",
    "627": "Charges financières",
    "631": "Charges fiscales",
    "641": "Charges RH",
    "645": "Charges RH",
}

# -- 1c. Fallback sur mots-clés dans le nom de compte (IFRS / anglais Odoo) --

TYPE_COMPTE_KEYWORDS: dict[str, str] = {
    "purchase of goods":               "Achats / Distribution",
    "purchase":                        "Achats / Distribution",
    "transport on sales":              "Transport / Logistique",
    "travels and journeys":            "Transport / Logistique",
    "missions":                        "Transport / Logistique",
    "salaries":                        "Charges RH",
    "emoluments":                      "Charges RH",
    "salaire":                         "Charges RH",
    "announcements and advertisements":"Marketing / Trade",
    "marketing":                       "Marketing / Trade",
    "advertising":                     "Marketing / Trade",
    "bank charges":                    "Charges financières",
    "services bancaires":              "Charges financières",
    "financial":                       "Charges financières",
    "deductible vat":                  "Charges fiscales",
    "vat due":                         "Charges fiscales",
    "impot":                           "Charges fiscales",
    "tax":                             "Charges fiscales",
    "fees":                            "Frais généraux",
    "miscellaneous":                   "Frais généraux",
    "postal":                          "Frais généraux",
    "telecommunication":               "Frais généraux",
    "rental":                          "Frais généraux",
    "maintenance":                     "Frais généraux",
    "supplies":                        "Frais généraux",
    "legal":                           "Frais généraux",
    "subcontracting":                  "Frais généraux",
    "sundry":                          "Frais généraux",
}

# -- 1d. Types CLIENT ne devant pas apparaître comme nature de charge (niveau C)
# Source : Section 6.1 du process — C doit être une nature, pas un type client
_C_TYPES_CLIENT: frozenset[str] = frozenset({
    "PHARMACIE", "GROSSISTES", "GROSSISTE", "DISTRIBUTEURS", "DISTRIBUTEUR",
    "GMS", "ECOMMERCE", "E-COMMERCE", "BOUTIQUE BB", "BOUTIQUE BEAUTE",
    "HOPITAL CLINIQUE", "GROUPEMENT PHIE", "COM LABORATOIRE", "GD EXPORT",
    "WCBI",
})

# -- 1e. Natures de charge qui doivent porter E-SERVICE LOGISTIQUE (§6.3) ------
# Toute charge de dépôt ou de transport sans service logistique identifié
# empêche le calcul fiable du coût logistique DROM.
_C_REQUIERT_SERVICE_LOG: frozenset[str] = frozenset({
    "FRAIS DEPOT EXTERNE", "TRANSPORT", "FRAIS TRANSPORT", "FRAIS DE TRANSPORT",
})

# -- 1f. Mapping service interne depuis partie E --------------------------------
_SERVICE_MAP: dict[str, str] = {
    "SERVICE ADV":          "ADV",
    "ADV":                  "ADV",
    "SERVICE LOGISTIQUE":   "Logistique",
    "LOGISTIQUE":           "Logistique",
    "SERVICE COMMERCIAL":   "Commercial",
    "COMMERCIAL":           "Commercial",
    "SERVICE DIRECTION":    "Direction",
    "DIRECTION":            "Direction",
    "SERVICE MARKETING":    "Marketing",
    "MARKETING":            "Marketing",
    "SERVICE INFORMATIQUE": "Informatique",
    "INFORMATIQUE":         "Informatique",
    "ADMINISTRATIF":        "Administratif",
    "SERVICE FINANCE":      "Finance",
    "FINANCE":              "Finance",
}


def _normaliser_service(partie_e: str) -> str:
    """Traduit la partie E (SERVICE LOGISTIQUE…) en libellé court."""
    if not isinstance(partie_e, str) or not partie_e.strip():
        return ""
    upper = partie_e.strip().upper()
    return _SERVICE_MAP.get(upper, partie_e.strip().title())


# -- 1d. Laboratoires à imputation directe (pas de clé de répartition) --------
# Source : onglet REGLES REPARTITION GROUPE — lignes sans TX renseigné

LABOS_IMPUTATION_DIRECTE: frozenset[str] = frozenset({
    "3 CHENES", "3CHENES", "LES TROIS CHENES",
    "AUTRES LABOS", "AUTRE LABO",
    "BABYBIO", "BABY BIO", "VITAGERMIE",
    "BEAUTE INSOLENTE",
    "BIODERMA", "NAOS",
    "BIOLANE", "HAVEA",
    "BLOOM UP",
    "CALMOSINE",
    "CANDES", "COSMEPHARMA",
    "CUMLAUDE", "CUMLAUDE LAB", "DERMOFAM",
    "DODIE", "HEALTH & HAPPINESS",
    "ERIC FAVRE",
    "EUROMEDIS",
    "GUM", "SUNSTAR",
    "LSL", "LES SECRETS DE LOLY",
    "LUXEOL",
    "NESTLE", "NESTLE FRANCE",
    "NUBIANCE",
    "RILASTIL", "GANASSINI",
    "ROCHE", "PLANETPHARMA",
    "SECUMED",
    "THUASNE",
    "TROIKA",
    "VITAVEA",
    "VPMI",
    "WAAM", "SAS DIECE",
})

# -- 1e. Clés de répartition groupe (périmètre DROM) --------------------------
# Pour le tableau de bord DROM, seule la quote-part DROM est retenue.
# Les autres entités (AFRIK, WCB, VANIBEL) sont affichées à titre indicatif.

# Clé A : charges générales ventilées entre les 4 entités
CLES_REPARTITION: dict[str, dict[str, float]] = {
    "A": {
        "tx_vpmi_drom":  0.425,
        "tx_vpmi_afrik": 0.425,
        "tx_wcb":        0.100,
        "tx_vanibel":    0.050,
    },
    # Clé B : 50/50 entre DROM et AFRIK (bancaire, juridique, impôt, transport, frais de com)
    "B": {
        "tx_vpmi_drom":  0.500,
        "tx_vpmi_afrik": 0.500,
        "tx_wcb":        0.000,
        "tx_vanibel":    0.000,
    },
    # Imputation directe : 100 % sur l'entité de la ligne
    "DIRECT": {
        "tx_vpmi_drom":  1.000,
        "tx_vpmi_afrik": 0.000,
        "tx_wcb":        0.000,
        "tx_vanibel":    0.000,
    },
}

# Mapping type_charge → clé de répartition applicable
# Source : onglet REGLES REPARTITION GROUPE
TYPE_CHARGE_VERS_CLE: dict[str, str] = {
    "Achats / Distribution":    "DIRECT",   # imputation directe par labo
    "Transport / Logistique":   "B",
    "Voyages / Déplacements":   "A",        # voyages : clé A (situation 1)
    "Frais véhicule":           "A",        # carburant/véhicule : clé A (situation 1)
    "Logistique / Dépôt":       "A",
    "Marketing / Trade":        "B",
    "Charges RH":               "A",
    "Frais généraux":           "A",
    "Frais de représentation":  "A",
    "Charges financières":      "B",
    "Charges fiscales":         "B",
    "À qualifier":              "A",        # clé prudente par défaut
}

# Surcharges spécifiques pour certaines sous-catégories (partie C)
# Quelques C ont une clé différente de celle de leur type_charge
CLE_OVERRIDE_PAR_C: dict[str, str] = {
    "FRAIS JURIDIQUE":    "B",
    "HONORAIRES":         "B",
    "FRAIS DE COM":       "B",
    "IMPOT":              "B",
    "FRAIS BANCAIRE":     "B",
    "FINANCEMENT CREDIT": "B",
    "TRANSPORT":          "B",
    "FRAIS DE TRANSPORT": "B",
    # RH - salaire direction → 50/50
    "SALAIRE DIRECTION":  "B",
}


# ══════════════════════════════════════════════════════════════
# 2. FONCTIONS INTERNES
# ══════════════════════════════════════════════════════════════

def _extraire_partie(analytique: str, lettre: str) -> str | None:
    """Extrait la valeur associée à la lettre X dans 'X - VALEUR'."""
    if not isinstance(analytique, str):
        return None
    pattern = rf'\b{lettre}\s*-\s*([^,]+)'
    m = re.search(pattern, analytique, flags=re.IGNORECASE)
    return m.group(1).strip().upper() if m else None


def _detecter_type_charge(analytique: str, compte: str) -> str:
    """
    Déduit le type de charge :
      1. Partie C du code analytique
      2. Chaîne analytique complète
      3. Préfixe numérique du compte (PCG)
      4. Mots-clés dans le nom du compte (IFRS/anglais)
    """
    # 1 — Partie C
    partie_c = _extraire_partie(analytique, "C")
    if partie_c:
        for keyword, type_charge in TYPE_ANALYTIQUE_C.items():
            if keyword in partie_c:
                return type_charge

    # 2 — Chaîne complète
    if isinstance(analytique, str):
        upper = analytique.upper()
        for keyword, type_charge in TYPE_ANALYTIQUE_C.items():
            if keyword in upper:
                return type_charge

    # 3 — Préfixe PCG
    if isinstance(compte, str):
        m = re.match(r"(\d{3})", compte.strip())
        if m and m.group(1) in TYPE_COMPTE_PREFIXE:
            return TYPE_COMPTE_PREFIXE[m.group(1)]

        # 4 — Mots-clés IFRS
        compte_lower = compte.lower()
        for keyword, type_charge in TYPE_COMPTE_KEYWORDS.items():
            if keyword in compte_lower:
                return type_charge

    return "À qualifier"


# Natures (niveau C) dont la clé est fixe selon les RÈGLES OFFICIELLES
# (Régles.txt + regle_rep.csv — situations 1, 2 et 3)
_C_CLE_A: frozenset[str] = frozenset({
    "ASSURANCE", "AUTRES CHARGES", "DONS", "FRAIS DE BOUCHE",
    "FRAIS VEHICULE", "VOYAGE", "LOYERS", "LOYER",
})
_C_CLE_B: frozenset[str] = frozenset({
    "FRAIS BANCAIRE", "FRAIS DE COM", "FRAIS DE TRANSPORT", "TRANSPORT",
    "FRAIS JURIDIQUE", "HONORAIRES", "IMPOT",
})


def _cle_repartition_regles(
    type_charge: str,
    partie_a: str,
    partie_c: str,
    partie_d: str,
    partie_e: str,
) -> str:
    """
    Retourne la clé de répartition ('A', 'B' ou 'DIRECT') selon les règles
    officielles VPMI (situations 1/2/3).

    - Situation 3 (DIRECT) : uniquement les ACHAT DE MARCHANDISE — la charge
      suit ensuite l'entité de la zone A (voir _appliquer_repartition).
    - Situation 1 (A : 42,5/42,5/10/5) : dépenses communes du quotidien.
    - Situation 2 (B : 50/50) : bancaire, juridique, impôts, transport, com,
      charges sociales, crédit bancaire.

    Le niveau D (et parfois E) raffine la clé là où une même nature C se
    répartit différemment (ex : FINANCEMENT CREDIT, FRAIS RH, FRAIS FONCTIONNEMENT).
    """
    c = str(partie_c or "").strip().upper()
    d = str(partie_d or "").strip().upper()
    e = str(partie_e or "").strip().upper()

    # Situation 3 — imputation directe : seulement les achats de marchandise
    if "ACHAT DE MARCHANDISE" in c or "ACHAT MARCHANDISE" in c:
        return "DIRECT"

    if c in _C_CLE_A:
        return "A"
    if c in _C_CLE_B:
        return "B"

    # FINANCEMENT CREDIT : A sauf crédit bancaire → B
    if c == "FINANCEMENT CREDIT":
        return "B" if "CREDIT BANCAIRE" in d else "A"

    # FRAIS FONCTIONNEMENT : A sauf frais postaux / expert-comptable → B
    if c == "FRAIS FONCTIONNEMENT":
        return "B" if ("FRAIS POSTAUX" in d or "EXPERT COMPTABLE" in d) else "A"

    # FRAIS RH : A sauf mutuelle / charges sociales / salaire direction → B
    if c == "FRAIS RH":
        if "AG2R" in d or "MUTUELLE" in d or "CHARGE SOCIAL" in d:
            return "B"
        if "SALAIRE" in d and "DIRECTION" in e:
            return "B"
        return "A"

    # Nature non couverte explicitement par les règles → repli par type_charge
    return TYPE_CHARGE_VERS_CLE.get(type_charge, "A")


def _normaliser_partie_c(partie_c: str) -> str:
    """Transforme 'LOYER' → 'Loyer', 'FRAIS JURIDIQUE' → 'Frais juridiques'."""
    _MAP = {
        "LOYER":               "Loyer",
        "LOYERS":              "Loyer",
        "TELEPHONE":           "Téléphone",
        "ASSURANCE":           "Assurance",
        "TRANSPORT":           "Transport",
        "FRAIS DE TRANSPORT":  "Transport",
        "VOYAGE":              "Voyages / Missions",
        "FRAIS VEHICULE":      "Frais véhicule",
        "FRAIS JURIDIQUE":     "Frais juridiques",
        "HONORAIRES":          "Honoraires",
        "FRAIS TRANSPORT":     "Transport",
        "FRAIS BANCAIRE":      "Frais bancaires",
        "FINANCEMENT CREDIT":  "Crédit / Financement",
        "FRAIS RH":            "Frais RH",
        "SALAIRE":             "Salaires",
        "SALAIRE DIRECTION":   "Salaires direction",
        "FRAIS FONCTIONNEMENT":"Frais de fonctionnement",
        "AUTRES CHARGES":      "Autres charges",
        "FRAIS DE BOUCHE":     "Frais de représentation",
        "DONS":                "Dons",
        "IMPOT":               "Impôts / Taxes",
        "AGENCE PROMO":        "Agence promo",
        "CHARGE MARKETING":    "Marketing",
        "FRAIS DE COM":        "Communication",
        "FRAIS DEPOT EXTERNE": "Dépôt externe",
        "PHARMACIE":           "Pharmacie",
        "GROSSISTE":           "Grossiste",
        "GROSSISTES":          "Grossiste",
        "DISTRIBUTEURS":       "Distributeurs",
        "GMS":                 "GMS",
        "ECOMMERCE":           "E-commerce",
        "WCBI":                "WCBI",
        "BOUTIQUE BEAUTE":     "Boutique beauté",
        "BOUTIQUE BB":         "Boutique beauté",
        "GROUPEMENT PHIE":     "Groupement pharmacie",
        "COM LABORATOIRE":     "Commission laboratoire",
        "HOPITAL CLINIQUE":    "Hôpital / Clinique",
        "GD EXPORT":           "GD Export",
        "ACHAT DE MARCHANDISE":"Achat de marchandise",
        "ACHAT MARCHANDISE":   "Achat de marchandise",
    }
    if not partie_c:
        return ""
    return _MAP.get(partie_c.strip().upper(), partie_c.strip().title())


_LIBELLE_COMPTE_FR: dict[str, str] = {
    # Achats
    "purchase of goods":                                    "Achats de marchandises",
    "purchase":                                             "Achats",
    "discounts, rebates":                                   "Remises sur achats",
    # Charges externes
    "general subcontracting":                               "Sous-traitance",
    "maintenance and repairs on movable":                   "Entretien biens meubles",
    "maintenance and repairs on real":                      "Entretien immeubles",
    "maintenance and minor equipment":                      "Entretien / Petit matériel",
    "movable property rental":                              "Location mobilière",
    "real property rental":                                 "Location immobilière",
    "rental":                                               "Location",
    "comprehensive risk":                                   "Assurance tous risques",
    "insurance":                                            "Assurance",
    "remuneration of intermediaries":                       "Honoraires / Intermédiaires",
    "legal and litigation":                                 "Frais juridiques",
    "fees":                                                 "Honoraires",
    "administrative supplies":                              "Fournitures de bureau",
    "non-inventoriable supplies":                           "Fournitures non stockables",
    "postal and telecommunication":                         "Frais télécom / Courrier",
    "telecommunication":                                    "Télécom",
    "transport on sales":                                   "Transport sur ventes",
    "travels and journeys":                                 "Voyages / Déplacements",
    "missions":                                             "Frais de mission",
    "sales commission and brokerage":                       "Commissions sur ventes",
    "announcements and advertisements":                     "Publicité / Communication",
    "advertising":                                          "Publicité",
    "miscellaneous":                                        "Divers",
    "sundry assistance":                                    "Contributions / Subventions",
    # Frais financiers
    "bank charges":                                         "Frais bancaires",
    "services bancaires":                                   "Services bancaires",
    "loans and similar debts":                              "Emprunts / Financement",
    "financial":                                            "Charges financières",
    # RH
    "salaries, emoluments":                                 "Salaires",
    "salaries":                                             "Salaires",
    "social security collection office":                    "Cotisations URSSAF",
    "other taxes and similar payments on remuneration":     "Taxes sur rémunérations",
    # Impôts
    "other taxes":                                          "Autres impôts et taxes",
    "deductible vat":                                       "TVA déductible",
}


def _extraire_libelle_compte(compte: str) -> str:
    """Extrait le libellé du compte et le traduit si nécessaire."""
    if not isinstance(compte, str) or compte in ("", "À qualifier"):
        return ""
    m = re.match(r"^\d+\s*[-–]?\s*(.+)", compte.strip())
    libelle = m.group(1).strip() if m else compte.strip()

    lower = libelle.lower()
    for keyword, traduction in _LIBELLE_COMPTE_FR.items():
        if keyword in lower:
            return traduction

    return libelle


def _extraire_territoire_charge(row: pd.Series) -> str:
    """Territoire depuis les noms de comptes analytiques résolus ou le pays partenaire."""
    analytique = str(row.get("analytique_raw", "")).upper()

    # Recherche directe des noms de territoire dans les comptes analytiques résolus
    if "GUYANE" in analytique:
        return "Guyane française"
    if "MARTINIQUE" in analytique:
        return "Martinique"
    if "GUADELOUPE" in analytique:
        return "Guadeloupe"

    # Fallback sur le pays du partenaire
    pays = str(row.get("pays", ""))
    if "Guadeloupe" in pays:
        return "Guadeloupe"
    if "Martinique" in pays:
        return "Martinique"
    if "Guyane" in pays:
        return "Guyane française"

    return "DROM commun"


def _appliquer_repartition(
    montant: float,
    cle: str,
    zone_a: str = "",
) -> dict[str, float]:
    """
    Calcule les montants ventilés selon la clé de répartition.
    Retourne un dict avec les 4 quotes-parts + la quote-part DROM (principal).

    Imputation directe (situation 3 des règles) : « chacun paie ce qu'il a
    commandé » → la charge suit l'entité de la zone A (DROM, AFRIK).
    Un achat sans zone identifiée (GROUPE ou vide) n'est pas une commande
    nominative → il est exclu du périmètre DROM (montant_drom = 0).
    """
    if cle == "DIRECT":
        z = str(zone_a or "").strip().upper()
        if z == "DROM":
            return {"montant_drom": round(montant, 2), "montant_afrik": 0.0,
                    "montant_wcb": 0.0, "montant_vanibel": 0.0, "tx_vpmi_drom": 1.0}
        if z in ("AFRIQUE", "AFRIK"):
            return {"montant_drom": 0.0, "montant_afrik": round(montant, 2),
                    "montant_wcb": 0.0, "montant_vanibel": 0.0, "tx_vpmi_drom": 0.0}
        # GROUPE ou zone absente : commande non nominative → hors périmètre DROM
        return {"montant_drom": 0.0, "montant_afrik": 0.0,
                "montant_wcb": 0.0, "montant_vanibel": 0.0, "tx_vpmi_drom": 0.0}

    taux = CLES_REPARTITION.get(cle, CLES_REPARTITION["A"])
    return {
        "montant_drom":  round(montant * taux["tx_vpmi_drom"],  2),
        "montant_afrik": round(montant * taux["tx_vpmi_afrik"], 2),
        "montant_wcb":   round(montant * taux["tx_wcb"],        2),
        "montant_vanibel":round(montant * taux["tx_vanibel"],   2),
        "tx_vpmi_drom":  taux["tx_vpmi_drom"],
    }


# ══════════════════════════════════════════════════════════════
# 2b. HELPER ANOMALIES — schéma enrichi compatible Journal_Anomalies
# ══════════════════════════════════════════════════════════════

def _anomalie_charge(
    row: pd.Series,
    message: str,
    criticite: str,
    colonne_odoo: str = "",
    action_odoo: str = "",
    valeur_actuelle: str = "",
    valeur_attendue: str = "",
    statut: str = "À corriger dans Odoo",
) -> dict:
    date_val = row.get("date_charge")
    try:
        date_str = str(date_val)[:10] if pd.notna(date_val) else ""
    except Exception:
        date_str = ""
    return {
        "source":          "F_Charges",
        "criticite":       criticite,
        "statut":          statut,
        "societe":         row.get("societe", ""),
        "numero_facture":  row.get("numero_piece", ""),   # pièce Odoo (ex: BILL/2025/00042)
        "ref_externe":     row.get("numero_facture", ""), # référence facture fournisseur
        "date":            date_str,
        "partenaire":      row.get("partenaire", ""),
        "ref_partenaire":  "",
        "produit":         row.get("libelle", "") or row.get("compte_comptable", ""),
        "compte_comptable":row.get("compte_comptable", ""),
        "analytique":      row.get("analytique_raw", ""),
        "territoire":      row.get("territoire", ""),
        "montant":         round(float(row.get("montant_charge", 0) or 0), 2),
        "montant_drom":    round(float(row.get("montant_drom", 0) or 0), 2),
        "colonne_odoo":    colonne_odoo,
        "anomalie":        message,
        "valeur_actuelle": valeur_actuelle,
        "valeur_attendue": valeur_attendue,
        "action_odoo":     action_odoo,
        "id_ligne":        row.get("numero_piece", ""),
    }


# ══════════════════════════════════════════════════════════════
# 3. TRANSFORMATION PRINCIPALE
# ══════════════════════════════════════════════════════════════

def transform_charges(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Nettoie, structure et ventile la table des charges.

    Colonnes clés ajoutées :
      - type_charge        : catégorie métier (Achats, RH, Marketing…)
      - territoire         : Guadeloupe / Martinique / Guyane française / DROM commun
      - direct_indirect    : Direct (territoire spécifique) | Indirect (commun)
      - cle_repartition    : A | B | DIRECT
      - montant_charge     : montant total de la ligne
      - montant_drom       : quote-part DROM après ventilation
      - montant_afrik      : quote-part AFRIK (info, hors périmètre tableau de bord)
      - montant_wcb        : quote-part WCB
      - montant_vanibel    : quote-part VANIBEL
      - tx_vpmi_drom       : taux appliqué (0.425 / 0.500 / 1.000)
      - partie_c / partie_d / partie_e : niveaux hiérarchiques extraits

    Retourne :
        df_clean     : F_Charges structurée
        df_anomalies : lignes problématiques (type non identifié, montant nul…)
    """
    logger.info(f"Transformation charges — {len(df)} lignes en entrée")
    anomalies: list[dict] = []

    # ── 1. Dates ──────────────────────────────────────────────
    df["date_charge"] = pd.to_datetime(df["date_charge"], errors="coerce")
    df["mois"]        = df["date_charge"].dt.month
    df["annee"]       = df["date_charge"].dt.year
    df["trimestre"]   = df["date_charge"].dt.quarter.apply(
        lambda q: f"T{int(q)}" if pd.notna(q) else ""
    )

    # ── 2. Montants ───────────────────────────────────────────
    df["debit"]          = df["debit_raw"].apply(normalize_amount)
    df["credit"]         = df["credit_raw"].apply(normalize_amount)
    df["montant_devise"] = df["montant_devise_raw"].apply(normalize_amount)
    df["montant_charge"] = (df["debit"] - df["credit"]).round(2)

    # ── 3. Nettoyage colonnes texte ───────────────────────────
    for col in ["analytique_raw", "numero_facture", "partenaire", "libelle",
                "compte_comptable", "pays", "etiquettes_analytiques"]:
        if col in df.columns:
            df[col] = (
                df[col]
                .fillna("")
                .astype(str)
                .str.strip()
                .replace({"nan": "", "None": "", "False": ""})
            )
    if "etiquettes_analytiques" not in df.columns:
        df["etiquettes_analytiques"] = ""

    df["libelle"] = (
        df["libelle"]
        .replace("", pd.NA)
        .fillna(df.get("numero_facture", pd.Series("", index=df.index)).replace("", pd.NA))
        .fillna(df["numero_piece"])
        .fillna("")
    )
    df["compte_comptable"] = df["compte_comptable"].replace("", "À qualifier")
    df["pays"]             = df["pays"].replace("", "Non renseigné")
    if "numero_facture" not in df.columns:
        df["numero_facture"] = ""

    # ── 3b. Correction ordre analytique ──────────────────────
    # Les exports CSV Odoo peuvent retourner les niveaux dans n'importe quel
    # ordre (ex: C, B, A au lieu de A, B, C). On corrige avant tout parsing.
    orig_analytique = df["analytique_raw"].copy()
    df["analytique_raw"] = df["analytique_raw"].apply(
        lambda val: normaliser_ordre_analytique(val)[0]
    )
    mask_ordre_corrige = df["analytique_raw"] != orig_analytique
    if mask_ordre_corrige.any():
        logger.info(f"{mask_ordre_corrige.sum()} lignes charges avec ordre analytique corrigé")
        for _, row in df[mask_ordre_corrige].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"Ordre analytique corrigé : '{orig_analytique.loc[row.name]}'",
                "Info",
                colonne_odoo="Facture fournisseur > Comptes analytiques (ordre des niveaux)",
                action_odoo="Vérifier que les niveaux A→B→C→D→E sont dans le bon ordre dans Odoo",
                valeur_actuelle=orig_analytique.loc[row.name],
                valeur_attendue=row["analytique_raw"],
                statut="Corrigé automatiquement",
            ))

    # ── 3b-bis. Filtre journal : achats uniquement ───────────────
    # En API, ce filtre est déjà appliqué (journal_id.type="purchase").
    # En CSV, on filtre ici sur le nom du journal pour exclure OD et transferts.
    _JOURNAL_EXCLU_C = re.compile(
        r'\bOD\b|opérations? diverses?|interco|inter.?soc|transfert|transfer|'
        r'stock|inventaire|valorisation|ajustement|régularisation|extourne',
        re.IGNORECASE
    )
    if "journal" in df.columns:
        masque_exclu_c = df["journal"].apply(
            lambda j: bool(_JOURNAL_EXCLU_C.search(str(j))) if j else False
        )
        df_hors_journal_c = df[masque_exclu_c].copy()
        df = df[~masque_exclu_c].copy()
        if len(df_hors_journal_c) > 0:
            logger.warning(
                f"{len(df_hors_journal_c)} lignes charges exclues (journal non-achat : "
                f"{df_hors_journal_c['journal'].unique().tolist()})"
            )
            for _, row in df_hors_journal_c.iterrows():
                anomalies.append(_anomalie_charge(
                    row,
                    f"Ligne exclue — journal '{row.get('journal', '')}' n'est pas un journal d'achat (OD, transfert ou stock)",
                    "Info",
                    colonne_odoo="Écriture comptable > Journal",
                    action_odoo="Vérifier si cette ligne doit bien figurer dans les charges DROM (sinon normal)",
                    valeur_actuelle=row.get("journal", ""),
                    valeur_attendue="Journal Achats (type=purchase)",
                    statut="Exclu automatiquement",
                ))

    # ── 3c. Ancienne nomenclature (analytique sans préfixe A/B/C) ──
    # Charges avec analytique renseigné mais sans structure niveau (ex: "LOYER" seul)
    mask_sans_prefixe_c = (
        df["analytique_raw"].notna() &
        (df["analytique_raw"].str.strip() != "") &
        ~df["analytique_raw"].str.contains(r'\b[A-E]\s*-\s*', regex=True, na=False)
    )
    if mask_sans_prefixe_c.any():
        logger.warning(f"{mask_sans_prefixe_c.sum()} charges avec analytique sans préfixe A/B/C/D/E")
        for _, row in df[mask_sans_prefixe_c].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"Ancienne nomenclature — analytique '{row['analytique_raw']}' sans préfixe A-/B-/C-",
                "Avertissement",
                colonne_odoo="Facture fournisseur > Comptes analytiques",
                action_odoo="Saisir le code analytique avec la structure officielle : A - DROM, B - [TERRITOIRE], C - [NATURE]",
                valeur_actuelle=row.get("analytique_raw", ""),
                valeur_attendue="A - DROM, B - [TERRITOIRE], C - [NATURE]",
            ))

    # ── 3d. Multiples niveaux (même lettre présente plusieurs fois) ──
    def _doublons_niveaux(tag: str) -> str:
        if not isinstance(tag, str) or not tag.strip():
            return ""
        letters = re.findall(r'\b([A-E])\s*-\s*', tag)
        seen: set[str] = set()
        doublons: list[str] = []
        for l in letters:
            if l in seen:
                doublons.append(l)
            seen.add(l)
        return ", ".join(sorted(set(doublons)))

    df["_doublons_c"] = df["analytique_raw"].apply(_doublons_niveaux)
    mask_doublons_c = df["_doublons_c"] != ""
    if mask_doublons_c.any():
        logger.warning(f"{mask_doublons_c.sum()} charges avec niveaux analytiques en doublon")
        for _, row in df[mask_doublons_c].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"Niveaux en doublon : niveau(x) {row['_doublons_c']} présent(s) plusieurs fois dans l'analytique",
                "Avertissement",
                colonne_odoo=f"Facture fournisseur > Comptes analytiques (niveau(x) {row['_doublons_c']} en doublon)",
                action_odoo="Supprimer le compte analytique en doublon dans Odoo (garder un seul par niveau A/B/C/D/E)",
                valeur_actuelle=row.get("analytique_raw", ""),
                statut="À arbitrer",
            ))
    df = df.drop(columns=["_doublons_c"])

    # ── 4. Extraction hiérarchie analytique (A / B / C / D / E) ─
    df["partie_a"] = df["analytique_raw"].apply(
        lambda x: _extraire_partie(x, "A") or ""
    )
    df["partie_b"] = df["analytique_raw"].apply(
        lambda x: _extraire_partie(x, "B") or ""
    )
    df["partie_c"] = df["analytique_raw"].apply(
        lambda x: _extraire_partie(x, "C") or ""
    )
    df["partie_d"] = df["analytique_raw"].apply(
        lambda x: _extraire_partie(x, "D") or ""
    )
    df["partie_e"] = df["analytique_raw"].apply(
        lambda x: _extraire_partie(x, "E") or ""
    )

    # ── 5. Type de charge ─────────────────────────────────────
    df["type_charge"] = df.apply(
        lambda r: _detecter_type_charge(
            r.get("analytique_raw"), r.get("compte_comptable")
        ),
        axis=1,
    )

    # ── 5b. Type détaillé (partie C → nom compte → catégorie) ───
    df["type_charge_detail"] = df.apply(
        lambda r: (
            _normaliser_partie_c(r["partie_c"])
            or _extraire_libelle_compte(r.get("compte_comptable", ""))
            or r["type_charge"]
        ),
        axis=1,
    )

    # ── 5c. Service interne depuis niveau E ───────────────────
    df["service_interne"] = df["partie_e"].apply(_normaliser_service)

    # ── 6. Territoire & Direct / Indirect ─────────────────────
    df["territoire"] = df.apply(_extraire_territoire_charge, axis=1)
    df["direct_indirect"] = df["territoire"].apply(
        lambda t: "Direct"
        if t in ("Guadeloupe", "Martinique", "Guyane française")
        else "Indirect"
    )

    # ── 7. Clé de répartition (selon les règles officielles) ──
    df["cle_repartition"] = df.apply(
        lambda r: _cle_repartition_regles(
            r["type_charge"],
            r.get("partie_a", ""),
            r.get("partie_c", ""),
            r.get("partie_d", ""),
            r.get("partie_e", ""),
        ),
        axis=1,
    )

    # ── 8. Ventilation des montants (DIRECT suit la zone A) ───
    repartition = df.apply(
        lambda r: _appliquer_repartition(
            r["montant_charge"], r["cle_repartition"], r.get("partie_a", "")
        ),
        axis=1,
    )
    repartition_df = pd.DataFrame(list(repartition), index=df.index)
    df = pd.concat([df, repartition_df], axis=1)

    # ── 9. Anomalies ──────────────────────────────────────────
    # 9a. Type non identifié
    mask_qualify = df["type_charge"] == "À qualifier"
    if mask_qualify.any():
        logger.warning(f"{mask_qualify.sum()} charges avec type non identifié")
        for _, row in df[mask_qualify].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"Type de charge non identifié — analytique : {row.get('analytique_raw', '')}",
                "Avertissement",
                colonne_odoo="Facture fournisseur > Comptes analytiques (niveau C manquant ou non reconnu)",
                action_odoo="Ajouter C - [NATURE] dans le code analytique (ex : C - FRAIS FONCTIONNEMENT, C - TRANSPORT…)",
                valeur_actuelle=row.get("analytique_raw", ""),
                valeur_attendue="A - DROM, B - [TERRITOIRE], C - [NATURE]",
                statut="À qualifier",
            ))

    # 9b. Montant nul
    mask_zero = df["montant_charge"] == 0
    if mask_zero.any():
        logger.info(f"{mask_zero.sum()} lignes avec montant nul (ignorées dans F_Charges)")
        for _, row in df[mask_zero].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                "Montant charge = 0 — ligne ignorée dans F_Charges",
                "Info",
                colonne_odoo="Écriture comptable > Débit / Crédit",
                action_odoo="Vérifier si cette écriture est normale (régularisation) ou s'il manque un montant",
                statut="Ignoré",
            ))

    # 9c. C incorrect — type client utilisé comme nature de charge
    mask_c_incorrect = df["partie_c"].isin(_C_TYPES_CLIENT)
    if mask_c_incorrect.any():
        logger.warning(f"{mask_c_incorrect.sum()} charges avec C = type client (nomenclature incorrecte)")
        for _, row in df[mask_c_incorrect].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"C incorrect : '{row['partie_c']}' est un type client, pas une nature de charge",
                "Avertissement",
                colonne_odoo="Facture fournisseur > Comptes analytiques (niveau C)",
                action_odoo=f"Remplacer C - {row['partie_c']} par une nature de charge (ex : C - FRAIS FONCTIONNEMENT, C - TRANSPORT…)",
                valeur_actuelle=f"C - {row['partie_c']}",
                valeur_attendue="C - [NATURE DE CHARGE]",
            ))

    # 9d. A/B/C manquants — charge sans analytique
    mask_abc = (df["analytique_raw"].str.strip() == "") | df["analytique_raw"].isna()
    mask_abc_significatif = mask_abc & (df["montant_charge"] > 100)
    if mask_abc_significatif.any():
        logger.warning(f"{mask_abc_significatif.sum()} charges significatives sans analytique A/B/C")
        for _, row in df[mask_abc_significatif].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"A/B/C manquants — charge de {row['montant_charge']:.2f}€ sans code analytique",
                "HAUTE",
                colonne_odoo="Facture fournisseur > Comptes analytiques",
                action_odoo="Saisir le code analytique complet : A - DROM, B - [TERRITOIRE], C - [NATURE]",
                valeur_actuelle="(vide)",
                valeur_attendue="A - DROM, B - [TERRITOIRE], C - [NATURE]",
            ))

    # 9e. GROUPE abusif — charge précise laissée sans territoire ni service
    mask_groupe = (
        (df["territoire"] == "DROM commun") &
        (df["montant_drom"] > 500) &
        (df["partie_c"] == "") &
        (df["partie_d"] == "") &
        (df["service_interne"] == "")
    )
    if mask_groupe.any():
        logger.warning(f"{mask_groupe.sum()} charges > 500€ sans nature ni service identifiés (GROUPE abusif possible)")
        for _, row in df[mask_groupe].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"GROUPE abusif — {row['montant_drom']:.2f}€ DROM sans nature C ni service E identifiés",
                "Avertissement",
                colonne_odoo="Facture fournisseur > Comptes analytiques",
                action_odoo="Préciser C - [NATURE] et/ou E - [SERVICE] dans le code analytique pour affiner la ventilation DROM",
                valeur_actuelle=row.get("analytique_raw", ""),
                statut="À vérifier",
            ))

    # 9f. Logistique / dépôt sans E-SERVICE LOGISTIQUE (§6.3)
    # Une charge FRAIS DEPOT EXTERNE ou TRANSPORT sans service logistique identifié
    # empêche le calcul fiable du coût logistique DROM.
    mask_log_sans_serv = (
        df["partie_c"].isin(_C_REQUIERT_SERVICE_LOG) &
        ~df["service_interne"].str.contains("Logistique", case=False, na=False) &
        (df["montant_charge"] > 100)
    )
    if mask_log_sans_serv.any():
        logger.warning(f"{mask_log_sans_serv.sum()} charges logistiques/dépôt sans E-SERVICE LOGISTIQUE")
        for _, row in df[mask_log_sans_serv].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"Charge logistique ({row['partie_c']}) sans E - SERVICE LOGISTIQUE",
                "Avertissement",
                colonne_odoo="Facture fournisseur > Comptes analytiques (niveau E manquant)",
                action_odoo="Ajouter E - SERVICE LOGISTIQUE dans le code analytique pour le calcul du coût dépôt DROM",
                valeur_actuelle=row.get("analytique_raw", ""),
                valeur_attendue=(row.get("analytique_raw", "") + ", E - SERVICE LOGISTIQUE").strip(", "),
            ))

    # 9g. Achat de marchandise sans zone identifiée → exclu du périmètre DROM
    # Situation 3 : l'achat doit suivre l'entité qui a commandé (zone A).
    # Sans A - DROM / A - AFRIQUE, la commande n'est pas nominative.
    za = df["partie_a"].astype(str).str.strip().str.upper()
    mask_achat_indef = (df["cle_repartition"] == "DIRECT") & ~za.isin(["DROM", "AFRIQUE", "AFRIK"])
    if mask_achat_indef.any():
        logger.warning(
            f"{mask_achat_indef.sum()} achats de marchandise sans zone A claire "
            f"→ exclus du périmètre DROM ({df.loc[mask_achat_indef, 'montant_charge'].sum():,.2f} EUR)"
        )
        for _, row in df[mask_achat_indef].iterrows():
            anomalies.append(_anomalie_charge(
                row,
                f"Achat de marchandise sans zone A identifiée (A = '{row.get('partie_a', '')}') — "
                f"exclu du périmètre DROM faute de commande nominative",
                "Avertissement",
                colonne_odoo="Facture fournisseur > Comptes analytiques (niveau A - ZONE)",
                action_odoo="Renseigner A - DROM ou A - AFRIQUE selon l'entité qui a passé la commande, "
                            "pour que l'achat soit imputé à la bonne entité",
                valeur_actuelle=row.get("analytique_raw", ""),
                valeur_attendue="A - DROM  (ou A - AFRIQUE)",
                statut="À corriger dans Odoo",
            ))

    # ── 10. Table finale ──────────────────────────────────────
    colonnes_sortie = [
        # Dimensions temporelles (identiques au fichier patron)
        "date_charge",
        "annee",
        "mois",
        "trimestre",
        # Identification de l'écriture
        "societe",
        "numero_piece",
        "numero_facture",
        "compte_comptable",
        "partenaire",
        "etiquettes_analytiques",   # Partenaire/Liste tiquettes
        "libelle",
        "journal",
        # Classification métier calculée par le pipeline
        "type_charge",
        "type_charge_detail",
        "service_interne",
        "territoire",
        "direct_indirect",
        "cle_repartition",
        # Analytique brut + niveaux A→E (identiques au fichier patron)
        "analytique_raw",           # renommé detail_analytique en sortie
        "partie_a",                 # A - ZONE
        "partie_b",                 # B - PAYS
        "partie_c",                 # C - TYPE CHARGE
        "partie_d",                 # D - TYPOLOGIE
        "partie_e",                 # E - TYPOLOGIE 2
        # Montants et ventilation groupe
        "debit",
        "credit",
        "montant_charge",
        "montant_drom",
        "montant_afrik",
        "montant_wcb",
        "montant_vanibel",
        "tx_vpmi_drom",
        "pays",
    ]

    # Garder uniquement les colonnes présentes dans le DataFrame
    colonnes_presentes = [c for c in colonnes_sortie if c in df.columns]
    df_clean = df[colonnes_presentes].copy()
    df_clean = df_clean.rename(columns={"analytique_raw": "detail_analytique"})

    # Exclure les lignes à montant nul de la table propre
    df_clean = df_clean[df_clean["montant_charge"] != 0].reset_index(drop=True)

    logger.info(
        f"F_Charges produite : {len(df_clean)} lignes | "
        f"{mask_qualify.sum()} à qualifier | "
        f"{len(anomalies)} anomalies"
    )

    _ANOMALIE_COLS_CHARGES = [
        "source", "criticite", "statut", "societe", "numero_facture", "ref_externe",
        "date", "partenaire", "ref_partenaire", "produit", "compte_comptable", "analytique",
        "territoire", "montant", "montant_drom",
        "colonne_odoo", "anomalie", "valeur_actuelle", "valeur_attendue", "action_odoo", "id_ligne",
    ]
    if anomalies:
        anomalies_df = pd.DataFrame(anomalies)
        for col in _ANOMALIE_COLS_CHARGES:
            if col not in anomalies_df.columns:
                anomalies_df[col] = ""
        anomalies_df = anomalies_df[_ANOMALIE_COLS_CHARGES]
    else:
        anomalies_df = pd.DataFrame(columns=_ANOMALIE_COLS_CHARGES)

    return df_clean, anomalies_df
