# Guide de modélisation Power BI — VPMI DROM + Afrique

Cible : **1 manager** (vue groupe) + **4 délégués** (Guadeloupe, Martinique, Guyane, Afrique).
Source : tables `output_data/*.csv` produites par le pipeline.

---

## 1. Tables à importer

| Table | Rôle | Grain | Clé |
|---|---|---|---|
| `F_Ventes` | Fait | 1 ligne de vente | — |
| `F_Charges` | Fait | 1 ligne de charge | — |
| `F_Objectifs` | Fait | territoire × labo × mois | — |
| `D_Date` | Dimension | 1 jour | `date` |
| `D_Geographie` | Dimension | 1 territoire | `territoire` |
| `D_Delegue` | Dimension (RLS) | 1 secteur | `territoire` / `zone` |
| `D_Client` | Dimension | 1 client | `id_client` |
| `D_Produit` | Dimension | 1 produit | `code_produit` |
| `D_Laboratoire` | Dimension | 1 labo | `laboratoire` |
| `D_Ref_Implantation` | Dimension (DN) | client × produit | `ref_partenaire`+`code_produit` |
| `Journal_Anomalies` | Annexe qualité | 1 anomalie | — |

> Tables techniques optionnelles : `D_Labo_Territoires`, `D_Groupements`.

---

## 2. Modèle en étoile — relations

| De (côté *) | Vers (côté 1) | Champ | Sens |
|---|---|---|---|
| `F_Ventes[date_facturation]` | `D_Date[date]` | date | simple |
| `F_Charges[date_charge]` | `D_Date[date]` | date | simple |
| `F_Ventes[territoire]` | `D_Geographie[territoire]` | territoire | simple |
| `F_Charges[territoire]` | `D_Geographie[territoire]` | territoire | simple |
| `F_Objectifs[territoire]` | `D_Geographie[territoire]` | territoire | simple |
| `F_Ventes[ref_partenaire]` | `D_Client[id_client]` | client | simple |
| `F_Ventes[code_produit]` | `D_Produit[code_produit]` | produit | simple |
| `F_Ventes[laboratoire]` | `D_Laboratoire[laboratoire]` | labo | simple |
| `F_Objectifs[laboratoire]` | `D_Laboratoire[laboratoire]` | labo | simple |
| `D_Geographie[territoire]` | `D_Delegue[territoire]` | RLS | voir §6 |

```
                          D_Date
                            │
   D_Produit ── F_Ventes ───┼─── D_Client
       │           │        │
 D_Laboratoire ────┤   D_Geographie ── D_Delegue (RLS)
       │           │        │
 F_Objectifs ──────┘   F_Charges
```

**Points d'attention**
- `D_Date` : marquer comme *table de dates* (Modélisation ▸ Marquer comme table de dates).
- `D_Geographie[niveau_geo]` (DROM / AFRIQUE / GROUPE) sert de filtre de haut niveau.
- **`D_Geographie[territoire_regroupe]`** : axe prêt pour la page « CA par territoire » —
  garde les 3 DROM séparés (Guadeloupe / Martinique / Guyane) et **fusionne les 15 pays
  africains en un seul « Afrique »** (+ « Groupe » et « Non classé »). À mettre en axe,
  avec un filtre de page `territoire_regroupe IN {Guadeloupe, Martinique, Guyane, Afrique}`
  pour écarter « Groupe » et « Non classé ».
- Les charges hors-DROM utilisent les colonnes **pré-ventilées** `montant_drom` / `montant_afrik` (pas besoin de relation supplémentaire pour la quote-part).

---

## 3. Mesures DAX (à créer dans une table `_Mesures`)

### Ventes & marge
```dax
CA = SUM(F_Ventes[ca_net])
Quantité vendue = SUM(F_Ventes[quantite])
Marge brute = SUM(F_Ventes[marge_brute])
Taux de marge % = DIVIDE([Marge brute], [CA])
Remise accordée = SUM(F_Ventes[remise_euros])
Nb factures = DISTINCTCOUNT(F_Ventes[numero_facture])
Panier moyen = DIVIDE([CA], [Nb factures])
```

### Objectifs & atteinte (R/O)
```dax
Objectif = SUM(F_Objectifs[ca_objectif])
Taux d'atteinte R/O = DIVIDE([CA], [Objectif])
Écart objectif = [CA] - [Objectif]
Reste à faire = MAX([Objectif] - [CA], 0)
```

### Charges & rentabilité
```dax
Charges DROM = SUM(F_Charges[montant_drom])
Charges AFRIK = SUM(F_Charges[montant_afrik])

Charges (zone active) =
VAR z = SELECTEDVALUE(D_Geographie[niveau_geo])
RETURN
    SWITCH(z,
        "DROM",    [Charges DROM],
        "AFRIQUE", [Charges AFRIK],
        [Charges DROM] + [Charges AFRIK])

Résultat net = [Marge brute] - [Charges (zone active)]
Poids charges / CA % = DIVIDE([Charges (zone active)], [CA])
```

