# GUIDE POWER BI — VPMI DROM
# Pipeline → Power BI : connexion, modèle, mesures DAX, RLS
# Mis à jour le 2026-05-13
# ═══════════════════════════════════════════════════════════════


## ÉTAPE 1 — IMPORTER LES FICHIERS CSV

**Accueil → Obtenir les données → Texte/CSV**
Répéter pour chaque fichier ci-dessous (délimiteur : `;` — encodage : `65001 UTF-8`) :

| Fichier | Type | Description |
|---|---|---|
| `F_Ventes.csv` | Faits | Lignes de vente (DROM + Afrique) |
| `F_Charges.csv` | Faits | Charges comptables classe 6 |
| `F_Objectifs.csv` | Faits | Objectifs CA mensuels par territoire et labo |
| `D_Client.csv` | Dimension | Pharmacies avec RFM, Pareto, statut |
| `D_Produit.csv` | Dimension | Produits avec labo et gamme |
| `D_Labo_Territoires.csv` | Dimension | Présence OUI/NON de chaque labo par territoire |
| `D_Groupements.csv` | Dimension | Groupements avec territoire |

> `D_Date` ne vient PAS d'un fichier — elle se crée en DAX (voir Étape 2).

**Chemin du dossier :**
```
C:\Users\XPS\OneDrive - VPMI\Documents\vpmi_pipeline\output_data
```


## ÉTAPE 2 — CRÉER D_DATE EN DAX

**Accueil → Nouvelle table** → coller :

```dax
D_Date =
VAR DateMin = DATE(2025, 1, 1)
VAR DateMax = DATE(2027, 12, 31)
RETURN
ADDCOLUMNS(
    CALENDAR(DateMin, DateMax),
    "Annee",          YEAR([Date]),
    "Mois",           MONTH([Date]),
    "Mois Nom",       FORMAT([Date], "MMMM", "fr-FR"),
    "Trimestre",      QUARTER([Date]),
    "Trim Label",     "T" & QUARTER([Date]),
    "Annee Trim",     YEAR([Date]) & "-T" & QUARTER([Date]),
    "Annee Mois",     FORMAT([Date], "YYYY-MM"),
    "Semaine",        WEEKNUM([Date]),
    "Jour Semaine",   WEEKDAY([Date], 2)
)
```

Puis : **clic droit D_Date → Marquer comme table de dates → colonne [Date]**


## ÉTAPE 3 — RELATIONS (onglet Modèle)

| Table source | Colonne | → | Table cible | Colonne | Type |
|---|---|---|---|---|---|
| F_Ventes | ref_partenaire | → | D_Client | id_client | Plusieurs à un |
| F_Ventes | code_produit | → | D_Produit | code_produit | Plusieurs à un |
| F_Ventes | laboratoire | → | D_Labo_Territoires | laboratoire | Plusieurs à un |
| F_Ventes | date_facturation | → | D_Date | Date | Plusieurs à un |
| F_Charges | date_charge | → | D_Date | Date | Plusieurs à un |
| F_Objectifs | laboratoire | → | D_Labo_Territoires | laboratoire | Plusieurs à un |


## ÉTAPE 4 — TABLE D_UTILISATEURS (pour RLS dynamique)

**Accueil → Entrer les données** → Nom : `D_Utilisateurs`

| email | role |
|---|---|
| manon@amplaegroup.com | Manager_DROM |
| alexandra.mimouni@vpm-i.com | Delegue_Guadeloupe |
| chloe.duchateau@vpm-i.com | Delegue_Martinique |
| elisa@vpm-i.com | Delegue_Guyane |

> Compléter avec les vrais emails avant publication.


## ÉTAPE 5 — TABLE DE MESURES DAX

**Accueil → Entrer les données** → Nom : `Mesures` → OK
Supprimer la colonne `Column1` automatique.

Toutes les mesures ci-dessous vont dans cette table.


---
## MESURES DAX — COMPLÈTES PAR PAGE
---


### ══ BASE — à créer en premier (utilisées partout) ══

