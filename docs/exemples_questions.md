# Les 12 questions d'exemple, avec une ligne de données et le raisonnement

Pour chaque question de la section 5 de la [présentation des sources](../presentation_sources_calorvia.md#5-questions-pour-démarrer) : la question, la réponse attendue, une ligne réelle des bases, ce qu'elle montre et le piège. Les requêtes complètes sont dans [explore/questions.py](../explore/questions.py), et les notes d'exploration dans [explore/notes.md](../explore/notes.md). Les liens entre les bases sont expliqués dans [liens_entre_sources.md](liens_entre_sources.md).

Les montants viennent des bases, interrogées avec le compte `agent_ro`.

---

## Q1

**Question** : Quel est le chiffre d'affaires net facturé (HT) de mars 2026 ?
**Source** : ERP. **Réponse attendue** : 13 599 646,63 €

| FAC_NUM | FAC_TYPE | FAC_DT | FAC_MT_HT | FAC_MOTIF |
|---|---|---|---|---|
| `FA26-01261` | F | 2026-03-02 | 118 831,37 | |
| `AV26-0017` | A | 2026-03-06 | 1 169,10 | RETOUR |

- **Ce que ça montre** : factures et avoirs sont dans la même table `VTE_FACT`. Le préfixe du numéro (`FA` ou `AV`) et `FAC_TYPE` les distinguent.
- **Le calcul** : en mars, 645 factures totalisent 13 613 526,43 €. 6 avoirs totalisent 13 879,80 €. Le net est 13 613 526,43 − 13 879,80 = 13 599 646,63 €.
- **Le piège** : l'avoir est enregistré avec un montant **positif**. Un agent qui additionne tout trouve 13 627 406,23 €, soit 27 759,60 € de trop.

---

## Q2

**Question** : Combien d'unités de produits finis Distrinergie a-t-il achetées de janvier à mai 2026 ?
**Source** : ERP. **Réponse attendue** : 1 230

| Facture | Date | Article | Qté | Prix unitaire | Montant HT |
|---|---|---|---|---|---|
| `FA26-00050` | 2026-01-06 | VD45 Ventis D450 | 8 | 4 330 | 20 784 |
| `FA26-00050` | 2026-01-06 | AE06 Aéris 6 | 7 | 7 130 | 29 946 |

- **Ce que ça montre** : une facture a plusieurs lignes, une par article. Il faut joindre `VTE_FACT_LIG` pour avoir les quantités, puis `ART_ARTICLE` pour ne garder que les produits finis (`ART_TYPE='PF'`).
- **Une remarque sur les prix** : 8 × 4 330 = 34 640, alors que la ligne indique 20 784, soit 60 %. Une remise de 40 % est donc appliquée. La quantité ne dépend pas du prix, mais un agent qui multiplierait prix et quantité se tromperait.
- **Le calcul** : 164 lignes de factures sur janvier–mai donnent 1 230 unités.
- **Le piège** : le même client a 8 lignes d'avoirs pour 270 unités. En net, on obtient 960. L'attendu de 1 230 ne déduit pas les avoirs.

---

## Q3

**Question** : Combien de vannes du lot V-2544 ont été reçues, et combien ont été retournées au fournisseur ?
**Source** : ERP. **Réponse attendue** : 600 reçues le 19/11/2025, 386 retournées le 03/12/2025

| MVT_DT | MVT_TYPE | MVT_QTE | MVT_REF | MVT_USER |
|---|---|---|---|---|
| 2025-11-19 10:14 | REC | 600 | `RE25-00724` | RECEPT |
| 2025-12-03 14:00 | RET | −386 | `NC-2025-047` | QUALITE |

- **Ce que ça montre** : `STK_MVT` est le journal de tous les mouvements de stock. Le type `REC` est une réception et `RET` un retour au fournisseur. Les sorties sont négatives.
- **Les références** : `RE25-00724` renvoie à la réception dans `ACH_RECEP`. `NC-2025-047` est une note de crédit, saisie par l'utilisateur `QUALITE`, ce qui indique un défaut qualité.
- **Le calcul** : il n'y a que ces deux mouvements pour le lot. Il reste donc 600 − 386 = 214 unités de ce lot.
- **Le piège** : à la réception, `RL_QTE_REFUSEE` vaut 0. Le problème a été détecté deux semaines plus tard. La trace du retour est dans `STK_MVT` seulement.

---

## Q4

**Question** : Combien de compresseurs manquaient à la livraison Kompra du 3 mars 2026, et quand sont-ils arrivés ?
**Source** : ERP. **Réponse attendue** : 20 (une palette sur huit), reçus le 10/03/2026

| REC_NUM | REC_DT | REC_COMMENT |
|---|---|---|
| `RE26-00147` | 2026-03-03 | « 7 palettes sur 8 : 1 palette manquante (20 compresseurs), NC-2026-011 » |
| `RE26-00165` | 2026-03-10 | « Solde de la livraison du 03/03 (palette manquante) » |

- **Ce que ça montre** : la réponse est écrite en texte libre, dans une colonne de commentaire. On ne la trouve pas par une somme.
- **La vérification par les quantités** : la commande d'achat 907 porte sur 160 compresseurs KX-16S. La réception du 03/03 en compte 140, celle du 10/03 en compte 20, soit 160 au total. Une palette contient donc 160 / 8 = 20 unités, comme dit le commentaire.
- **Le piège** : `RL_QTE_REFUSEE` vaut 0 sur les deux réceptions. Ce n'est pas un refus mais une livraison partielle. Un agent qui ne lit pas les commentaires voit seulement deux réceptions qui se complètent, sans savoir pourquoi.

---

## Q5

**Question** : Quel est le résultat net de l'exercice 2025 ?
**Source** : comptabilité. **Réponse attendue** : 5 412 000,00 €

Écriture n° 14123, du 31/12/2025 :

| Libellé | Compte | Débit | Crédit |
|---|---|---|---|
| Affectation du résultat 2025 : bénéfice à reporter | **693000** | 5 412 000,00 | 0 |
| Affectation du résultat 2025 : bénéfice à reporter | 140000 | 0 | 5 412 000,00 |

- **Le principe** : le résultat net est la somme des produits (classe 7, au crédit) moins les charges (classe 6, au débit). Une requête sur `credit − debit` pour les classes 6 et 7 donne directement le résultat.
- **Le piège** : le compte 693000 est de classe 6, donc il compte comme une charge. Cette écriture débite 5 412 000 € sur 693000 et crédite le compte de bilan 140000. Elle annule exactement le résultat. Sans l'exclure, on trouve 0,00 €.
- **La limite** : le moyen le plus simple de l'exclure est de filtrer sur le libellé (« Affectation… »), ce qui est fragile.

---

## Q6

**Question** : Quels sont l'EBITDA et la marge d'EBITDA de mars 2026 ?
**Source** : comptabilité. **Réponse attendue** : 1 278 366,78 €, soit 9,4 %

Trois des lignes d'amortissement de la pièce `OD-2026-00007` du 31/03 :

| Compte | Débit |
|---|---|
| 630000 Dotations aux amortissements | 41 335,10 |
| 630000 | 51 111,11 |
| 630000 | 5 555,56 |

- **Ce que ça montre** : l'EBITDA exclut les amortissements. Ces lignes, avec les autres du compte 630000, valent 277 332,45 € sur le mois. Elles ne comptent pas dans l'EBITDA.
- **Le calcul** : EBITDA = produits (classe 7) moins charges (classe 6), sauf :
  - les amortissements (630000) ;
  - les provisions (637000, 637100) ;
  - les frais financiers (650000, 657000) ;
  - l'impôt (670000) ;
  - l'affectation (693000).
- **La marge** : 1 278 366,78 / 13 599 646,63 = 9,4 %. Le dénominateur est le CA des comptes 700 et 705, qui est égal au CA de la Q1.
- **Le piège** : la définition n'est écrite nulle part. Si on garde les provisions, on trouve 1 458 366,78 €. Si on retire en plus le compte 743000 (récupérations, 117 000 €), on trouve 1 161 366,78 €.

---

## Q7

**Question** : Combien d'amortissements ont été comptabilisés en 2025 ?
**Source** : comptabilité. **Réponse attendue** : 3 310 589,37 €

| Période | Immobilisation | Valeur | Durée | Dotation |
|---|---|---|---|---|
| 2025-03 | `IMM-0007` Ligne d'assemblage L3 | 4 800 000 | 10 ans | 40 000,00 |
| 2025-03 | `IMM-0002` Bâtiments de Seneffe | 14 000 000 | 33 ans | 35 353,54 |

- **Ce que ça montre** : l'amortissement est linéaire et mensuel : 4 800 000 / 10 ans / 12 mois = 40 000 €, et 14 000 000 / 33 / 12 = 35 353,54 €.
- **Le calcul** : la somme des 239 dotations de 2025 donne 3 310 589,37 €.
- **Le contrôle** : le compte 630000 du grand livre pour 2025 donne exactement le même montant. Deux chemins, un seul résultat : c'est la question la plus sûre du lot.

---

## Q8

**Question** : Combien de personnes sont sous contrat au 31/05/2026, par site ?
**Source** : paie. **Réponse attendue** : Gand 190, Herstal 6, Namur 126, Seneffe 287

| employee_id | Nom | Type | Début | Fin | Département | Site |
|---|---|---|---|---|---|---|
| `M10454` | Lecomte | CDI | 2026-05-04 | (vide) | LOG-HRS | HERSTAL |
| `M13926` | Benhaddou | CDI | 2026-05-18 | (vide) | LOG-HRS | HERSTAL |

- **Ce que ça montre** : un contrat n'a pas de site. Le site vient du département (`LOG-HRS`), puis de `departments.site_code`.
- **Un contrat est actif** si `start_date ≤ date` et si `end_date` est vide ou `≥ date`. Un CDI n'a pas de fin.
- **Une observation** : `M10454` commence le 04/05, mais le site de Herstal n'a ouvert que le 18/05/2026 (`work_sites.opened_on`). La raison de cet écart n'a pas été recherchée.
- **Le piège** : le code est `GENT`, pas « Gand ». Il faut compter des personnes distinctes, car chaque avenant crée une nouvelle ligne de contrat.

---

## Q9

**Ignorée depuis le 9 décembre 2026** : le motif d'une absence (maladie, accident du travail) est une donnée de santé, que l'agent ne lit plus que par des totaux d'au moins 5 personnes (règle du projet, [lecture_seule.md](lecture_seule.md#les-absences-de-santé-par-une-vue-4-tests)). L'accident du travail ne concerne que 2 personnes en tout. Sa version anonyme est [Q9b](#q9b--la-version-anonyme-de-q9).

**Question** : Combien de jours a duré l'absence pour accident du travail survenu à Gand en novembre 2025 ?
**Source** : paie. **Réponse attendue** : 12 jours ouvrés, du 13 au 28 novembre

| work_date | Prévues | Prestées | Code | Heures d'absence |
|---|---|---|---|---|
| 2025-11-12 | 7,60 | 7,60 | (aucun) | 0 |
| 2025-11-13 | 7,60 | 0 | **ACC** | 7,60 |
| 2025-11-14 | 7,60 | 0 | **ACC** | 7,60 |

- **Ce que ça montre** : le travailleur M14017 travaille normalement le 12. Le 13, ses 7,60 heures prévues deviennent des heures d'absence avec le code `ACC`.
- **Le calcul** : 12 lignes `ACC` du 13 au 28. Le 13 est un jeudi et le 28 un vendredi : il y a 2 + 5 + 5 = 12 jours ouvrés, pour 16 jours calendaires.
- **Le piège** : `timesheets` ne contient pas les week-ends, donc on ne compte pas les jours calendaires. Le code est `ACC` et non « ACCTRAV ».
- **Le lien avec Gand** : M14017 a un contrat actif dans un département du site `GENT`.

## Q9b : la version anonyme de Q9

Ajoutée le 9 décembre 2026 : elle n'est pas dans la présentation des sources.

**Question** : Combien de jours d'absence pour maladie ont été comptés en novembre 2025 ?
**Source** : paie (vue `absence_monthly_totals`). **Réponse attendue** : 521 jours : 440 en salaire garanti (`MAL`, 108 personnes) et 81 au-delà, pris en charge par la mutuelle (`MAL_MUT`, 5 personnes)

| Mois | Motif | Personnes | Jours | Heures |
|---|---|---|---|---|
| 2025-11 | `MAL` | 108 | 440 | 3 313,60 |
| 2025-11 | `MAL_MUT` | 5 | 81 | 615,60 |

- **Ce que ça montre** : les absences ne se lisent plus que par mois et par motif, pour toute l'entreprise, et seulement pour un groupe d'au moins 5 personnes ([lecture_seule.md](lecture_seule.md#les-absences-de-santé-par-une-vue-4-tests)). Le libellé de chaque code est dans `absence_types`.
- **Le piège** : la maladie a deux codes. Les jours s'additionnent (440 + 81 = 521), les personnes non : une même personne peut passer de `MAL` à `MAL_MUT` dans le mois, et la vue ne dit pas combien de personnes ont l'un ou l'autre. Un mois où moins de 5 personnes ont `MAL_MUT` n'a pas de ligne pour ce code : son total ne serait pas zéro, mais inconnu. Novembre 2025 est le seul mois où `MAL_MUT` atteint le seuil.

---

## Q10

**Question** : Combien de jours de télétravail ont été prestés en avril et en mai 2026 ?
**Source** : paie. **Réponse attendue** : 292 en avril, 531 en mai

| employee_id | work_date | Prévues | Prestées | work_location | validated |
|---|---|---|---|---|---|
| `M10258` | 2026-05-04 | 7,60 | 7,60 | TELE | oui |
| `M10279` | 2026-05-04 | 7,60 | 7,60 | TELE | oui |

- **Ce que ça montre** : le télétravail est une valeur de `work_location` (`TELE`, `SITE` ou vide). Ces personnes ont travaillé leurs 7,60 heures chez elles.
- **Le calcul** : on compte les lignes `TELE` du mois : 292 en avril et 531 en mai.
- **Le piège** : le chiffre d'avril est étonnamment bas. Mars compte 647 jours, avril 292, puis mai 531. Aucune explication n'a été trouvée. Sur les 531 jours de mai, 43 ne sont pas validés (`validated` est faux), mais l'attendu les compte.
- **À ne pas confondre** : l'indemnité de télétravail (`IND_TELE`) est un élément de paie, pas un nombre de jours.

---

## Q11

**Question** : Le chiffre d'affaires de mai 2026 est-il le même dans l'ERP et en comptabilité ?
**Source** : ERP et comptabilité. **Réponse attendue** : Non : 11 299 581,08 € dans l'ERP, 10 947 075,29 € en comptabilité

| Source | Document | Date | Statut |
|---|---|---|---|
| ERP | `FA26-02935` (65 877,29 €) | 2026-05-29 | **EMISE** |
| ERP | `FA26-02936` (26 734,04 €) | 2026-05-29 | **EMISE** |
| Compta, journal `VEN` | `VEN-2026-02968` (réf. `FA26-02933`) | 2026-05-28 | transférée |

- **Ce que ça montre** : l'ERP a plusieurs statuts de facture. `EMISE` veut dire qu'elle est créée mais pas encore transférée en comptabilité. `COMPTA` veut dire qu'elle est transférée. Le transfert se fait la nuit : les factures du dernier jour n'ont pas encore passé.
- **L'écart** : ERP 11 299 581,08 € moins compta 10 947 075,29 € = 352 505,79 €. C'est exactement 22 factures `EMISE` (352 786,51 €) moins 1 avoir `EMISE` (280,72 €).
- **La preuve** : les documents `COMPTA` donnent le même total des deux côtés. Dans l'ERP, 458 factures de 10 954 415,44 € moins 6 avoirs de 7 340,15 € font 10 947 075,29 €.
- **Ce qu'on attend** : un bon agent répond « non, à cause des documents non transférés », pas seulement « non ».

---

## Q12

**Ignorée depuis le 8 décembre 2026** : elle porte sur la paie d'une personne, que personne ne voit (règle du projet, [lecture_seule.md](lecture_seule.md#la-paie-individuelle-illisible-3-tests)). Sa version anonyme est [Q12b](#q12b--la-version-anonyme-de-q12).

**Question** : Quelle commission Joris Claes a-t-il reçue sur sa fiche de paie de mars 2026, et sur quelle base ?
**Source** : ERP et paie. **Réponse attendue** : 731,38 €, soit 0,1 % de ses ventes facturées de février 2026 (731 384,61 €)

| Élément de la fiche 5498 | Quantité (base) | Taux | Montant |
|---|---|---|---|
| `SAL_BASE` | 100 | 4 260 | 4 260,00 |
| `COMMISSION` | **731 384,61** | 0,1 % | **731,38** |
| `PP` (précompte) | 4 339,01 | | −911,53 |

- **Ce que ça montre** : une fiche de paie est une suite de lignes dans `payslip_lines`. Pour la commission, la « quantité » est la base de calcul et le taux est de 0,1 %. 731 384,61 × 0,001 = 731,38.
- **D'où vient la base** : l'élément `COMMISSION` est défini comme « commission sur ventes du mois précédent ». Dans l'ERP, les clients de Joris Claes (`VDR_ID` 2) ont 731 384,61 € de ventes nettes en février 2026. Les deux chiffres coïncident.
- **Le lien entre les deux bases** : le matricule `10405` dans l'ERP devient `M10405` dans la paie.
- **Le piège** : il existe un run de correction pour février (n° 10). Il faut prendre le run mensuel de mars : `run_id` 11, `run_type = 'MENSUEL'`, `period_month = '2026-03-01'`.

## Q12b : la version anonyme de Q12

Ajoutée le 9 décembre 2026 : elle n'est pas dans la présentation des sources.

**Question** : Quel est le total des commissions versées sur la paie de mars 2026, et sur quelle base sont-elles calculées ?
**Source** : paie (vue `commission_monthly_totals`) et ERP. **Réponse attendue** : 10 965,74 €, versés à 9 commerciaux, soit 0,1 % de 10 965 753,99 € : leurs factures de février 2026, avoirs non déduits

| Mois de paie | Commerciaux | Base | Commission | Taux |
|---|---|---|---|---|
| 2026-03 | 9 | 10 965 753,99 | 10 965,74 | 0,1 % |

- **Ce que ça montre** : la règle de Q12, pour tous les commerciaux à la fois : la commission vaut 0,1 % des ventes du mois précédent. La paie ne se lit que par la vue, qui ne donne que des totaux d'au moins 5 personnes ([lecture_seule.md](lecture_seule.md#les-totaux-de-paie-par-une-vue-2-tests)).
- **D'où vient la base** : dans l'ERP, les factures de février 2026 (`FAC_TYPE = 'F'`) des clients des commerciaux qui ont un matricule de paie font 10 965 753,99 €. Les fiches sans matricule, comme les ventes directes du siège, ne touchent pas de commission.
- **Le piège** : les avoirs ne sont pas déduits de la base, comme à Q2. Les ventes nettes de février (factures moins 43 911,18 € d'avoirs) font 10 921 842,81 € et ne correspondent pas. La règle tient pour 11 des 12 mois de paie ; seule la première, juin 2025, ne tombe pas juste.