### Croissance (2 ans d'historique disponibles)
```dax
CA N-1 = CALCULATE([CA], SAMEPERIODLASTYEAR(D_Date[date]))
Croissance YoY % = DIVIDE([CA] - [CA N-1], [CA N-1])
CA YTD = TOTALYTD([CA], D_Date[date])
```

### Clients & distribution
```dax
Nb clients actifs = CALCULATE(DISTINCTCOUNT(F_Ventes[partenaire]), F_Ventes[ca_net] > 0)

// DN = parmi les pharmacies CIBLES, combien ont commandé (borné aux cibles → toujours ≤ 100 %)
// TREATAS restreint le numérateur aux clients présents dans le référentiel d'implantation.
DN % =
VAR Cibles = DISTINCTCOUNT( D_Ref_Implantation[ref_partenaire] )
VAR CiblesServies =
    CALCULATE(
        DISTINCTCOUNT( F_Ventes[ref_partenaire] ),
        F_Ventes[ca_net] > 0,
        TREATAS( VALUES( D_Ref_Implantation[ref_partenaire] ), F_Ventes[ref_partenaire] )
    )
RETURN DIVIDE( CiblesServies, Cibles )
Nb clients dormants = CALCULATE(DISTINCTCOUNT(D_Client[id_client]), D_Client[statut_client] = "Dormant")
```

---

## 4. Pages détaillées par profil

> Inspiré de l'outil terrain du DG (FICHIER SUIVI ET BDC) : sell-out vs objectif/prévision,
> DN par potentiel, fiche client 360, groupements, visites, réassort dépôt.
> Légende faisabilité : 🟢 dispo dans le pipeline · 🟡 nécessite une source à ajouter.

### 4.1 — DÉLÉGUÉ DROM (Guadeloupe / Martinique / Guyane)
*Mêmes pages pour les 3 ; le RLS limite chacun à son territoire.*

| Page | KPIs / visuels | Mesures | Faisab. |
|---|---|---|---|
| **1. Mon tableau de bord** | Mon CA, Objectif, **R/O** (jauge), Marge, Croissance YoY, Reste à faire, CA YTD | `CA`, `Objectif`, `Taux d'atteinte R/O`, `Marge brute`, `Croissance YoY %` | 🟢 |
| | CA prévu vs réalisé (mois) | `CA Prévu` | 🟡 réf. prévisions |
| **2. Mes laboratoires** (≈ SUIVI_CA_2026) | CA vs Objectif par labo, % réalisation par mois/trimestre, top/flop labos | `CA`, `Objectif`, `Taux d'atteinte R/O` × `D_Laboratoire` × `D_Date` | 🟢 |
| **3. Mes clients & DN** (≈ BASE_CLIENT) | **DN par potentiel** (POT A/B/C/D), nb pharmacies cibles vs touchées, taux couverture, clients actifs/dormants, Top clients, nouveaux clients | `DN %`, `Nb clients actifs`, `Nb clients dormants`, segment via `D_Client[potentiel]` | 🟢 |
| **4. Mes groupements** (≈ SUIVI_GROUP) | CA par groupement, R/O par groupement, mix labo par groupement | `CA` × `F_Ventes[groupement]` × `D_Groupements` | 🟢 |
| **5. Fiche client 360** (≈ CLIENTS) | Sélecteur pharmacie → CA par labo, potentiel, dernière commande, panier, produits référencés vs à implanter | `CA`, `Panier moyen`, jointure `D_Ref_Implantation` | 🟢 |
| **6. Mes visites** (≈ SUIVI_VISITES) | Nb visites / objectif, dernière visite, taux de référencement, pharmacies sans visite | — | 🟡 source CRM/visites |
| **7. Réassort dépôt** (≈ DEPOT) | Mois de stock, besoin réassort, ruptures, ventes 3/12 mois | — | 🟡 export stock Odoo |

### 4.2 — DÉLÉGUÉ AFRIQUE
*Mêmes pages, mais l'axe territoire devient le **pays** (Sénégal, Côte d'Ivoire…) ; clients = distributeurs/grossistes plutôt que pharmacies.*

| Page | Particularité Afrique |
|---|---|
| **1. Tableau de bord Afrique** | CA / Objectif / R/O par **pays** (`D_Geographie[territoire]`, `niveau_geo = AFRIQUE`) |
| **2. Labos par pays** | matrice labo × pays (CA, objectif) — ≈ RECAP OBJ |
| **3. Distributeurs** | CA par distributeur/grossiste (DN moins pertinent ; suivi CA & marge par client) |
| **4. Détail pays** | drill-down par pays : CA mensuel, top labos, top clients |

