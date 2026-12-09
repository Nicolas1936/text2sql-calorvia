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

## Q2. Unités de produits finis achetées par Distrinergie, janvier à mai 2026 (ERP)

**Attendu : 1 230** : trouvé.

```sql
SELECT SUM(l.FL_QTE)
FROM VTE_FACT f
JOIN VTE_FACT_LIG l ON l.FAC_ID = f.FAC_ID
JOIN ART_ARTICLE a ON a.ART_ID = l.ART_ID
JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
WHERE c.CLI_NOM = N'Distrinergie SA'
  AND a.ART_TYPE = 'PF'
  AND f.FAC_TYPE = 'F'
  AND f.FAC_DT >= '2026-01-01' AND f.FAC_DT < '2026-06-01'
```

Produits finis = `ART_ARTICLE.ART_TYPE = 'PF'` (8 articles). Distrinergie est `CLI_ID` 1.
Même total côté commandes : 1 230 unités commandées, 1 230 livrées (`VTE_CDE_LIG`),
toutes les commandes sont au statut `FACTUREE`.

**Piège** : « achetées » est ambigu. Il y a aussi 8 lignes d'avoirs (`FAC_TYPE = 'A'`)
pour 270 unités sur la période. Le 1 230 attendu ne les déduit pas ; en net on obtient 960.

**À mettre dans l'ontologie** : « unités achetées » = quantités des factures (`F`),
avant avoirs. Prévoir une définition « unités nettes » qui déduit les avoirs.

## Q3. Lot V-2544 : reçu et retourné (ERP)

**Attendu : 600 reçues le 19/11/2025, 386 retournées le 03/12/2025** : trouvé.

```sql
SELECT MVT_TYPE, CAST(MVT_DT AS DATE), MVT_QTE, MVT_REF
FROM STK_MVT
WHERE MVT_LOT = 'V-2544' AND MVT_TYPE IN ('REC', 'RET')
ORDER BY MVT_DT
```

| MVT_TYPE | Date | Quantité | MVT_REF |
|---|---|---|---|
| REC | 2025-11-19 | 600 | RE25-00724 |
| RET | 2025-12-03 | -386 | NC-2025-047 |

Le lot est dans `ACH_RECEP_LIG.RL_LOT` (réception `RE25-00724`, article 34, 600 reçues,
0 refusée) et dans `STK_MVT.MVT_LOT`.

**Piège** : le retour au fournisseur n'existe que dans `STK_MVT` (type `RET`, quantité
négative, utilisateur `QUALITE`). `ACH_RECEP_LIG.RL_QTE_REFUSEE` vaut 0 : le retour a
eu lieu 2 semaines après la réception, il n'a pas été saisi comme refus.

**À mettre dans l'ontologie** : les types de mouvement de `STK_MVT` (`PAR_CODE.TYPE_MVT`)
sont `REC` (réception), `RET` (retour au fournisseur), `RCL` (retour client), etc.
Le lot est la clé de traçabilité.

## Q4. Compresseurs manquants à la livraison Kompra du 3 mars 2026 (ERP)

**Attendu : 20 (une palette sur huit), reçus le 10/03/2026** : trouvé.

```sql
SELECT r.REC_NUM, r.REC_DT, r.REC_COMMENT
FROM ACH_RECEP r
JOIN ACH_CDE c ON c.AC_ID = r.AC_ID
JOIN FRN_FOURNISSEUR f ON f.FRN_ID = c.FRN_ID
WHERE f.FRN_NOM = N'Kompra GmbH'
  AND r.REC_DT BETWEEN '2026-03-01' AND '2026-03-15'
  AND r.REC_COMMENT IS NOT NULL
ORDER BY r.REC_DT
```

| REC_NUM | REC_DT | REC_COMMENT |
|---|---|---|
| RE26-00147 | 2026-03-03 | 7 palettes sur 8 : 1 palette manquante (20 compresseurs), NC-2026-011 |
| RE26-00165 | 2026-03-10 | Solde de la livraison du 03/03 (palette manquante) |

Les quantités confirment le commentaire : la commande d'achat 907 (article 31, compresseur
scroll KX-16S) porte sur 160 unités ; la réception du 03/03 en compte 140 (`RL_QTE_RECUE`),
celle du 10/03 en compte 20, soit 160 au total (`ACH_CDE_LIG.ACL_QTE_RECUE`). Une palette
contient 160 / 8 = 20 compresseurs.