```dax
CA Net =
SUMX(F_Ventes, F_Ventes[ca_net])

CA N-1 =
CALCULATE([CA Net], SAMEPERIODLASTYEAR(D_Date[Date]))

CA YTD =
CALCULATE([CA Net], DATESYTD(D_Date[Date]))

CA Trimestre =
CALCULATE([CA Net], DATESQTD(D_Date[Date]))

CA Mois =
CALCULATE([CA Net],
    MONTH(F_Ventes[date_facturation]) = MONTH(TODAY()),
    YEAR(F_Ventes[date_facturation])  = YEAR(TODAY())
)

CA 12 mois glissants =
CALCULATE([CA Net],
    DATESINPERIOD(D_Date[Date], LASTDATE(D_Date[Date]), -12, MONTH)
)

Total Charges =
SUMX(F_Charges, F_Charges[montant_charge])

Clients Commandants =
CALCULATE(
    DISTINCTCOUNT(F_Ventes[ref_partenaire]),
    F_Ventes[ca_net] > 0
)

Clients Cibles DN =
CALCULATE(COUNTROWS(D_Client), D_Client[dn_cible] = "oui")

Mon Role =
CALCULATE(
    SELECTEDVALUE(D_Utilisateurs[role]),
    FILTER(D_Utilisateurs, D_Utilisateurs[email] = USERPRINCIPALNAME())
)

DN Globale =
DIVIDE([Clients Commandants], [Clients Cibles DN], BLANK())
```


---
### ══ PAGE 2 — MANAGER : Vue globale ══

```dax
Croissance vs N-1 =
DIVIDE([CA Net] - [CA N-1], [CA N-1], BLANK())

Objectif CA Total =
SUM(F_Objectifs[ca_objectif])

Taux Atteinte Global =
DIVIDE([CA Net], [Objectif CA Total], BLANK())

Reste a Faire =
MAX(0, [Objectif CA Total] - [CA Net])

CA Guadeloupe =
CALCULATE([CA Net], D_Client[territoire] = "Guadeloupe")

CA Martinique =
CALCULATE([CA Net], D_Client[territoire] = "Martinique")

CA Guyane =
CALCULATE([CA Net], D_Client[territoire] = "Guyane française")

CA Afrique =
CALCULATE([CA Net],
    D_Client[territoire] IN {
        "Afrique de l'Ouest", "Afrique Centrale", "Afrique de l'Est", "Afrique Australe"
    }
)

Clients Actifs =
CALCULATE(
    DISTINCTCOUNT(D_Client[id_client]),
    D_Client[statut_client] IN {"Actif", "Actif récent"}
)

Clients Dormants =
CALCULATE(
    DISTINCTCOUNT(D_Client[id_client]),
    D_Client[statut_client] = "Dormant"
)

Marge Brute Totale =
SUM(F_Ventes[marge_brute])

Taux Marge Global =
DIVIDE([Marge Brute Totale], [CA Net], BLANK())

Resultat Estime =
[CA Net] - [Total Charges]

Derniere MAJ =
FORMAT(MAX(F_Ventes[date_facturation]), "DD/MM/YYYY")
```


---
### ══ PAGE 3 — MANAGER : Détail Labos ══

```dax
CA Labo Selectionne =
CALCULATE([CA Net], SELECTEDVALUE(D_Labo_Territoires[laboratoire]))

Objectif Labo =
CALCULATE(SUM(F_Objectifs[ca_objectif]),
    SELECTEDVALUE(F_Objectifs[laboratoire])
)

Taux Atteinte Labo =
DIVIDE(
    [CA Net],
    CALCULATE(SUM(F_Objectifs[ca_objectif])),
    BLANK()
)

CA N-1 Labo =
CALCULATE([CA N-1], SELECTEDVALUE(D_Labo_Territoires[laboratoire]))

Croissance Labo vs N-1 =
DIVIDE([CA Net] - [CA N-1 Labo], [CA N-1 Labo], BLANK())

Marge Brute Labo =
CALCULATE(SUM(F_Ventes[marge_brute]))

Taux Marge Labo =
DIVIDE([Marge Brute Labo], [CA Net], BLANK())

Impact Remises Labo =
CALCULATE(SUM(F_Ventes[remise_euros]))

Nb Produits Actifs =
CALCULATE(
    DISTINCTCOUNT(F_Ventes[code_produit]),
    F_Ventes[ca_net] > 0
)

DN Labo =
DIVIDE([Clients Commandants], [Clients Cibles DN], BLANK())

Quantites Vendues =
SUM(F_Ventes[quantite])

Prix Unitaire Moyen =
DIVIDE([CA Net], [Quantites Vendues], BLANK())
```


---
### ══ PAGE 4 — MANAGER : Charges & Résultat ══