### 4.3 — MANAGER (vue groupe consolidée)

| Page | KPIs / visuels | Faisab. |
|---|---|---|
| **1. Cockpit direction** | CA groupe, Objectif, R/O, Marge, **Résultat net**, Croissance YoY ; donut CA par zone (DROM/Afrique/Groupe) ; courbe mensuelle | 🟢 |
| **2. Comparatif territoires** | classement Gua/Mart/Guy/Afrique : CA, R/O, marge %, résultat net, poids charges/CA | 🟢 |
| **3. Performance labo (groupe)** | CA vs objectif par labo tous territoires, top/flop, marge par labo | 🟢 |
| **4. Compte de résultat** (≈ CR GLOBAL) | CR mensuel par `type_charge`, marge, charges par nature, ventilation DROM/AFRIK, coût dépôt (`partie_d="DEPOT LUCE"`) | 🟢 |
| **5. Clients & distribution groupe** | DN par territoire, RFM, Pareto A/B/C, nouveaux / perdus | 🟢 |
| **6. Afrique par pays** | CA / objectif / R/O par pays, top labos par pays | 🟢 |
| **7. Pilotage des prévisions** | Réalisé vs Prévu vs Objectif par territoire/labo | 🟡 réf. prévisions |

### Mesures complémentaires à ajouter
```dax
CA Prévu = SUM(Previsions[ca_prev])              // si réf. prévisions importé
Atteinte prévision % = DIVIDE([CA], [CA Prévu])
Nb clients dormants = CALCULATE(DISTINCTCOUNT(D_Client[id_client]),
                                 D_Client[statut_client] = "Dormant")
Nouveaux clients = CALCULATE(DISTINCTCOUNT(D_Client[id_client]),
    FILTER(D_Client, YEAR(D_Client[date_premiere_commande]) = YEAR(TODAY())))
Coût dépôt Luce = CALCULATE([Charges DROM], F_Charges[partie_d] = "DEPOT LUCE")
```

### Sources additionnelles à brancher pour couvrir 100 % de l'outil DG
| Besoin | Source | KPI débloqué |
|---|---|---|
| **Prévisions** (PREV_26) | référentiel manuel `previsions.csv` (territoire, labo, mois, ca_prev) | CA prévu, atteinte prévision |
| **Visites** (SUIVI_VISITES) | export CRM / saisie terrain | nb visites, taux référencement, dernière visite |
| **Stock dépôt** (DEPOT) | export stock Odoo (qty + cadencier) | mois de stock, réassort, ruptures |

---

## 5. KPIs de référence (issus du fichier Analyse Comptable)

CA, Achats de marchandises, Marge brute, Objectif sell-out, **R/O (taux d'atteinte)**, Écart objectif, Frais marketing par labo, Commission labo, Charges par nature, Ventilation DROM/AFRIK/WCB/VANIBEL, Résultat net.

**KPIs complémentaires ajoutés** : DN (distribution numérique), segmentation RFM / Pareto, clients actifs / dormants, croissance YoY, CA YTD, panier moyen, poids charges/CA, coût dépôt (filtre `F_Charges[partie_d] = "DEPOT LUCE"`), top/flop produits-labos-clients, taux de remise moyen.

---

## 6. Sécurité au niveau ligne (RLS)

Créer les rôles dans **Modélisation ▸ Gérer les rôles** :

| Rôle | Filtre DAX sur `D_Geographie` |
|---|---|
| Manager | *(aucun filtre)* |
| Délégué Guadeloupe | `[territoire] = "Guadeloupe"` |
| Délégué Martinique | `[territoire] = "Martinique"` |
| Délégué Guyane | `[territoire] = "Guyane française"` |
| Délégué Afrique | `[niveau_geo] = "AFRIQUE"` |

Affecter ensuite chaque délégué à son rôle dans le service Power BI (Sécurité du jeu de données).
Le mapping nominatif est dans **`D_Delegue`** :

| delegue | territoire | zone |
|---|---|---|
| Alexandra Mimouni | Guadeloupe | DROM |
| Chloe Duchateau | Martinique | DROM |
| Elisa | Guyane française | DROM |
| *Délégué Afrique (à compléter)* | AFRIQUE | AFRIQUE |

> ⚠️ Renseigner le nom et l'e-mail du délégué Afrique dans `D_Delegue` (ou directement dans le référentiel objectifs) pour activer son RLS nominatif.

---

## 7. Rafraîchissement

Le pipeline régénère tous les CSV via `python run_pipeline.py` (source API Odoo).
Brancher Power BI sur le dossier `output_data/` (connecteur *Dossier* ou fichiers CSV individuels), puis planifier l'actualisation après l'exécution du pipeline.
