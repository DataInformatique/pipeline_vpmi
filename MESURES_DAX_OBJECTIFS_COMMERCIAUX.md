# Mesures DAX — Objectifs trimestriels commerciaux DROM

Mesures à créer dans une table dédiée **`_Mesures_Objectifs`** (table sans données, qui sert
uniquement de conteneur de mesures). Référence métier : *Cahier des charges Power BI Commerciaux
DROM* §6, §7 et §8.

---

## 0. Prérequis (à mettre en place avant les mesures)

### 0.1 Table `F_Objectifs_Com` (objectifs commerciaux trimestriels — cahier §7.1)

Cette table **n'existe pas encore** dans le pipeline (`F_Objectifs` ne porte que le CA). Il faut la
créer au format **long** (une ligne par objectif), avec ces colonnes :

| Colonne | Exemple | Rôle |
|---|---|---|
| `commercial` | `Alexandra Mimouni` | délégué |
| `territoire` | `Guadeloupe` | → relation vers `D_Geographie[territoire]` |
| `annee` | `2026` | |
| `trimestre` | `T1` | |
| `annee_trimestre` | `2026-T1` | → clé de filtre alignée sur `D_Date[annee_trimestre]` |
| `type_objectif` | `CA` / `DN` / `Implantation` / `Reactivation` / `Nouveaute` | discriminant |
| `laboratoire` | `Biolane` ou `Tous` | filtre optionnel |
| `potentiel` | `A` ou `Tous` | filtre optionnel |
| `groupement` | `Tous` | filtre optionnel |
| `valeur_depart` | `0,50` | valeur début de trimestre |
| `valeur_cible` | `0,60` | objectif fin de trimestre |
| `unite` | `EUR` / `%` / `clients` / `references` | |

> **Convention d'unité importante** : les objectifs **DN** et **Implantation** se stockent en
> **décimal** (`0,60` = 60 %), pour être homogènes avec les mesures `DN %` et `Taux Moyen
> Implantation` qui renvoient une fraction. CA en euros, Réactivation/Nouveautés en nombre entier.

**Relations à créer :**
- `F_Objectifs_Com[territoire]` → `D_Geographie[territoire]` (plusieurs vers un).
- Le trimestre n'est **pas** relié (grain trimestriel ≠ grain jour de `D_Date`) : les mesures
  d'objectif récupèrent le trimestre sélectionné via `TREATAS` (voir §2).

### 0.2 Flag nouveauté sur `D_Produit`

`D_Produit` n'a pas encore de colonne nouveauté (le cahier §10 la prévoit). Ajouter une colonne
**`nouveaute`** (valeurs `OUI` / vide) — soit dans le pipeline, soit via un référentiel. Les mesures
ci-dessous filtrent sur `D_Produit[nouveaute] = "OUI"`.

### 0.3 Paramètres ajustables (⚠️ à faire valider par la direction — cahier §15)

Les seuils de paliers, les pondérations du score et le barème de prime sont des **décisions
métier**. Ils sont regroupés ici et réutilisés dans les mesures. Modifiez-les en un seul endroit
en éditant les constantes en tête des mesures concernées (§5).

| Paramètre | Valeur par défaut proposée |
|---|---|
| Palier 1 (en cours) | atteinte ≥ 75 % |
| Palier 2 (proche) | atteinte ≥ 90 % |
| Palier 3 (objectif atteint) | atteinte ≥ 100 % |
| Palier 4 (dépassement) | atteinte ≥ 120 % |
| Pondérations score | CA 40 % · DN 20 % · Implantation 15 % · Réactivation 15 % · Nouveautés 10 % |
| Prime max trimestrielle | 2 000 € (exemple) |
| Seuil de déclenchement prime | score global ≥ 70 % |

---

## 1. 💶 CA

```dax
CA = SUM ( F_Ventes[ca_net] )
```

```dax
-- CA du trimestre sélectionné, robuste même si un mois est filtré dans la page
CA Trimestre =
CALCULATE ( [CA], ALLEXCEPT ( D_Date, D_Date[annee_trimestre] ) )
```

```dax
Objectif CA Trimestre =
CALCULATE (
    SUM ( F_Objectifs_Com[valeur_cible] ),
    F_Objectifs_Com[type_objectif] = "CA",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
% Atteinte CA = DIVIDE ( [CA Trimestre], [Objectif CA Trimestre] )
```