```dax
Charges Directes =
CALCULATE([Total Charges], F_Charges[direct_indirect] = "Direct")

Charges Indirectes =
CALCULATE([Total Charges], F_Charges[direct_indirect] = "Indirect")

Taux Charges =
DIVIDE([Total Charges], [CA Net], BLANK())

Charges RH =
CALCULATE([Total Charges], F_Charges[type_charge] = "Charges RH")

Charges Marketing =
CALCULATE([Total Charges], F_Charges[type_charge] = "Marketing / Trade")

Charges Transport =
CALCULATE([Total Charges], F_Charges[type_charge] = "Transport / Logistique")

Charges Frais Generaux =
CALCULATE([Total Charges], F_Charges[type_charge] = "Frais généraux")

Charges Achats =
CALCULATE([Total Charges], F_Charges[type_charge] = "Achats / Distribution")

Charges Financieres =
CALCULATE([Total Charges], F_Charges[type_charge] = "Charges financières")

Charges N-1 =
CALCULATE([Total Charges], SAMEPERIODLASTYEAR(D_Date[Date]))

Evolution Charges vs N-1 =
DIVIDE([Total Charges] - [Charges N-1], [Charges N-1], BLANK())

Charges Guadeloupe =
CALCULATE([Total Charges], F_Charges[territoire] = "Guadeloupe")

Charges Martinique =
CALCULATE([Total Charges], F_Charges[territoire] = "Martinique")

Charges Guyane =
CALCULATE([Total Charges], F_Charges[territoire] = "Guyane française")

Nb Fournisseurs Actifs =
DISTINCTCOUNT(F_Charges[partenaire])
```


---
### ══ PAGES 5 & 6 — GUADELOUPE : CA & Objectifs + Clients ══
### (identiques pour Martinique et Guyane — changer le filtre territoire)

```dax
-- Remplacer "Guadeloupe" par "Martinique" ou "Guyane française" selon la page

CA Territoire =
CALCULATE([CA Net], D_Client[territoire] = "Guadeloupe")

Objectif Territoire Mois =
CALCULATE(
    SUM(F_Objectifs[ca_objectif]),
    F_Objectifs[territoire] = "Guadeloupe",
    F_Objectifs[mois]  = MONTH(TODAY()),
    F_Objectifs[annee] = YEAR(TODAY())
)

CA Mois Territoire =
CALCULATE([CA Mois], D_Client[territoire] = "Guadeloupe")

Taux Atteinte Mois =
DIVIDE([CA Mois Territoire], [Objectif Territoire Mois], BLANK())

Reste a Faire Mois =
MAX(0, [Objectif Territoire Mois] - [CA Mois Territoire])

CA YTD Territoire =
CALCULATE([CA YTD], D_Client[territoire] = "Guadeloupe")

Objectif YTD Territoire =
CALCULATE(
    SUM(F_Objectifs[ca_objectif]),
    F_Objectifs[territoire] = "Guadeloupe",
    F_Objectifs[annee] = YEAR(TODAY())
)

Taux Atteinte YTD =
DIVIDE([CA YTD Territoire], [Objectif YTD Territoire], BLANK())

CA N-1 Territoire =
CALCULATE([CA N-1], D_Client[territoire] = "Guadeloupe")

Croissance Territoire vs N-1 =
DIVIDE(
    [CA Territoire] - [CA N-1 Territoire],
    [CA N-1 Territoire],
    BLANK()
)

Nb Factures Mois =
CALCULATE(
    DISTINCTCOUNT(F_Ventes[numero_facture]),
    D_Client[territoire] = "Guadeloupe",
    MONTH(F_Ventes[date_facturation]) = MONTH(TODAY()),
    YEAR(F_Ventes[date_facturation])  = YEAR(TODAY())
)

Panier Moyen Territoire =
DIVIDE([CA Territoire], [Clients Commandants], BLANK())

Impact Remises Territoire =
CALCULATE(SUM(F_Ventes[remise_euros]), D_Client[territoire] = "Guadeloupe")

-- ── Clients ──────────────────────────────────────────────────

Total Clients Territoire =
CALCULATE(DISTINCTCOUNT(D_Client[id_client]), D_Client[territoire] = "Guadeloupe")

Clients Actifs Territoire =
CALCULATE(
    DISTINCTCOUNT(D_Client[id_client]),
    D_Client[territoire] = "Guadeloupe",
    D_Client[statut_client] IN {"Actif", "Actif récent"}
)

Clients Dormants Territoire =
CALCULATE(
    DISTINCTCOUNT(D_Client[id_client]),
    D_Client[territoire] = "Guadeloupe",
    D_Client[statut_client] = "Dormant"
)

Nouveaux Clients YTD =
CALCULATE(
    DISTINCTCOUNT(D_Client[id_client]),
    D_Client[territoire] = "Guadeloupe",
    D_Client[date_premiere_commande] >= DATE(YEAR(TODAY()), 1, 1)
)

Clients a Reactiver =
CALCULATE(
    DISTINCTCOUNT(D_Client[id_client]),
    D_Client[territoire] = "Guadeloupe",
    D_Client[jours_sans_commande] > 90,
    D_Client[jours_sans_commande] <= 365
)

DN Territoire =
CALCULATE([DN Globale], D_Client[territoire] = "Guadeloupe")

CA Clients VIP =
CALCULATE([CA Net],
    D_Client[territoire] = "Guadeloupe",
    D_Client[segment_rfm] = "VIP"
)

CA Classe A =
CALCULATE([CA Net],
    D_Client[territoire] = "Guadeloupe",
    D_Client[classe_ca] = "A"
)

Taux CA Classe A =
DIVIDE([CA Classe A], [CA Territoire], BLANK())
```