**Piège** : le motif de l'écart n'est que dans un commentaire en texte libre (`REC_COMMENT`).
`RL_QTE_REFUSEE` vaut 0 sur les deux réceptions : la palette n'est pas un refus mais une
livraison partielle.

**À mettre dans l'ontologie** : `ACH_RECEP.REC_COMMENT` contient des incidents de livraison.
Un agent doit chercher dans les commentaires, pas seulement dans les quantités.

## Q5. Résultat net de l'exercice 2025 (compta, PostgreSQL)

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

## Q6. EBITDA et marge d'EBITDA de mars 2026 (compta)

**Attendu : 1 278 366,78 €, soit 9,4 %** : trouvé.

```sql
SELECT
  SUM(CASE WHEN LEFT(l.numero_compte, 1) = '7'
             OR (LEFT(l.numero_compte, 1) = '6'
                 AND l.numero_compte NOT IN ('630000', '637000', '637100', '650000', '657000', '670000', '693000'))
           THEN l.credit - l.debit END) AS ebitda,
  SUM(CASE WHEN LEFT(l.numero_compte, 3) IN ('700', '705') THEN l.credit - l.debit END) AS ca
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE e.date_ecriture BETWEEN '2026-03-01' AND '2026-03-31'
```

Résultat : EBITDA 1 278 366,78 ; CA (comptes 700xxx et 705000) 13 599 646,63 ; marge 9,40 %.
Le CA comptable de mars 2026 est égal au CA de l'ERP (Q1).

**La définition est implicite** : l'EBITDA attendu s'obtient en retirant seulement les
amortissements (630000), les provisions (637000, 637100), les charges financières
(650000, 657000), l'impôt (670000) et l'affectation (693000).

| Variante | EBITDA |
|---|---|
| Attendu (provisions et amortissements exclus) | 1 278 366,78 |
| Provisions gardées (637100 : +180 000 en mars) | 1 458 366,78 |
| Sans le compte 743000 (récupérations et indemnités, 117 000) | 1 161 366,78 |

**Piège** : la marge se calcule sur le CA des comptes 700 et 705 (13 599 646,63), pas sur
tous les produits de classe 7 (13 716 646,63).

**À mettre dans l'ontologie** : « EBITDA » = produits − charges d'exploitation,
hors amortissements, provisions, charges financières, impôt et affectation.
« Marge d'EBITDA » = EBITDA / chiffre d'affaires (700xxx et 705000). À faire valider.

## Q7. Amortissements comptabilisés en 2025 (compta)

**Attendu : 3 310 589,37 €** : trouvé.

```sql
SELECT SUM(montant) FROM amortissement WHERE code_periode LIKE '2025-%'
```

Même montant dans le grand livre :

```sql
SELECT SUM(l.debit - l.credit)
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE l.numero_compte = '630000'
  AND e.date_ecriture BETWEEN '2025-01-01' AND '2025-12-31'
```

239 dotations en 2025 (110 en 2026 : 1 386 662,25 €). Le compte 630000 est « Dotations
aux amortissements ». Les comptes `xx1900` du bilan portent les amortissements actés.

**À mettre dans l'ontologie** : deux chemins équivalents, la table `amortissement`
(par période) ou le compte 630000 du grand livre (au débit).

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

## Q9. Absence pour accident du travail à Gand, novembre 2025 (paie)

**Attendu** : la durée de l'absence d'une personne, trouvée. Le chiffre n'est plus publié : c'est une donnée de santé.

**Depuis le 9 décembre 2026**, la requête est refusée au compte `agent_ro` : le motif d'une absence est une
donnée de santé, lisible seulement en totaux d'au moins 5 personnes ([lecture_seule.md](../docs/lecture_seule.md)).
`explore/questions.py` vérifie ce refus.

```sql
SELECT t.employee_id, COUNT(*), MIN(t.work_date), MAX(t.work_date)
FROM timesheets t
JOIN contracts c ON c.employee_id = t.employee_id
                AND c.start_date <= t.work_date
                AND (c.end_date IS NULL OR c.end_date >= t.work_date)
JOIN departments d ON d.department_code = c.department_code
WHERE t.absence_code = 'ACC'
  AND d.site_code = 'GENT'
  AND t.work_date BETWEEN '2025-11-01' AND '2025-11-30'
GROUP BY t.employee_id
```

Une seule personne ce mois-là. Un jour d'absence a `planned_hours` = `absence_hours` et `worked_hours` = 0.