```dax
Écart CA = [CA Trimestre] - [Objectif CA Trimestre]
```

```dax
Palier CA =
VAR p = [% Atteinte CA]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( p ), BLANK (),
        p >= 1.20, 4,
        p >= 1.00, 3,
        p >= 0.90, 2,
        p >= 0.75, 1,
        0
    )
```

---

## 2. 👥 Distribution Numérique (DN)

DN = pharmacies cibles ayant commandé sur la période / pharmacies cibles (cahier §8).
Les pharmacies cibles sont identifiées par `D_Client[dn_cible] = "oui"`.

```dax
DN % =
VAR Cibles =
    CALCULATE ( DISTINCTCOUNT ( D_Client[id_client] ), D_Client[dn_cible] = "oui" )
VAR CiblesServies =
    CALCULATE (
        DISTINCTCOUNT ( F_Ventes[ref_partenaire] ),
        D_Client[dn_cible] = "oui",
        F_Ventes[ca_net] > 0
    )
RETURN
    DIVIDE ( CiblesServies, Cibles )
```

```dax
Objectif DN =
CALCULATE (
    AVERAGE ( F_Objectifs_Com[valeur_cible] ),
    F_Objectifs_Com[type_objectif] = "DN",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
% Atteinte DN = DIVIDE ( [DN %], [Objectif DN] )
```

```dax
-- écart exprimé en POINTS de DN (DN % et Objectif DN étant des fractions)
Écart DN (pts) = ( [DN %] - [Objectif DN] ) * 100
```

```dax
Palier DN =
VAR p = [% Atteinte DN]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( p ), BLANK (),
        p >= 1.20, 4,
        p >= 1.00, 3,
        p >= 0.90, 2,
        p >= 0.75, 1,
        0
    )
```

> **Variante « progression » (recommandée pour la direction)** : comme l'objectif DN est de
> *progresser* d'une valeur de départ vers une cible (ex. 50 % → 60 %), un taux d'atteinte fondé
> sur la progression est plus juste que `DN % / Objectif DN`. Mesure optionnelle :
> ```dax
> % Progression DN =
> DIVIDE ( [DN %] - [Valeur Départ DN], [Objectif DN] - [Valeur Départ DN] )
> ```
> (idem pour l'implantation). Si vous l'adoptez, remplacez `[% Atteinte DN]` par
> `[% Progression DN]` dans `Palier DN`.

---

## 3. 🏪 Implantation

Taux d'implantation = références implantées / références cibles, à partir du référentiel
`D_Ref_Implantation` (cahier §8 : en V1, la vente Odoo sert de preuve d'implantation —
colonne `implante = "OUI"`).

```dax
Références Cible = COUNTROWS ( D_Ref_Implantation )
```

```dax
Références Implantées =
CALCULATE ( COUNTROWS ( D_Ref_Implantation ), D_Ref_Implantation[implante] = "OUI" )
```

```dax
Taux Moyen Implantation = DIVIDE ( [Références Implantées], [Références Cible] )
```

```dax
Objectif Implantation =
CALCULATE (
    AVERAGE ( F_Objectifs_Com[valeur_cible] ),
    F_Objectifs_Com[type_objectif] = "Implantation",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
% Atteinte Implantation = DIVIDE ( [Taux Moyen Implantation], [Objectif Implantation] )
```

```dax
Écart Implantation (pts) = ( [Taux Moyen Implantation] - [Objectif Implantation] ) * 100
```

```dax
Palier Implantation =
VAR p = [% Atteinte Implantation]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( p ), BLANK (),
        p >= 1.20, 4,
        p >= 1.00, 3,
        p >= 0.90, 2,
        p >= 0.75, 1,
        0
    )
```

---

## 4. 🔄 Réactivation Clients

Client réactivé = client cible ayant commandé pendant le trimestre alors que sa commande
précédente datait de **plus de 90 jours** avant sa première commande de la période (seuil
dormance à valider — cahier §15). Les nouveaux clients (aucune commande antérieure) sont exclus.

```dax
Nombre Clients Réactivés =
VAR SeuilDormance = 90
RETURN
    COUNTROWS (
        FILTER (
            VALUES ( F_Ventes[ref_partenaire] ),
            VAR PremiereCmdPeriode =
                CALCULATE ( MIN ( F_Ventes[date_facturation] ), F_Ventes[ca_net] > 0 )
            VAR DerniereCmdAvant =
                CALCULATE (
                    MAX ( F_Ventes[date_facturation] ),
                    ALL ( D_Date ),
                    F_Ventes[date_facturation] < PremiereCmdPeriode,
                    F_Ventes[ca_net] > 0
                )
            RETURN
                NOT ISBLANK ( PremiereCmdPeriode )
                    && NOT ISBLANK ( DerniereCmdAvant )
                    && PremiereCmdPeriode - DerniereCmdAvant > SeuilDormance
        )
    )
```

```dax
Objectif Réactivation =
CALCULATE (
    SUM ( F_Objectifs_Com[valeur_cible] ),
    F_Objectifs_Com[type_objectif] = "Reactivation",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
% Atteinte Réactivation = DIVIDE ( [Nombre Clients Réactivés], [Objectif Réactivation] )
```

```dax
Écart Réactivation = [Nombre Clients Réactivés] - [Objectif Réactivation]
```

```dax
Palier Réactivation =
VAR p = [% Atteinte Réactivation]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( p ), BLANK (),
        p >= 1.20, 4,
        p >= 1.00, 3,
        p >= 0.90, 2,
        p >= 0.75, 1,
        0
    )
```

---

## 5. ⭐ Nouveautés

Nombre de produits **nouveauté** effectivement commandés (implantés) sur la période. Nécessite
`D_Produit[nouveaute] = "OUI"` (cf. §0.2).

```dax
Nombre Nouveautés =
CALCULATE (
    DISTINCTCOUNT ( F_Ventes[code_produit] ),
    D_Produit[nouveaute] = "OUI",
    F_Ventes[ca_net] > 0
)
```

> **Variante** alignée sur le calcul d'objectif du cahier (« pharmacies ayant commandé la
> nouveauté ») — si l'objectif est exprimé en *nombre de pharmacies* :
> ```dax
> Nombre Nouveautés =
> CALCULATE (
>     DISTINCTCOUNT ( F_Ventes[ref_partenaire] ),
>     D_Produit[nouveaute] = "OUI",
>     F_Ventes[ca_net] > 0
> )
> ```
> Choisissez la variante cohérente avec l'unité de `valeur_cible` (produits vs pharmacies).