---
### ══ PAGE 1 — ACCUEIL : Visibilité des boutons de navigation ══

```dax
Voir Manager =
IF([Mon Role] = "Manager_DROM", 1, 0)

Voir Guadeloupe =
IF([Mon Role] IN {"Manager_DROM", "Delegue_Guadeloupe"}, 1, 0)

Voir Martinique =
IF([Mon Role] IN {"Manager_DROM", "Delegue_Martinique"}, 1, 0)

Voir Guyane =
IF([Mon Role] IN {"Manager_DROM", "Delegue_Guyane"}, 1, 0)
```

> Sur chaque bouton de navigation : **Format → Visibilité → Basé sur une mesure**


---
## ÉTAPE 6 — ROW-LEVEL SECURITY (RLS)

**Modélisation → Gérer les rôles → Nouveau rôle** :

| Rôle | Table | Filtre DAX |
|---|---|---|
| `Manager_DROM` | *(aucune)* | *(pas de filtre — voit tout)* |
| `Delegue_Guadeloupe` | `D_Client` | `[territoire] = "Guadeloupe"` |
| `Delegue_Martinique` | `D_Client` | `[territoire] = "Martinique"` |
| `Delegue_Guyane` | `D_Client` | `[territoire] = "Guyane française"` |

**Tester avant de publier :**
Modélisation → Afficher en tant que → choisir un rôle → vérifier que les données sont filtrées.

**Après publication sur Power BI Service :**
Jeu de données → Sécurité → affecter chaque email :

| Email | Rôle |
|---|---|
| manon@amplaegroup.com | Manager_DROM |
| alexandra.mimouni@vpm-i.com | Delegue_Guadeloupe |
| chloe.duchateau@vpm-i.com | Delegue_Martinique |
| elisa@vpm-i.com | Delegue_Guyane |


---
## ÉTAPE 7 — STRUCTURE DES PAGES ET NAVIGATION

| Page | Rôles qui y accèdent | Contenu |
|---|---|---|
| Accueil | Tous | Boutons de navigation conditionnels |
| Manager — Vue globale | Manager uniquement | CA total, territoires, top labos, alertes |
| Manager — Détail labos | Manager uniquement | CA/objectif/marge par labo, DN, produits |
| Manager — Charges & Résultat | Manager uniquement | Charges, résultat, cascade CA vs charges |
| Guadeloupe — CA & Objectifs | Manager + Délégué Guadeloupe | CA, objectifs, jauge atteinte, évolution |
| Guadeloupe — Clients | Manager + Délégué Guadeloupe | RFM, Pareto, dormants, top clients |
| Martinique — CA & Objectifs | Manager + Délégué Martinique | Identique Guadeloupe |
| Martinique — Clients | Manager + Délégué Martinique | Identique Guadeloupe |
| Guyane — CA & Objectifs | Manager + Délégué Guyane | Identique Guadeloupe |
| Guyane — Clients | Manager + Délégué Guyane | Identique Guadeloupe |

**Masquer toutes les pages** (clic droit sur l'onglet → Masquer la page) sauf Accueil.
La navigation se fait uniquement via les boutons de la page Accueil.


---
## RAPPEL — MISE À JOUR HEBDOMADAIRE

```
1. env\Scripts\python run_pipeline.py
   → Met à jour tous les fichiers CSV dans output_data/

2. Power BI Desktop → Actualiser
   → Recharge les CSV et recalcule toutes les mesures

3. Publier → Power BI Service → Actualisation planifiée
   → Automatiser avec Power BI Gateway si poste toujours allumé
```
