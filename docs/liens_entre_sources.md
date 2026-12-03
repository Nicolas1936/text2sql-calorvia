# Les liens entre les sources

Détail des liens entre l'ERP, la comptabilité et la paie, avec des exemples tirés des données et les pièges à connaître. Le résumé est dans le [README](../README.md).

Il n'y a pas de clé commune propre entre les trois systèmes : ils ont été achetés à des époques différentes. Les formats ne sont pas toujours identiques d'un côté à l'autre. Les exemples ci-dessous sont tirés des données.

| Objet | ERP | Comptabilité | Paie |
|---|---|---|---|
| Facture client | `VTE_FACT.FAC_NUM` | `ecriture.reference_externe` (journal `VEN`) | |
| Facture fournisseur d'articles | `ACH_FACT.AF_NUM_FRN` | `ecriture.reference_externe` (journal `ACH`) | |
| Client | `CLI_CLIENT.CLI_TVA` | `tiers.numero_tva` | |
| Fournisseur, transporteur | `FRN_FOURNISSEUR.FRN_TVA`, `LOG_TRANSP.TRP_TVA` | `tiers.numero_tva` | |
| Commercial | `VDR_VENDEUR.VDR_MATRICULE` | | `employees.employee_id` |
| Compte comptable | `ART_FAMILLE.FAM_CPT_VENTE`, `ART_FAMILLE.FAM_CPT_ACHAT` | `plan_comptable.numero_compte` | `pay_elements.gl_account` |
| Centre de coût | | `centre_analytique.code_centre` | `cost_centers.gl_cost_center` |
| Site | `SOC_SITE.SIT_CODE` | `centre_analytique.site` | `work_sites.site_code` |
| Calcul de paie | | `ecriture.reference_externe` (journal `SAL`) | `payroll_runs.run_id` |

## 1. Facture client (ERP → Compta)

| ERP `VTE_FACT.FAC_NUM` | Compta `ecriture.reference_externe` (journal `VEN`) |
|---|---|
| `FA25-00001` | `FA25-00001` (écriture 2, pièce `VEN-2025-00001`, libellé « Facture FA25-00001 Distrinergie SA ») |

Le format est identique des deux côtés.

```sql
-- Compta
SELECT * FROM ecriture WHERE code_journal='VEN' AND reference_externe='FA25-00001';
-- ERP
SELECT * FROM VTE_FACT WHERE FAC_NUM = N'FA25-00001';
```

## 2. Facture fournisseur (ERP → Compta)

| ERP `ACH_FACT.AF_NUM_FRN` | Compta `ecriture.reference_externe` |
|---|---|
| `PF/2025/0025` (Polyform, 13/01/2025) | `PF/2025/0025` (écriture 276, journal `ACH`) |

- La même référence apparaît aussi dans le journal `BQ1` : le paiement du 06/03/2025 (écriture 2400) porte `PF/2025/0025` comme référence, alors qu'il regroupe 4 factures dans son libellé.
- Il faut donc filtrer sur `code_journal='ACH'`, sinon on compte deux écritures pour la même facture.
- Le numéro vient du fournisseur et n'est pas unique entre fournisseurs : joindre aussi sur le tiers.

## 3. Client, fournisseur, transporteur (par le n° de TVA)

Le format diffère entre les systèmes : il faut normaliser en supprimant les espaces et les points.

| Objet | ERP | Compta `tiers.numero_tva` |
|---|---|---|
| Client Distrinergie SA | `CLI_TVA` = `BE0236099757` | `BE 0236.099.757` (id_tiers 271, `C10813`) |
| Fournisseur Kompra GmbH | `FRN_TVA` = `DE811447093` | `DE 811447093` (id_tiers 380, `F20003`) |
| Transporteur TransArdenne SA | `TRP_TVA` = `BE0446712093` | `BE 0446.712.093` (id_tiers 421, `F20126`) |

Les codes diffèrent aussi (`CL00001` en ERP contre `C10813` en compta, `F0001` contre `F20003`) : ne pas joindre sur les codes.

