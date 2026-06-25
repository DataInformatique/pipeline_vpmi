# Pipeline VPMI DROM

Pipeline de données Odoo → Power BI pour les tableaux de bord DROM (Guadeloupe, Martinique, Guyane).

---

## 1. Lancer le pipeline

```bash
# Dans le dossier du projet
env\Scripts\python run_pipeline.py
```

Options disponibles :
```bash
env\Scripts\python run_pipeline.py --source api     # force l'API Odoo
env\Scripts\python run_pipeline.py --source csv     # force les fichiers CSV
env\Scripts\python run_pipeline.py --no-archive     # sans copie horodatée
env\Scripts\python tests/test_coherence.py          # vérification qualité
```

---

## 2. Tables produites (dossier output_data/)

| Fichier | Type | Contenu |
|---|---|---|
| **F_Ventes.csv** | Faits | Lignes de vente nettoyées (CA, quantité, territoire, labo, produit) |
| **F_Charges.csv** | Faits | Charges avec type et territoire |
| **F_Objectifs.csv** | Faits | Objectifs CA mensuels par territoire et laboratoire |
| **D_Client.csv** | Dimension | Pharmacies (statut, potentiel A/B/C/D, territoire, groupement) |
| **D_Produit.csv** | Dimension | Produits (code, labo, gamme, EAN) |
| **D_Laboratoire.csv** | Dimension | Laboratoires (CA agrégé, statut) |
| **D_Labo_Territoires.csv** | Dimension | Présence OUI/NON de chaque labo par territoire |
| **D_Groupements.csv** | Dimension | Groupements avec territoire et grilles tarifaires |
| **Journal_Anomalies.csv** | Contrôle | Anomalies à corriger avant publication |

---

## 3. Modélisation Power BI

### Étape 1 — Importer les fichiers CSV

1. Ouvrir **Power BI Desktop**
2. **Accueil → Obtenir les données → Dossier**
3. Coller ce chemin :
   ```
   C:\Users\XPS\OneDrive - VPMI\Documents\vpmi_pipeline\output_data
   ```
4. Pour chaque fichier : sélectionner → **Combiner** → choisir le fichier
   - Délimiteur : **Point-virgule**
   - Encodage : **65001 UTF-8**

---

### Étape 2 — Créer la table D_Date en DAX

D_Date ne vient pas d'un fichier CSV — elle se crée directement dans Power BI.

**Accueil → Nouvelle table** puis coller :

```dax
D_Date =
VAR DateMin = MIN(F_Ventes[date_facturation])
VAR DateMax = DATE(2027, 12, 31)
RETURN
ADDCOLUMNS(
    CALENDAR(DateMin, DateMax),
    "Annee",       YEAR([Date]),
    "Mois",        MONTH([Date]),
    "Mois Nom",    FORMAT([Date], "MMMM", "fr-FR"),
    "Trimestre",   QUARTER([Date]),
    "Trim Label",  "T" & QUARTER([Date]),
    "Annee Trim",  YEAR([Date]) & "-T" & QUARTER([Date]),
    "Annee Mois",  FORMAT([Date], "YYYY-MM"),
    "Semaine",     WEEKNUM([Date])
)
```

Ensuite : **clic droit sur D_Date → Marquer comme table de dates → colonne [Date]**

---

### Étape 3 — Créer les relations (onglet Modèle)

Aller dans l'onglet **Modèle** de Power BI et créer ces relations (glisser-déposer) :

| Table source | Colonne | → | Table cible | Colonne | Type |
|---|---|---|---|---|---|
| F_Ventes | ref_partenaire | → | D_Client | id_client | Plusieurs à un |
| F_Ventes | code_produit | → | D_Produit | code_produit | Plusieurs à un |
| F_Ventes | laboratoire | → | D_Laboratoire | laboratoire | Plusieurs à un |
| F_Ventes | date_facturation | → | D_Date | Date | Plusieurs à un |
| F_Charges | date_charge | → | D_Date | Date | Plusieurs à un |
| F_Objectifs | territoire | → | D_Client | territoire | Plusieurs à un |
| F_Objectifs | laboratoire | → | D_Laboratoire | laboratoire | Plusieurs à un |

---

### Étape 4 — Créer la table Mesures DAX

Toutes les mesures doivent être dans une table dédiée (bonne pratique).

**Accueil → Entrer les données** → Nom : `Mesures` → OK
Puis supprimer la colonne `Column1` automatique.

#### Mesures CA