```dax
Objectif Nouveautés =
CALCULATE (
    SUM ( F_Objectifs_Com[valeur_cible] ),
    F_Objectifs_Com[type_objectif] = "Nouveaute",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
% Atteinte Nouveautés = DIVIDE ( [Nombre Nouveautés], [Objectif Nouveautés] )
```

```dax
Écart Nouveautés = [Nombre Nouveautés] - [Objectif Nouveautés]
```

```dax
Palier Nouveautés =
VAR p = [% Atteinte Nouveautés]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( p ), BLANK (),
        p >= 1.20, 4,
        p >= 1.00, 3,
        p >= 0.90, 2,
        p >= 0.75, 1,
        0
    )
```

---

## 6. 📈 Mesures de pilotage complémentaires — valeurs de départ

Valeurs mesurées au début du trimestre (colonne `valeur_depart` de la table objectifs).

```dax
Valeur Départ CA =
CALCULATE (
    SUM ( F_Objectifs_Com[valeur_depart] ),
    F_Objectifs_Com[type_objectif] = "CA",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
Valeur Départ DN =
CALCULATE (
    AVERAGE ( F_Objectifs_Com[valeur_depart] ),
    F_Objectifs_Com[type_objectif] = "DN",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
Valeur Départ Implantation =
CALCULATE (
    AVERAGE ( F_Objectifs_Com[valeur_depart] ),
    F_Objectifs_Com[type_objectif] = "Implantation",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
Valeur Départ Réactivation =
CALCULATE (
    SUM ( F_Objectifs_Com[valeur_depart] ),
    F_Objectifs_Com[type_objectif] = "Reactivation",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

```dax
Valeur Départ Nouveautés =
CALCULATE (
    SUM ( F_Objectifs_Com[valeur_depart] ),
    F_Objectifs_Com[type_objectif] = "Nouveaute",
    TREATAS ( VALUES ( D_Date[annee_trimestre] ), F_Objectifs_Com[annee_trimestre] )
)
```

---

## 7. 🎯 KPI Objectifs Trimestriels — synthèse (page complète)

Les mesures CA Trimestre, Objectif CA Trimestre, DN %, Objectif DN, Taux Moyen Implantation,
Objectif Implantation, Nombre Clients Réactivés, Objectif Réactivation, Nombre Nouveautés,
Objectif Nouveautés sont **déjà définies ci-dessus** : réutilisez-les directement.

Les mesures de synthèse suivantes les agrègent.

```dax
-- moyenne simple des 5 taux d'atteinte (plafonnés à 100 % pour ne pas masquer un retard
-- par un dépassement sur un autre KPI)
% Atteinte Global =
AVERAGEX (
    {
        MIN ( [% Atteinte CA], 1 ),
        MIN ( [% Atteinte DN], 1 ),
        MIN ( [% Atteinte Implantation], 1 ),
        MIN ( [% Atteinte Réactivation], 1 ),
        MIN ( [% Atteinte Nouveautés], 1 )
    },
    [Value]
)
```

```dax
-- somme des niveaux de paliers atteints sur les 5 KPI (0 à 20)
Nombre de Paliers Atteints =
[Palier CA] + [Palier DN] + [Palier Implantation]
    + [Palier Réactivation] + [Palier Nouveautés]