```sql
-- Postgres
SELECT t.* FROM tiers t
WHERE REPLACE(REPLACE(t.numero_tva,' ',''),'.','') = 'BE0236099757';
```

## 4. Commercial (ERP → Paie)

| ERP `VDR_VENDEUR.VDR_MATRICULE` | Paie `employees.employee_id` |
|---|---|
| `10398` (Benoît Gillet, code `BGI`) | `M10398` (Gillet Benoît) |

Le préfixe `M` est absent côté ERP : joindre avec `'M' || VDR_MATRICULE` (ou `CONCAT('M', …)` sous SQL Server).

## 5. Compte comptable (ERP et Paie → Compta)

| Source | Valeur | Compta `plan_comptable.numero_compte` |
|---|---|---|
| ERP `ART_FAMILLE.FAM_CPT_VENTE` (famille `PAC`) | `700100` | `700100` Ventes de pompes à chaleur Aéris |
| ERP `ART_FAMILLE.FAM_CPT_ACHAT` (famille `ACC`) | `604000` | `604000` Achats de marchandises |
| Paie `pay_elements.gl_account` (`SAL_BASE`) | `620300` | `620300` Rémunérations des employés |
| Paie `pay_elements.gl_account` (`SAL_HORAIRE`) | `620200` | `620200` Rémunérations des ouvriers |

Le format est identique des deux côtés.

## 6. Centre de coût (Paie → Compta)

| Paie `cost_centers.gl_cost_center` | Compta `centre_analytique.code_centre` |
|---|---|
| `NAM-DIR` (cost_center_code `110`, Direction générale) | `NAM-DIR` (Direction générale, site `NAM`) |

Utiliser `gl_cost_center` et non `cost_center_code` (`110`), qui est propre à la paie.

## 7. Site (ERP, Compta, Paie)

Le code du site n'est pas le même dans les trois systèmes.

| Site | ERP `SOC_SITE.SIT_CODE` | Compta `centre_analytique.site` | Paie `work_sites.site_code` |
|---|---|---|---|
| Siège de Namur | `NAM` | `NAM` | `NAMUR` |
| Usine de Seneffe | `SEN` | `SEN` | `SENEFFE` |

ERP et compta sont alignés. La paie utilise des codes longs, sans équivalent exact : la correspondance passe par le nom du site, ou par le préfixe de `gl_cost_center` (`cost_centers` associe `site_code` = `NAMUR` à `gl_cost_center` = `NAM-DIR`, dont le préfixe est `NAM`).

## 8. Calcul de paie (Paie → Compta)

Ce lien est le plus piégeux : le format change selon la période.

| Période | Compta `ecriture.reference_externe` (journal `SAL`) | Paie |
|---|---|---|
| 01–05/2025 | `PAIE-202501` … `PAIE-202505` (reprise manuelle de l'ancien secrétariat social) | Aucun `run_id` : ces mois n'existent pas dans `payroll_runs`. |
| À partir de 06/2025 | `RUN-1` (paie 06/2025), `RUN-2`, … | `payroll_runs.run_id` = `1` : retirer le préfixe `RUN-`. |
| 04/2026 | `RUN-12+RUN-10` | Deux runs sur une seule écriture : la paie mensuelle 04/2026 (`run_id` 12) et la correction de février 2026 (`run_id` 10, `run_type` = `CORRECTION`, prime d'équipe de nuit non calculée à Gand, payée le 24/03/2026). |
| Tous les mois | `FR-202501` … `FR-202605` (bureau de Lille, prestataire externe) | Absents de la paie. |

- Les numéros de run ne suivent pas l'ordre des mois : `run_id` 10 est une correction de février 2026, créée après la paie mensuelle de février (9) et avant celle de mars (11). Utiliser `payroll_runs.period_month` et `run_type` pour retrouver le mois de paie.
- Pour joindre, extraire les numéros de `reference_externe` avec une regex (`RUN-(\d+)`) et gérer le cas `+`.