```dax
CA Net = SUMX(F_Ventes, F_Ventes[ca_net])

CA Factures = CALCULATE([CA Net], F_Ventes[type_document] = "Facture")

CA Avoirs = CALCULATE(SUMX(F_Ventes, F_Ventes[debit]), F_Ventes[type_document] = "Avoir")

CA N-1 = CALCULATE([CA Net], SAMEPERIODLASTYEAR(D_Date[Date]))

Croissance vs N-1 = DIVIDE([CA Net] - [CA N-1], [CA N-1], BLANK())

CA YTD = CALCULATE([CA Net], DATESYTD(D_Date[Date]))

CA 12 mois glissants =
CALCULATE([CA Net], DATESINPERIOD(D_Date[Date], LASTDATE(D_Date[Date]), -12, MONTH))

CA Trimestre = CALCULATE([CA Net], DATESQTD(D_Date[Date]))
```

#### Mesures Objectifs

```dax
Objectif CA Trim =
CALCULATE(SUM(F_Objectifs[ca_objectif]), F_Objectifs[trimestre] = "T" & QUARTER(TODAY()))

Taux Atteinte CA = DIVIDE([CA Trimestre], [Objectif CA Trim], BLANK())

Reste à Faire = MAX(0, [Objectif CA Trim] - [CA Trimestre])
```

#### Mesures Clients

```dax
Clients Actifs =
CALCULATE(DISTINCTCOUNT(D_Client[id_client]),
    D_Client[statut_client] IN {"Actif", "Actif récent"})

Clients Dormants =
CALCULATE(DISTINCTCOUNT(D_Client[id_client]),
    D_Client[statut_client] = "Dormant")

Panier Moyen = DIVIDE([CA Net], [Clients Actifs], BLANK())
```

#### Mesures DN

```dax
Clients Commandants =
CALCULATE(DISTINCTCOUNT(F_Ventes[ref_partenaire]), F_Ventes[ca_net] > 0)

Clients Cibles DN =
CALCULATE(COUNTROWS(D_Client), D_Client[dn_cible] = "oui")

DN Globale = DIVIDE([Clients Commandants], [Clients Cibles DN], BLANK())
```

#### Mesures Charges

```dax
Total Charges = SUMX(F_Charges, F_Charges[montant_charge])

Charges Directes =
CALCULATE([Total Charges], F_Charges[direct_indirect] = "Direct")

Resultat Estimé = [CA Net] - [Total Charges]
```

---

### Étape 5 — Sécurité par territoire (RLS)

**Onglet Modélisation → Gérer les rôles → Nouveau rôle**

| Rôle | Table | Filtre DAX |
|---|---|---|
| Delegue_Guadeloupe | D_Client | `[territoire] = "Guadeloupe"` |
| Delegue_Martinique | D_Client | `[territoire] = "Martinique"` |
| Delegue_Guyane | D_Client | `[territoire] = "Guyane française"` |
| Manager_DROM | — | *(aucun filtre — accès complet)* |

Après publication sur Power BI Service :
**Jeu de données → Sécurité → affecter chaque email au rôle correspondant**

---

## 4. Structure du projet

```
vpmi_pipeline/
├── .env                          ← credentials Odoo (ne jamais partager)
├── config/
│   ├── settings.py               ← configuration centrale
│   └── utils.py                  ← fonctions partagées
├── extract/
│   ├── csv_loader.py             ← chargement CSV (fallback)
│   └── odoo_extractor.py         ← extraction API Odoo
├── transform/
│   ├── ventes.py                 ← nettoyage F_Ventes
│   ├── dimensions.py             ← D_Client, D_Produit, D_Labo
│   ├── charges.py                ← nettoyage F_Charges
│   └── objectifs.py              ← lecture Excel objectifs DG
├── load/
│   └── writer.py                 ← écriture CSV pour Power BI
├── referentiels/
│   ├── OBJECTIFS ANTILLES CA SELL OUT 2026.xlsx  ← fichier DG
│   ├── implantation_template.csv                 ← à remplir
│   └── clients_template.csv                      ← à remplir
├── output_data/                  ← tables prêtes pour Power BI
├── tests/
│   └── test_coherence.py         ← contrôles qualité
├── run_pipeline.py               ← point d'entrée unique
└── GUIDE_POWERBI.md              ← mesures DAX complètes
```

---

## 5. Procédure hebdomadaire

```
1. env\Scripts\python run_pipeline.py       ← met à jour toutes les tables
2. env\Scripts\python tests/test_coherence.py  ← vérifie la qualité
3. Ouvrir Power BI Desktop → Actualiser    ← données à jour
```