```

```dax
-- nombre de KPI dont l'objectif est atteint (atteinte >= 100 %), sur 5
Nombre d'Objectifs Atteints =
VAR liste =
    {
        [% Atteinte CA],
        [% Atteinte DN],
        [% Atteinte Implantation],
        [% Atteinte Réactivation],
        [% Atteinte Nouveautés]
    }
RETURN
    COUNTROWS ( FILTER ( liste, [Value] >= 1 ) )
```

```dax
-- score pondéré (pondérations ajustables — cf. §0.3). Chaque taux est plafonné à 120 %.
Score Commercial Trimestriel =
VAR pCA = 0.40
VAR pDN = 0.20
VAR pImp = 0.15
VAR pReac = 0.15
VAR pNouv = 0.10
RETURN
    pCA * MIN ( [% Atteinte CA], 1.2 )
        + pDN * MIN ( [% Atteinte DN], 1.2 )
        + pImp * MIN ( [% Atteinte Implantation], 1.2 )
        + pReac * MIN ( [% Atteinte Réactivation], 1.2 )
        + pNouv * MIN ( [% Atteinte Nouveautés], 1.2 )
```

```dax
-- ⚠️ Réservé vue direction / manager (RLS). Classement des délégués sur le score.
Classement Commercial =
IF (
    NOT ISBLANK ( [Score Commercial Trimestriel] ),
    RANKX (
        ALL ( D_Delegue[delegue] ),
        [Score Commercial Trimestriel],
        ,
        DESC,
        DENSE
    )
)
```

```dax
-- ⚠️ CONFIDENTIEL — ne JAMAIS exposer dans la vue commerciale (cahier §4).
-- Barème exemple : prime proportionnelle au score au-delà d'un seuil de déclenchement.
Prime Potentielle Trimestrielle =
VAR PrimeMax = 2000
VAR SeuilDeclenchement = 0.70
VAR s = [Score Commercial Trimestriel]
RETURN
    IF (
        s >= SeuilDeclenchement,
        ROUND ( PrimeMax * DIVIDE ( s - SeuilDeclenchement, 1 - SeuilDeclenchement ), 2 ),
        0
    )
```

---

## 8. Récapitulatif & points à valider par la direction (cahier §15)

| Sujet | Décision attendue |
|---|---|
| Seuils de paliers | 75 / 90 / 100 / 120 % proposés — à confirmer |
| Atteinte DN/Implantation | taux brut (actuel/cible) **ou** progression (actuel−départ)/(cible−départ) ? |
| Unité Nouveautés | nombre de produits **ou** nombre de pharmacies touchées ? |
| Seuil dormance réactivation | 90 j proposé (90 ou 180 j — cahier §8/§15) |
| Pondérations du score | 40/20/15/15/10 proposées |
| Barème de prime | prime max + seuil de déclenchement — **confidentiel, vue direction uniquement** |

**Sécurité (RLS)** : `Classement Commercial` et `Prime Potentielle Trimestrielle` ne doivent
apparaître que dans la vue manager/direction. Dans le rapport commercial, masquez ces mesures
(le cahier §4 interdit d'afficher prime et données d'autres territoires aux délégués).
