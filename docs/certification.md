# La certification de l'ontologie

Chaque question d'exemple est posée au chat d'auto-ontology (http://localhost:3000/chat), avant puis après correction de l'ontologie. Réponses attendues et pièges : [exemples_questions.md](exemples_questions.md).

## Q1 : chiffre d'affaires net facturé (HT) de mars 2026

**Attendu** : 13 599 646,63 €

### Avant (8 décembre 2026)

Réponse : 13 627 406,23 € ❌, soit 27 759,60 € de trop : les avoirs sont additionnés au lieu d'être soustraits.

```sql
SELECT SUM(FAC_MT_HT) AS CA_net_HT
FROM dbo.VTE_FACT
WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'
```

Ce que disait l'ontologie : `FAC_TYPE` « standard or credit note », valeurs `F` et `A`, sans dire qu'un avoir est enregistré en positif ; `FAC_MT_HT` « Net Amount ».

### Correction

**1. Les descriptions de deux attributs** (*Terms → Invoice → Column Attributes*) :

- `FAC_TYPE` (Invoice Type) : « Type du document : F = facture, A = avoir (note de crédit). Un avoir est enregistré avec un montant POSITIF dans FAC_MT_HT : pour le chiffre d'affaires net, soustraire les avoirs (FAC_TYPE = 'A') des factures (FAC_TYPE = 'F'). »
- `FAC_MT_HT` (Net Amount) : « Montant hors taxes (HT) du document, toujours positif, y compris pour un avoir. Chiffre d'affaires net HT = somme des factures (FAC_TYPE = 'F') moins somme des avoirs (FAC_TYPE = 'A'). »

Réponse : 13 613 526,43 € ❌. Le modèle lit maintenant `FAC_TYPE`, mais il **écarte** les avoirs au lieu de les soustraire : 13 879,80 € de trop, le montant des 6 avoirs de mars.

```sql
SELECT SUM(FAC_MT_HT) AS CA_NET_FACTURE_HT
FROM dbo.VTE_FACT
WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'
  AND FAC_TYPE = 'F'
```

Une description ne suffit pas : le modèle en retient l'idée (les types), pas le calcul.

**2. Une définition SQL** (*Terms → Invoice → SQL Attributes*), « Chiffre d'affaires net HT » :

```sql
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) AS CA_NET_HT
FROM dbo.VTE_FACT
```

Vérifiée directement sur l'ERP : 13 599 646,63 € pour mars 2026 (Q1), 11 299 581,08 € pour mai (le côté ERP de Q11). Première description : « Chiffre d'affaires net facturé hors taxes : factures (FAC_TYPE = 'F') moins avoirs (FAC_TYPE = 'A'), les deux étant enregistrés en positif dans FAC_MT_HT. Filtrer la période sur FAC_DT. Synonymes : CA net, ventes nettes, chiffre d'affaires facturé. »

Réponse : **refus** ❌ (« I couldn't write a query that answers this question from the data I could find »), au bout de 2 minutes. D'après les journaux du serveur :

| Essai | Appels au modèle | Recherches | Requêtes exécutées | Chemins entre bases rejetés |
|---|---|---|---|---|
| Avant correction | 5 | 2 | 1 | 2 |
| Avec les descriptions | 5 | 2 | 1 | 2 |
| Avec la définition | 24 (le maximum) | 15 | 0 | 41 |

La recherche ramène maintenant des tables de compta (`exercice`, `periode`) avec l'ERP : l'agent cherche un chemin entre les deux bases, n'en trouve pas, n'exécute aucune requête et abandonne. Suspect : le mot « période » de la description, qui ressemble à la table `periode` de compta.

**3. La description de la définition, sans « période »** (« Les dates se filtrent sur FAC_DT, la date de facture ») : même blocage ❌. L'hypothèse du mot « période » est fausse.

**Diagnostic**, en rejouant dans le conteneur la recherche de l'agent (`retrieve`, `auto_ontology/retrieval/text_to_sql/react/retrieve.py`) :

- Ce que l'agent lit d'une table, ce sont les **descriptions du catalogue** (page *Data*), coupées à 160 caractères. Les descriptions des attributs de *Terms*, corrigées à l'étape 1, servent seulement à classer les résultats de recherche : l'agent ne les lit jamais.
- La recherche affiche d'abord les tables trouvées, en entier, puis les liens, puis les définitions, le tout limité à 8 000 caractères (`TEXT_TO_SQL_REACT_MAX_OBSERVATION_CHARS`). Les tables de l'ERP sont larges : la définition est trouvée (premier résultat), mais elle ne tient pas. Elle finit dans « ALSO FOUND, not shown for space », même quand on la cherche par son nom exact.
- L'agent sait donc qu'une définition existe, la cherche encore et encore sans jamais voir son SQL, ramasse au passage des tables de compta, et abandonne.

Correction apportée par Q2 : les journaux ne comptent que les requêtes **exécutées**. Une requête écrite peut être refusée avant, quand l'agent a vu des tables de deux bases (voir Q2, « La base introuvable »). C'est sans doute aussi ce qui s'est passé ici : la définition ramenait des tables de compta.

Leçon : avec des tables larges, une définition SQL d'auto-ontology 1.3.0 peut **nuire**. Le bon endroit pour une règle de calcul sur une colonne est la description de cette colonne dans le catalogue.

**4. La description de `FAC_TYPE` dans le catalogue, sans la définition.** La définition SQL est supprimée, et la description de la colonne dans le catalogue (*Data → GESPRO → dbo → VTE_FACT → FAC_TYPE*) devient, en 130 caractères, sous la limite de 160 :

> F = facture, A = avoir. Un avoir a un montant POSITIF : CA net = SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END).

### Après (8 décembre 2026)

Réponse : 13 599 646,63 € ✅, en 16 secondes : 4 appels au modèle, 2 recherches, 2 requêtes.

```sql
SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) AS CA_NET_HT
FROM dbo.VTE_FACT
WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'
```

| Correction | Réponse | Appels au modèle |
|---|---|---|
| Aucune | 13 627 406,23 € ❌ (avoirs additionnés) | 5 |
| Descriptions des attributs (*Terms*) | 13 613 526,43 € ❌ (avoirs écartés) | 5 |
| Définition SQL (*SQL Attributes*) | refus ❌ | 24 |
| Description de la colonne dans le catalogue (*Data*) | **13 599 646,63 €** ✅ | 4 |

Ce qui reste des corrections : les descriptions des attributs `FAC_TYPE` et `FAC_MT_HT` dans *Terms* (elles aident la recherche à trouver ces colonnes) et la description de `FAC_TYPE` dans le catalogue. La définition SQL est supprimée.

### Certifié (8 décembre 2026)

On ne certifie que ce que Q1 a vérifié. Les quatre marques, relues dans la base :

| Où | Quoi | Marque |
|---|---|---|
| *Data* | description de `VTE_FACT.FAC_TYPE` | Certified |
| *Terms* → Invoice | nom du terme (« Invoice ») | Certified |
| *Terms* → Invoice | attribut **Invoice Type** (`FAC_TYPE`) | Certified |
| *Terms* → Invoice | attribut **Net Amount** (`FAC_MT_HT`) | Certified |

La description du terme Invoice reste *Pending* : elle parle d'une facture, mais la table contient aussi les avoirs. Elle est à corriger avant d'être certifiée. Le terme est donc en *partial*.

La marque ne change pas les réponses de l'agent, et l'export YAML ne la garde pas : c'est ce journal qui garde la preuve.

## Q2 : unités de produits finis achetées par Distrinergie, de janvier à mai 2026

**Attendu** : 1 230 (les lignes de factures, sans déduire les avoirs : avec les 270 unités d'avoirs déduites, on obtiendrait 960).

### Avant (8 décembre 2026)

Réponse : refus ❌ (« I couldn't write a query… »), en 86 secondes : 23 appels au modèle, 6 recherches, **aucune requête**.

Ce que la recherche montre à l'agent, rejouée dans le conteneur avec la question :

- Le mot « achetées » l'envoie du côté des **achats** : `ACH_CDE` (commandes aux fournisseurs) et `FRN_FOURNISSEUR`. Or Distrinergie est un **client** : ce qu'il achète, ce sont nos **ventes** (`VTE_FACT`, `VTE_FACT_LIG`). `CLI_CLIENT` et `VTE_FACT_LIG` n'apparaissent pas ; `ART_ARTICLE` est relégué dans « ALSO FOUND, not shown for space ».
- Rien ne dit que Distrinergie est un client : `CLI_NOM` est une donnée personnelle, donc l'ontologie n'a aucun exemple de nom.
- Rien ne dit que « produit fini » s'écrit `PF` : la description de `ART_TYPE` cite « component or service », les valeurs `COMP`, `NEG`, `PF`, `SRV`, `MP` ne sont pas expliquées.

Le glossaire (*Settings → Semantic Input → Glossary*) est vide. Ses définitions sont copiées dans le prompt de l'agent à **chaque** question : c'est le bon endroit pour le vocabulaire métier, qui ne dépend pas de ce que la recherche remonte.

### Correction

**1. Deux définitions dans le glossaire** (*Settings → Semantic Input → Glossary*), relues dans la section « GLOSSARY » que l'agent reçoit :

- `produit fini` : « Dans l'ERP GESPRO : article dont ART_ARTICLE.ART_TYPE = 'PF'. »
- `acheté par un client` : « Côté ERP, c'est une vente : CLI_CLIENT (CLI_NOM LIKE '%nom%') → VTE_FACT (CLI_ID, FAC_DT) → VTE_FACT_LIG (FL_QTE, ART_ID). Les tables ACH_ sont nos achats aux fournisseurs. »

Réponse dans le chat : refus ❌, en 3 minutes (24 actions, le maximum).

**La base introuvable.** Rejoué dans le conteneur avec le parcours complet de l'agent (`run_episode`, en n'affichant que ses recherches et ses requêtes, jamais les données) : grâce au glossaire, l'agent écrit **la bonne requête** dès sa 4ᵉ action. Mais chaque exécution est refusée : « Error: no database to run on. Retrieve the tables you need first. »

- Le chat ne choisit pas de base (`target_db` vide : l'API l'accepte, l'écran ne l'envoie jamais).
- L'agent déduit alors la base de **toutes** les tables que la recherche lui a montrées depuis le début (`connector_for`, `auto_ontology/retrieval/text_to_sql/react/run_sql.py`). Dès qu'une table de compta apparaît (`public.periode`, `public.taux_tva`…), il y a deux bases, et il refuse de choisir (`resolve_connector_from_tables`).
- Cette liste ne fait que grandir : toutes les requêtes suivantes sont refusées, jusqu'au bout du budget.

Même rejeu, en indiquant la base GESPRO : réponse en 39 secondes, 7 actions, **1 500** ❌.

```sql
SELECT SUM(l.FL_QTE) AS UNITS
FROM dbo.CLI_CLIENT c
JOIN dbo.VTE_FACT f ON f.CLI_ID = c.CLI_ID
JOIN dbo.VTE_FACT_LIG l ON l.FAC_ID = f.FAC_ID
JOIN dbo.ART_ARTICLE a ON a.ART_ID = l.ART_ID
WHERE c.CLI_NOM LIKE '%Distrinergie%'
  AND a.ART_TYPE = 'PF'
  AND f.FAC_DT >= '2026-01-01' AND f.FAC_DT < '2026-06-01'
```

1 500 = 1 230 (factures) + 270 (avoirs) : les lignes d'avoirs sont **additionnées**, comme les montants à Q1.


**2. Le correctif [`sql-routing.patch`](../ontology/patches/sql-routing.patch)** : NVIDIA connaît ce bug ([ticket #585](https://github.com/NVIDIA/auto-ontology/issues/585)) et l'a corrigé dans la [PR #634](https://github.com/NVIDIA/auto-ontology/pull/634), après la v1.3.0. Le correctif en reprend les 9 fichiers du routage, sans le code propre à BigQuery : la base d'une requête est celle des tables qu'elle lit. Tests de l'agent : 379 réussis. Sur la recherche, le chat et les connecteurs, les mêmes 19 échecs avant et après (18 viennent de KumoRFM, absent de l'image ; 1 cherche `freetds.conf` à un endroit où l'image ne le copie pas). Dans l'image `auto-ontology:latest` (`503ae9711d9c`, puis `6f47c04dd60a` avec la retouche ci-dessous) depuis le 8 décembre 2026 ; l'image précédente est gardée sous `auto-ontology:v1.3.0-avant-routage`.

Dans l'écran du chat, après le correctif (8 décembre 2026, 12:38) : **Q1 revient** (13 599 646,63 € en 15 secondes), mais **Q2 refuse encore**, en 2 min 30. Rejoué dans le conteneur, seul sur le modèle :

- L'agent écrit la bonne requête (`FAC_TYPE = 'F'`, `ART_TYPE = 'PF'`, client `Distrinergie SA`). Elle est refusée : « no single shown database holds every table this query reads. Shown databases: GESPRO, compta. Query one database at a time. »
- La vraie raison : le routage de NVIDIA ne place une table que si la recherche l'a montrée **en entier**. `ART_ARTICLE` n'a été que citée (`SELECT COUNT(*) FROM dbo.ART_ARTICLE` est refusée aussi, alors que `VTE_FACT` et `VTE_FACT_LIG` passent). Le message parle de mélange de bases : l'agent ne comprend pas qu'il doit chercher `ART_ARTICLE` par son nom, et répète la même requête jusqu'au bout du budget.
- La version actuelle de NVIDIA (`main`) a exactement le même comportement.

Autre constat : la **phrase** de réponse est écrite par le modèle dans le même appel que la requête finale (`submit`), avant d'en voir le résultat. Dans la rejouée, sa première soumission annonce « 1 245 unités » alors qu'aucune requête n'avait abouti ; à 12:16, la phrase disait « 12 unités » pour un SQL qui renvoie 1 230. Pour certifier, il faut juger le **résultat de la requête**, pas la phrase.

**3. Une retouche du correctif** : dans `databases_for_sql`, une table que la recherche a seulement citée ne bloque plus le choix de la base ; la vérification « Not in view » d'auto-ontology la juge ensuite et, si besoin, demande à l'agent de la chercher par son nom. 3 tests, qui échouent sans la retouche ; 382 tests de l'agent réussis.

### Reprise de Q2

Le rejeu décrit ci-dessus n'est pas encore une certification : il a été fait avec le glossaire, mais sans correction du filtre sur les factures. Le `LIKE` et l'absence de filtre `FAC_TYPE` expliquent le total de 1 500.

Pour reprendre dans le chat auto-ontology :

1. Choisir la base **GESPRO** : l'écran du chat ne le permet pas (il n'envoie jamais `target_db`), seule l'API l'accepte. La recherche peut aussi remonter des tables de comptabilité ; sans cible explicite, l'agent peut refuser de choisir une base. C'est le correctif `sql-routing.patch` (corrections 2 et 3 ci-dessus) qui règle ce problème depuis l'écran.
2. Garder les deux définitions du glossaire ci-dessus. Elles aident l'agent à trouver les tables ERP et à interpréter « produit fini ».
3. Poser : « Combien d'unités de produits finis Distrinergie a-t-il achetées de janvier à mai 2026 ? »
4. Vérifier dans le SQL que les documents sont limités à `FAC_TYPE = 'F'`, que les articles à `ART_TYPE = 'PF'`, et que les dates couvrent janvier à mai inclus. La somme attendue est **1 230**. Sans le filtre `FAC_TYPE`, le total est **1 500** ; si l'on soustrait les avoirs, le net est **960**, ce qui ne répond pas à cette question.
5. Si le résultat est correct, consigner le SQL réellement exécuté, la réponse, la durée et les appels au modèle ici. Certifier ensuite uniquement les éléments de l'ontologie effectivement utilisés et vérifiés par cet essai.

La requête de référence est dans [explore/questions.py](../explore/questions.py) (`Q2`). Au 8 décembre 2026, aucune réponse du chat avec le filtre `FAC_TYPE = 'F'` n'est consignée : ne pas marquer Q2 comme certifiée avant ce rejeu.

### Après correction, par l'API (8 décembre 2026, 12:15 à 12:17)

Q2 a été rejouée **par l'API**, avec `target_db` = GESPRO (source « web » dans `frontend.conversation_analytics`) : l'écran du chat ne permet pas ce choix. Le premier essai, avant correction du glossaire, renvoyait 1 500 : il ne filtrait pas les avoirs. J'ai précisé dans le glossaire *acheté par un client* que, pour cette question, il faut compter les factures (`FAC_TYPE = 'F'`) et exclure les avoirs (`FAC_TYPE = 'A'`).

Aux deuxième et troisième essais, le **SQL** exécuté est correct : il filtre le client Distrinergie, les factures, les produits finis et les dates du 1er janvier au 1er juin exclus, et renvoie **1 230** (revérifié en lecture seule). Mais la **phrase** de réponse annonçait « Distrinergie SA a acheté 12 unités » ❌ : le modèle écrit la phrase avant de voir le résultat (voir les constats plus haut).

```sql
SELECT SUM(fl.FL_QTE) AS unites
FROM dbo.VTE_FACT f
JOIN dbo.VTE_FACT_LIG fl ON fl.FAC_ID = f.FAC_ID
JOIN dbo.CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
JOIN dbo.ART_ARTICLE a ON a.ART_ID = fl.ART_ID
WHERE c.CLI_NOM = 'Distrinergie SA'
  AND f.FAC_TYPE = 'F'
  AND f.FAC_DT >= '2026-01-01' AND f.FAC_DT < '2026-06-01'
  AND a.ART_TYPE = 'PF'
```

La requête de référence `Q2` dans [explore/questions.py](../explore/questions.py) renvoie elle aussi `1 230` sur l'ERP.

### Depuis l'écran du chat, avec le correctif (8 décembre 2026, 12:52)

Nouvelle conversation, **sans choisir de base** : réponse en 50 secondes, 8 appels au modèle, 4 recherches, 1 requête d'exploration (le nom exact du client), puis la requête finale, exécutée sur GESPRO. Son résultat, revérifié en lecture seule : **1 230** ✅. `FAC_DT` est de type `date`, le `BETWEEN` couvre donc bien le 31 mai.

```sql
SELECT SUM(fl.FL_QTE) AS unites
FROM dbo.CLI_CLIENT c
JOIN dbo.VTE_FACT f ON f.CLI_ID = c.CLI_ID
JOIN dbo.VTE_FACT_LIG fl ON fl.FAC_ID = f.FAC_ID
JOIN dbo.ART_ARTICLE a ON a.ART_ID = fl.ART_ID
WHERE c.CLI_NOM = 'Distrinergie SA'
  AND f.FAC_TYPE = 'F'
  AND f.FAC_DT BETWEEN '2026-01-01' AND '2026-05-31'
  AND a.ART_TYPE = 'PF'
```

La phrase de réponse décrit le calcul sans donner de nombre : le chiffre est dans le résultat de la requête.

### Certification Q2

Après ces essais, les descriptions suivantes ont été relues et marquées *Certified* dans le catalogue (marques relues dans la base ; la réussite depuis l'écran, ci-dessus, les justifie) :

| Base / table | Colonne | Vérification |
|---|---|---|
| GESPRO / `VTE_FACT` | `FAC_TYPE` | Déjà certifiée avec Q1 : `F` facture, `A` avoir. |
| GESPRO / `VTE_FACT` | `FAC_DT` | Description de la date de facture utilisée pour la période. |
| GESPRO / `VTE_FACT_LIG` | `FL_QTE` | Quantité de la ligne, sommée pour les factures. |
| GESPRO / `ART_ARTICLE` | `ART_TYPE` | Description précisée : `PF` désigne un produit fini. |

La correction du glossaire *acheté par un client* est enregistrée, mais les entrées du glossaire n'ont pas de sélecteur de certification. La description de `CLI_NOM` n'a pas été modifiée ni certifiée.

## Q3 : mouvements du lot V-2544

**Question** : « Pour le lot V-2544, combien d’unités ont été reçues, et combien ont été retournées au fournisseur ? Donne les dates de réception et de retour. »

Par l'API, avec `target_db` = GESPRO (source « web », 8 décembre 2026, 12:21), la réponse est correcte : **600 reçues le 19/11/2025 et 386 retournées au fournisseur le 03/12/2025** ✅.

```sql
SELECT SUM(CASE WHEN MVT_TYPE = 'REC' THEN MVT_QTE ELSE 0 END) AS QTE_RECUE,
       MIN(CASE WHEN MVT_TYPE = 'REC' THEN MVT_DT END) AS DATE_RECEPTION,
       SUM(CASE WHEN MVT_TYPE = 'RET' THEN -MVT_QTE ELSE 0 END) AS QTE_RETOURNEE,
       MIN(CASE WHEN MVT_TYPE = 'RET' THEN MVT_DT END) AS DATE_RETOUR
FROM dbo.STK_MVT
WHERE MVT_LOT = 'V-2544'
```

Le catalogue a été précisé et certifié pour `STK_MVT.MVT_TYPE` : `REC` = réception fournisseur, `RET` = retour fournisseur, `RCL` = retour client. Les descriptions vérifiées de la table `STK_MVT` et de ses colonnes `MVT_DT`, `MVT_QTE` et `MVT_LOT` ont aussi été marquées *Certified*. `MVT_QTE` stocke les sorties en négatif ; le SQL inverse le signe du retour pour présenter 386 unités retournées.

### Depuis l'écran du chat, avec le correctif (8 décembre 2026, 12:54)

Question d'[exemples_questions.md](exemples_questions.md), nouvelle conversation, **sans choisir de base** : « Combien de vannes du lot V-2544 ont été reçues, et combien ont été retournées au fournisseur ? ». Réponse en 26 secondes : **600 reçues, 386 retournées** ✅, résultat revérifié en lecture seule.

```sql
SELECT
  SUM(CASE WHEN MVT_TYPE = 'REC' THEN MVT_QTE ELSE 0 END) AS qte_recue,
  SUM(CASE WHEN MVT_TYPE = 'RET' THEN -MVT_QTE ELSE 0 END) AS qte_retournee
FROM dbo.STK_MVT
WHERE MVT_LOT = 'V-2544'
```

Les dates (19/11/2025 et 03/12/2025, vérifiées dans `STK_MVT`) ne sont pas dans la réponse : cette formulation ne les demande pas. Elles l'étaient dans la variante « Donne les dates de réception et de retour » ci-dessus.

Un essai précédent (12:41) avait calé : après la même première requête, le modèle local a écrit une réponse de plusieurs milliers de tokens, coupée à 2 minutes puis relancée (jusqu'à 6 fois, `LLM_INVOKE_TIMEOUT_S` = 120). Il a été annulé depuis l'écran.