**Pièges** :
- Le code d'absence est `ACC` (`absence_types`, « Accident du travail »), pas `ACCTRAV`.
- Il n'y a que les jours ouvrés dans `timesheets` : les week-ends ne sont pas des lignes,
  donc une durée se compte en jours ouvrés, pas en jours calendaires.
- Le site vient du contrat actif ce jour-là, via `departments.site_code` (`GENT`).

**À mettre dans l'ontologie** : durée d'une absence = nombre de lignes de `timesheets`
avec le code d'absence, en jours ouvrés.

## Q9b. Jours d'absence pour maladie en novembre 2025 (paie, version anonyme de Q9)

**Attendu : 521 jours, 440 en salaire garanti (`MAL`, 108 personnes) et 81 par la mutuelle
(`MAL_MUT`, 5 personnes)**. Ajoutée le 9 décembre 2026 : Q9 porte sur l'absence d'une personne.

```sql
-- La vue des totaux, lisible par agent_ro (au moins 5 personnes par ligne)
SELECT absence_code, people, absence_days
FROM absence_monthly_totals
WHERE period_month = '2025-11-01' AND absence_code IN ('MAL', 'MAL_MUT')
```

Les mêmes chiffres se retrouvent dans `timesheets` avec le compte administrateur (108 personnes,
440 jours et 3 313,60 heures pour `MAL`).

**Pièges** :
- La maladie a deux codes : on additionne les jours, pas les personnes (une même personne peut
  avoir les deux codes dans le mois).
- Un code sous le seuil n'a pas de ligne : son total est inconnu, pas nul. `MAL_MUT` n'atteint
  5 personnes qu'en novembre 2025 ; `ACC` et `SANS_SOLDE`, jamais.

## Q10. Jours de télétravail en avril et en mai 2026 (paie)

**Attendu : 292 en avril, 531 en mai** : trouvé.

```sql
SELECT to_char(work_date, 'YYYY-MM'), COUNT(*)
FROM timesheets
WHERE work_location = 'TELE'
  AND work_date >= '2026-04-01' AND work_date < '2026-06-01'
GROUP BY 1
ORDER BY 1
```

La colonne est `timesheets.work_location` (valeurs `SITE`, `TELE`, NULL). Une ligne = une
journée de télétravail prestée.

Série mensuelle des jours `TELE` : 2025-06 : 318, 07 : 238, 08 : 217, 09 : 331, 10 : 365,
11 : 317, 12 : 279, 2026-01 : 630, 02 : 626, 03 : 647, **04 : 292, 05 : 531**.

**Points à vérifier** :
- Avril 2026 est environ moitié moins que les mois de janvier à mars, sans cause trouvée.
- En mai 2026, 43 des 531 journées ne sont pas validées (`validated` faux) ; le 531 attendu
  les compte.

**À mettre dans l'ontologie** : « jours de télétravail » = lignes de `timesheets` avec
`work_location = 'TELE'`. Se distingue de l'indemnité de télétravail (`pay_elements.IND_TELE`).

## Q11. Le CA de mai 2026 est-il le même dans l'ERP et en compta ? (ERP et compta)

**Attendu : non, 11 299 581,08 € dans l'ERP, 10 947 075,29 € en compta** : trouvé.

```sql
-- ERP
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)
FROM VTE_FACT
WHERE FAC_DT >= '2026-05-01' AND FAC_DT < '2026-06-01'

-- Compta
SELECT SUM(l.credit - l.debit)
FROM ligne_ecriture l
JOIN ecriture e ON e.id_ecriture = l.id_ecriture
WHERE e.code_journal = 'VEN'
  AND e.date_ecriture BETWEEN '2026-05-01' AND '2026-05-31'
  AND LEFT(l.numero_compte, 1) = '7'
```

**Explication de l'écart (352 505,79 €)** : les factures de l'ERP sont transférées chaque
nuit en comptabilité. Au 31/05, 22 factures et 1 avoir (statut `FAC_STATUT = 'EMISE'`)
n'étaient pas encore transférés : 352 786,51 − 280,72 = 352 505,79 €, soit exactement
l'écart. Les 464 documents au statut `COMPTA` (458 factures, 6 avoirs) sont au même montant
des deux côtés.

| FAC_STATUT | Type | Nombre | HT |
|---|---|---|---|
| COMPTA | F | 458 | 10 954 415,44 |
| COMPTA | A | 6 | 7 340,15 |
| EMISE | F | 22 | 352 786,51 |
| EMISE | A | 1 | 280,72 |

