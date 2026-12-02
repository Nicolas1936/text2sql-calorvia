# Notes d'exploration

Chaque question vient de `presentation_sources_calorvia.md`, section 5.
Ces notes servent plus tard à l'ontologie et au RAPPORT.md.

## Q1. CA net HT de mars 2026 (ERP GESPRO, SQL Server)

**Attendu : 13 599 646,63 €** : trouvé.

```sql
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)
FROM VTE_FACT
WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'
```

Décomposition pour mars 2026 :

| FAC_TYPE | Nombre | Somme HT |
|---|---|---|
| F (facture) | 645 | 13 613 526,43 |
| A (avoir) | 6 | 13 879,80 |

13 613 526,43 − 13 879,80 = 13 599 646,63

**Piège** : les avoirs sont dans la même table que les factures (`VTE_FACT`),
avec un montant **positif**. Il faut les soustraire.
Tous les documents de mars ont le statut `COMPTA`.
À vérifier : le sens de `F` et `A` dans `PAR_CODE`.

**À mettre dans l'ontologie** : « chiffre d'affaires net » = somme des factures
moins somme des avoirs (`FAC_TYPE = 'A'`), sur `FAC_MT_HT`, filtré sur `FAC_DT`.

## Q2. Résultat net de l'exercice 2025 (compta, PostgreSQL)

**Attendu : 5 412 000,00 €** : trouvé.

```sql
SELECT SUM(l.credit - l.debit) AS resultat_net
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE e.date_ecriture BETWEEN '2025-01-01' AND '2025-12-31'
  AND LEFT(l.numero_compte, 1) IN ('6', '7')
  AND e.libelle NOT ILIKE 'Affectation%'
```

Principe : produits (classe 7) au crédit, charges (classe 6) au débit.
`credit - debit` donne un montant positif pour les produits et négatif pour
les charges, donc la somme est le résultat.

**Piège** : sans le filtre sur le libellé, le résultat est **0,00**.
L'écriture n° 14123 (OD du 31/12/2025, « Affectation du résultat 2025 :
bénéfice à reporter ») débite le compte 693000 (classe 6) de 5 412 000 € et
crédite le compte 140000 (bilan). Elle solde le compte de résultat.
Même chose pour 2024 (écriture 6044, dividende).

Autres constats :
- Le journal `AN` (à-nouveaux) ne porte que sur le bilan.
- 12 écritures ont le statut `BROUILLARD`, les autres `VALIDEE`.

**À mettre dans l'ontologie** : « résultat net » = produits − charges, en
**excluant les écritures d'affectation du résultat**. Un filtre sur le libellé
est fragile : à certifier avec une règle plus robuste (journal OD, 31/12,
compte 693000 ou 140000).

## Q8. Effectif sous contrat au 31/05/2026 par site (paie)

**Attendu : Gand 190, Herstal 6, Namur 126, Seneffe 287** : trouvé.

```sql
SELECT d.site_code, COUNT(DISTINCT c.employee_id) AS effectif
FROM contracts c
JOIN departments d ON d.department_code = c.department_code
WHERE c.start_date <= '2026-05-31'
  AND (c.end_date IS NULL OR c.end_date >= '2026-05-31')
GROUP BY d.site_code
ORDER BY d.site_code
```

| site_code | effectif |
|---|---|
| GENT | 190 |
| HERSTAL | 6 |
| NAMUR | 126 |
| SENEFFE | 287 |

**Chemin vers le site** : `contracts` n'a pas de colonne de site, seulement
`department_code`. Le site vient de `departments.site_code`
(`employees` n'a pas de site non plus, seulement `exit_date`).

**Pièges** :
- Le code de Gand est `GENT` dans `work_sites`, pas « GAND ».
- Un contrat est actif si `start_date <= date` et si `end_date` est NULL ou
  `>= date` (les CDI n'ont généralement pas de date de fin).
- Il y a une ligne par période de contrat (avenants) : on compte des personnes
  distinctes (`COUNT(DISTINCT employee_id)`).
- Herstal n'existe que depuis le 18/05/2026 (`work_sites.opened_on`) : d'où
  seulement 6 personnes.

Contrôles faits : aucune personne n'a deux contrats actifs au 31/05/2026, et
ajouter la condition sur `employees.exit_date` ne change pas les chiffres.
Types de contrats : 635 CDI et 24 CDD au total.

**À mettre dans l'ontologie** : « effectif » = nombre de personnes distinctes
avec un contrat actif à la date donnée, site obtenu via le département.
