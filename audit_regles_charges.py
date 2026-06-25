# audit_regles_charges.py
# Confronte F_Charges.csv (produit par le pipeline) aux RÈGLES OFFICIELLES
# de répartition fournies par la direction (Régles.txt + regle_rep.csv).
# Ne modifie rien : produit un rapport d'écarts.

import pandas as pd

F = "output_data/F_Charges.csv"

# ──────────────────────────────────────────────────────────────
# 1. RÈGLES OFFICIELLES (tirées de regle_rep.csv)
#    Clé attendue par niveau C, avec exceptions par D / E.
#    A = 42,5/42,5/10/5   B = 50/50   DIRECT = suit la zone A
# ──────────────────────────────────────────────────────────────
def _s(x):
    return "" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x)

def cle_attendue(c, d, e):
    c = _s(c).strip().upper()
    d = _s(d).strip().upper()
    e = _s(e).strip().upper()

    if c in ("ACHAT DE MARCHANDISE", "ACHAT MARCHANDISE"):
        return "DIRECT"

    # Niveau C → clé A par défaut
    CLE_A = {"ASSURANCE", "AUTRES CHARGES", "DONS", "FRAIS DE BOUCHE",
             "FRAIS VEHICULE", "VOYAGE", "LOYERS", "LOYER"}
    CLE_B = {"FRAIS BANCAIRE", "FRAIS DE COM", "FRAIS DE TRANSPORT", "TRANSPORT",
             "FRAIS JURIDIQUE", "HONORAIRES", "IMPOT",
             "CHARGE MARKETING", "FRAIS DE COMMUNICATION"}

    if c in CLE_A:
        return "A"
    if c in CLE_B:
        return "B"

    # FINANCEMENT CREDIT : A sauf crédit bancaire → B
    if c == "FINANCEMENT CREDIT":
        return "B" if "CREDIT BANCAIRE" in d else "A"

    # FRAIS FONCTIONNEMENT : A sauf postaux / expert comptable → B
    if c == "FRAIS FONCTIONNEMENT":
        if "FRAIS POSTAUX" in d or "EXPERT COMPTABLE" in d:
            return "B"
        return "A"

    # FRAIS RH : A sauf mutuelle / charge sociale / salaire direction → B
    if c == "FRAIS RH":
        if "AG2R" in d or "MUTUELLE" in d or "CHARGE SOCIAL" in d:
            return "B"
        if "SALAIRE" in d and "DIRECTION" in e:
            return "B"
        return "A"

    return "INCONNU"  # C non couvert par les règles


def entite_directe(zone_a):
    """Pour l'imputation directe : qui a commandé → qui paie."""
    z = _s(zone_a).strip().upper()
    if z == "DROM":
        return "DROM"
    if z in ("AFRIQUE", "AFRIK"):
        return "AFRIK"
    if z == "GROUPE":
        return "GROUPE?"   # achat non nominatif : anormal
    return "ZONE_ABSENTE"  # analytique incomplet


# ──────────────────────────────────────────────────────────────
# 2. CHARGEMENT + RECALCUL
# ──────────────────────────────────────────────────────────────
df = pd.read_csv(F, sep=";", encoding="utf-8-sig")
df["cle_attendue"] = df.apply(lambda r: cle_attendue(r["partie_c"], r["partie_d"], r["partie_e"]), axis=1)

# Montant DROM attendu selon les règles
TAUX = {"A": 0.425, "B": 0.50}

def drom_attendu(r):
    cle = r["cle_attendue"]
    m = r["montant_charge"]
    if cle == "DIRECT":
        return m if entite_directe(r["partie_a"]) == "DROM" else 0.0
    if cle in TAUX:
        return round(m * TAUX[cle], 2)
    return r["montant_drom"]  # inconnu : on garde

df["montant_drom_attendu"] = df.apply(drom_attendu, axis=1)
df["ecart_drom"] = (df["montant_drom"] - df["montant_drom_attendu"]).round(2)
df["cle_ok"] = df["cle_repartition"] == df["cle_attendue"]

# ──────────────────────────────────────────────────────────────
# 3. SYNTHÈSE
# ──────────────────────────────────────────────────────────────
print("=" * 70)
print(f"AUDIT F_Charges vs RÈGLES OFFICIELLES — {len(df)} lignes")
print("=" * 70)
print(f"montant_drom pipeline : {df['montant_drom'].sum():>14,.2f} EUR")
print(f"montant_drom attendu  : {df['montant_drom_attendu'].sum():>14,.2f} EUR")
print(f"ÉCART TOTAL           : {df['ecart_drom'].sum():>14,.2f} EUR")
print()

print("--- A. Écarts de CLÉ de répartition (pipeline vs règles) ---")
ecarts_cle = df[~df["cle_ok"] & (df["cle_attendue"] != "INCONNU")]
g = ecarts_cle.groupby(["partie_c", "cle_repartition", "cle_attendue"]).agg(
    nb=("ecart_drom", "size"), ecart_drom=("ecart_drom", "sum")).round(2)
print(g.sort_values("ecart_drom", key=abs, ascending=False).to_string())
print()

print("--- B. Imputation directe mal affectée (zone A != DROM mise 100% DROM) ---")
mask_dir = df["cle_attendue"] == "DIRECT"
mal = df[mask_dir & (df["partie_a"].apply(lambda a: entite_directe(a) != "DROM"))]
print(f"Lignes : {len(mal)}  |  montant_drom à retirer : {mal['montant_drom'].sum():,.2f} EUR")
print(mal.assign(entite=mal["partie_a"].apply(entite_directe)).groupby("entite").agg(
    nb=("montant_drom", "size"), montant_drom=("montant_drom", "sum")).round(2).to_string())
print()

print("--- C. Niveau C non couvert par les règles (à clarifier) ---")
inc = df[df["cle_attendue"] == "INCONNU"]
if len(inc):
    print(inc.groupby("partie_c").agg(nb=("montant_charge", "size"),
          montant=("montant_charge", "sum")).round(2).to_string())
else:
    print("(aucun)")
print()

# ──────────────────────────────────────────────────────────────
# 4. EXPORT détaillé des écarts
# ──────────────────────────────────────────────────────────────
out = df[df["ecart_drom"].abs() > 0.01][[
    "date_charge", "numero_piece", "partenaire", "compte_comptable",
    "partie_a", "partie_b", "partie_c", "partie_d", "partie_e",
    "type_charge", "montant_charge",
    "cle_repartition", "cle_attendue",
    "montant_drom", "montant_drom_attendu", "ecart_drom",
]].sort_values("ecart_drom", key=abs, ascending=False)
out_path = "output_data/_AUDIT_ecarts_regles_charges.csv"
out.to_csv(out_path, sep=";", encoding="utf-8-sig", index=False)
print(f"Detail des {len(out)} lignes en ecart -> {out_path}")