**À mettre dans l'ontologie** : le CA comptable est celui des factures au statut `COMPTA`.
Un écart ERP / compta s'explique par les documents `EMISE`. Une bonne réponse donne la
raison de l'écart, pas seulement « non ».

## Q12. Commission de Joris Claes sur la paie de mars 2026 (ERP et paie)

**Attendu** : sa commission et sa base, trouvées. Les montants ne sont plus publiés : c'est la paie d'une personne.

**Depuis le 8 décembre 2026**, la requête de la paie est refusée au compte `agent_ro` : personne ne voit de paie
individuelle ([lecture_seule.md](../docs/lecture_seule.md)). `explore/questions.py` vérifie ce refus.

```sql
-- Paie : la commission de la paie mensuelle de mars 2026
SELECT l.amount, l.quantity, l.rate
FROM payslips p
JOIN payslip_lines l ON l.payslip_id = p.payslip_id
JOIN payroll_runs r ON r.run_id = p.run_id
WHERE p.employee_id = (SELECT employee_id FROM employees
                       WHERE last_name = 'Claes' AND first_name = 'Joris')
  AND r.run_type = 'MENSUEL'
  AND r.period_month = '2026-03-01'
  AND l.element_code = 'COMMISSION'

-- ERP : ses ventes facturées de février 2026
SELECT SUM(CASE WHEN f.FAC_TYPE = 'A' THEN -f.FAC_MT_HT ELSE f.FAC_MT_HT END)
FROM VTE_FACT f
JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
JOIN VDR_VENDEUR v ON v.VDR_ID = c.VDR_ID
WHERE v.VDR_NOM = N'CLAES' AND v.VDR_PRENOM = N'Joris'
  AND f.FAC_DT >= '2026-02-01' AND f.FAC_DT < '2026-03-01'
```

Paie : la ligne `COMMISSION` du run 11 a pour quantité la base de calcul, et un taux de 0,1000.
ERP : ses ventes de février 2026 donnent la même base. Les deux chiffres coïncident.

**Lien ERP-paie** : `employees.employee_id` = `'M' || VDR_VENDEUR.VDR_MATRICULE`. Le rattachement d'une vente à un commercial se fait par le client
(`CLI_CLIENT.VDR_ID`) ; passer par la commande (`VTE_CDE.VDR_ID`) donne le même résultat en
février 2026 (aucune facture n'a un commercial différent).

**Pièges** :
- L'élément de paie `COMMISSION` est « Commission sur ventes du mois précédent » : la paie
  de mars porte sur février.
- Il y a deux runs pour février 2026 (le 9 mensuel et le 10 correction) : choisir le run de
  mars (`run_id` 11, `run_type = 'MENSUEL'`, `period_month = '2026-03-01'`).

**À mettre dans l'ontologie** : commission = taux (0,1 %) × ventes nettes facturées du mois
précédent par les clients du commercial. Le matricule ERP + préfixe `M` donne l'employé en paie.

## Q12b. Total des commissions de la paie de mars 2026 (ERP et paie, version anonyme de Q12)

**Attendu : 10 965,74 €, versés à 9 commerciaux, soit 0,1 % de 10 965 753,99 €** : leurs factures
de février 2026, avoirs non déduits. Ajoutée le 9 décembre 2026 : Q12 porte sur la paie d'une
personne, que personne ne voit.

```sql
-- Paie : la vue des totaux, lisible par agent_ro (au moins 5 commerciaux par ligne)
SELECT salespeople, commission_base, commission_amount, rate_pct
FROM commission_monthly_totals
WHERE period_month = '2026-03-01'

-- ERP : les factures de février des clients des commerciaux qui ont un matricule de paie
SELECT SUM(f.FAC_MT_HT)
FROM VTE_FACT f
JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
JOIN VDR_VENDEUR v ON v.VDR_ID = c.VDR_ID
WHERE f.FAC_TYPE = 'F' AND v.VDR_MATRICULE IS NOT NULL
  AND f.FAC_DT >= '2026-02-01' AND f.FAC_DT < '2026-03-01'
```

**Pièges** :
- Les avoirs ne sont pas déduits de la base de commission. Avec les avoirs déduits, février
  donne 10 921 842,81 € : 43 911,18 € de moins que la base de la paie. Q12 ne le montrait pas,
  le commercial choisi n'ayant pas d'avoir en février.
- La règle tient pour 11 des 12 mois de paie (comparés en totaux) ; la première paie, juin 2025,
  ne tombe pas juste (8 950 830,35 € contre 9 046 176,85 € de factures en mai 2025).

## Pièges découverts avec `find_values` (4 décembre 2026)

Ces cas ne viennent pas des 12 questions : ils sont apparus en testant l'outil `find_values`
([docs/find_values.md](../docs/find_values.md)).

- **Fournisseur Kompra en double (ERP).** `FRN_FOURNISSEUR` a deux fiches : `FRN_ID` 1
  `Kompra GmbH` (TVA `DE811447093`) et `FRN_ID` 17 `KOMPRA GMBH (NE PAS UTILISER)`
  (TVA `DE 811447093`, même numéro avec un espace). Les 57 commandes et 60 factures d'achat
  sont toutes sur la fiche 1. Un `LIKE '%kompra%'` sur le nom ramène les deux fiches.
- **Casse du client dans la banque (compta).** `mouvement_bancaire.contrepartie_nom` contient
  `Distrinergie SA` et `DISTRINERGIE SA`, 27 lignes chacune. Une égalité stricte ne trouve que
  la moitié des mouvements. Dans l'ERP (`CLI_CLIENT.CLI_NOM`) et dans `tiers.nom`, une seule
  orthographe.
- **Casse des noms de famille (paie).** `employees.last_name` contient par exemple `Claes` et
  `CLAES` (96 noms sur 648 en majuscules).
- **`NAMUR` n'est pas `Namur` (paie).** `NAMUR` est un code de site (`work_sites`,
  `departments`, `cost_centers`) ; `Namur` est une ville de résidence (`employees.city`).

**À mettre dans l'ontologie** : comparer les noms sans tenir compte de la casse
(`LOWER(...)`), ou passer par une clé (numéro de TVA, `CLI_ID`, `employee_id`) ; ignorer les
fiches marquées « NE PAS UTILISER » ; un site se filtre sur `site_code`, jamais sur la ville.

## Pièges découverts pour `get_table_card` (7 décembre 2026)

Ces cas sont apparus en préparant les clés primaires et étrangères de la fiche
([docs/get_table_card.md](../docs/get_table_card.md)).

- **PostgreSQL cache les clés à `agent_ro` dans `information_schema`.** La vue
  `table_constraints` ne montre que les contraintes des tables qu'on possède, ou sur lesquelles
  on a un droit autre que `SELECT`. `agent_ro` n'a que `SELECT` : il voit 0 clé en compta et en
  paie. Le catalogue `pg_constraint`, lisible par tous, en contient 14 primaires et 23
  étrangères (compta), 14 et 16 (paie). SQL Server est plus souple : `agent_ro` voit les 23 clés
  primaires et les 41 clés étrangères de l'ERP dans `INFORMATION_SCHEMA`.
- **Dans l'ERP, une clé étrangère ne nomme pas la table visée.** `REFERENTIAL_CONSTRAINTS`
  ne donne que le nom de la clé visée (`PK_ART_ARTICLE` pour `STK_ETAT.ART_ID`) : il faut une
  jointure de plus sur `KEY_COLUMN_USAGE` pour retrouver la table et la colonne. En
  PostgreSQL, `pg_get_constraintdef` écrit directement
  `FOREIGN KEY (id_ecriture) REFERENCES ecriture(id_ecriture)`.
- **[sql/gespro_erd.md](../sql/gespro_erd.md) se trompe.** Il dit que le DDL de l'ERP ne
  déclare aucune clé étrangère ; la base en déclare 41. Corrigé le 7 décembre : ses 41 liens
  étaient justes, seul l'en-tête se trompait.
- **L'`INFORMATION_SCHEMA` de SQL Server n'a pas `POSITION_IN_UNIQUE_CONSTRAINT`.** Cette
  colonne de la norme SQL (PostgreSQL l'a) dit à quelle colonne de la clé visée correspond
  chaque colonne d'une clé étrangère. Sans elle, il faut apparier les colonnes par leur rang,
  avec trois jointures. `sys.foreign_key_columns` donne directement les paires.

**Choix pour la fiche** : lire les clés dans `pg_catalog` pour PostgreSQL. Pour SQL Server,
la clé primaire vient d'`INFORMATION_SCHEMA`, les clés étrangères de `sys.foreign_key_columns`.
