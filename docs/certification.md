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

La description du terme Invoice reste *Pending* : elle parle d'une facture, mais la table contient aussi les avoirs. Elle est à corriger avant d'être certifiée. Le terme est donc en *partial*. Corrigée et certifiée le 9 décembre 2026 (voir [Les termes de l'ERP](#les-termes-de-lerp)).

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

## Q4 : compresseurs manquants à la livraison Kompra du 3 mars 2026

**Attendu** : 20 (une palette sur huit), reçus le 10/03/2026. La réponse est en texte libre, dans `ACH_RECEP.REC_COMMENT`.

### Avant (8 décembre 2026)

Dans l'écran du chat, sans choisir de base : l'agent part sur la bonne piste (3 requêtes sur `ACH_RECEP`, `ACH_CDE`, `ACH_CDE_LIG`, `ACH_RECEP_LIG`, en lisant `REC_COMMENT`), puis le modèle **s'emballe** : une réponse de plusieurs milliers de tokens, coupée au bout de 2 minutes (`LLM_INVOKE_TIMEOUT_S` = 120) et relancée. Annulé depuis l'écran.

Rejoué dans le conteneur, seul sur le modèle, en enregistrant chaque réponse brute (délai porté à 10 minutes, réponse plafonnée à 4 096 tokens) :

| Appel | Durée | Tokens écrits | Action | Taille du prompt |
|---|---|---|---|---|
| 1 | 1,7 s | 33 | retrieve | 1 492 |
| 2 | 3,8 s | 60 | retrieve ×2 | 3 735 |
| 3 | 19,0 s | 433 | run_sql | 8 525 |
| 4 | 16,4 s | 309 | run_sql | 14 463 |
| 5 | 16,1 s | 275 | run_sql | 20 209 |
| 6 | 164,8 s | **4 096 (plafond)** | submit | 20 773 |

L'emballement est dans la **requête SQL** que le modèle soumet : il empile des sous-requêtes `(SELECT SUM(l.ACL_QTE) - SUM(rl.RL_QTE_RECUE) FROM dbo.ACH_RECEP r JOIN … )` sans fin, jusqu'au plafond. Le serveur du modèle rejette alors l'appel (« Failed to parse tool call arguments as JSON […] missing closing quote », colonne 10 226).

- Le modèle tourne à **température 0** (`--temp 0` dans [docker-compose.yml](../docker-compose.yml), et auto-ontology envoie `temperature = 0.0`) : à prompt égal, il réécrit exactement la même chose. Les 6 relances d'auto-ontology refont donc la même boucle.
- Le prompt grossit vite (20 000 tokens au 5ᵉ appel) : les résultats des requêtes exploratoires, avec beaucoup de colonnes, s'accumulent.

### Essai : un frein anti-répétition dans le modèle (retiré)

llama.cpp a un échantillonneur, **DRY**, qui pénalise une suite de tokens que le modèle est en train de répéter mot pour mot. Essayé le 8 décembre 2026 sur `t2sql-llm`, avec `--dry-multiplier 0.8 --dry-base 1.75 --dry-allowed-length 16 --dry-penalty-last-n 512` : une répétition de 16 tokens au plus est permise, sur une fenêtre de 512 tokens, plus longue qu'un tour de la boucle de Q4 (environ 200).

Rejoué dans le conteneur, seul sur le modèle :

| Question | Sans DRY | Avec DRY |
|---|---|---|
| Q1 | 13 599 646,63 €, en 21 s | **échec** : 23 soumissions refusées, budget épuisé (106 s) |
| Q2 | 1 230 | 1 230, en 78 s |
| Q3 | 600 / 386 | 600 / 386, en 26 s |
| Q4 | échec (boucle) | **20 manquants, arrivés le 10/03/2026**, en 54 s |

- **Q4 réussit** : la requête finale renvoie le commentaire « 7 palettes sur 8 : 1 palette manquante (20 compresseurs) », 140 reçus le 03/03, 20 le 10/03. Le contenu de l'ontologie suffisait : c'est la génération qui bloquait.
- **Q1 casse**, et pour une raison de fond. Sa requête d'exploration est juste (`SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)`), mais l'agent la **recopie** dans sa soumission finale, et DRY voit cette copie comme une répétition : le modèle écrit `ELSE FAC_MT_HT ELSE FAC_MT_HT END`, puis des requêtes coupées à `ELSE FAC`. Or l'agent recopie presque toujours sa dernière requête essayée, et le `GROUP BY` recopie le `SELECT` : aucun réglage de DRY ne distingue une copie voulue d'une boucle.
- DRY change aussi le texte recopié : la phrase de Q4 cite « NC-2026-01 » au lieu de « NC-2026-011 ».

DRY est donc **retiré** ([docker-compose.yml](../docker-compose.yml) inchangé), et Q1 retrouve 13 599 646,63 € en 21 s. À ce stade, Q4 reste un échec ; la correction suivante la règle par l'ontologie. Leçons pour notre agent (étape 4) :

- plafonner la longueur d'une réponse du modèle bien en dessous de 8 192 tokens : une requête de plusieurs milliers de tokens est une boucle, pas une requête ;
- ne pas relancer à l'identique à température 0 : la relance refait la même boucle ;
- résumer les résultats des requêtes exploratoires au lieu de les accumuler : le prompt de Q4 atteint 20 000 tokens au 5ᵉ appel ;
- un frein anti-répétition ne convient pas à un agent SQL qui recopie ses requêtes.

### Correction : deux définitions dans le glossaire

Elles viennent de [exemples_questions.md](exemples_questions.md) : pour Q4 et Q3, on y reprend la **règle** (« Ce que ça montre », « Le piège »), jamais la réponse. Ajoutées le 8 décembre 2026 dans la table `frontend.acronyms`, que l'écran *Settings → Semantic Input → Glossary* affiche :

- `livraison d'un fournisseur` : « Côté ERP, c'est une réception d'achat : FRN_FOURNISSEUR (FRN_NOM) → ACH_CDE (FRN_ID) → ACH_RECEP (AC_ID, REC_DT, REC_COMMENT). Ce qui manquait à une livraison, et l'arrivée du solde, sont écrits en texte libre dans ACH_RECEP.REC_COMMENT : lire ces commentaires suffit. Les envois aux clients sont dans LOG_EXPED. »
- `retour au fournisseur` : « Côté ERP, c'est un mouvement de stock : STK_MVT avec MVT_TYPE = 'RET', la quantité MVT_QTE étant négative (MVT_TYPE = 'REC' pour une réception). ACH_RECEP_LIG.RL_QTE_REFUSEE ne compte que les refus faits à la réception : un retour décidé plus tard n'est que dans STK_MVT. »

Testées d'abord sans toucher l'ontologie : rejouées dans le conteneur, avec les définitions ajoutées au glossaire **en mémoire** seulement.

| Glossaire ajouté | Q1 | Q2 | Q3 | Q4 |
|---|---|---|---|---|
| `livraison d'un fournisseur` seule (une 1ʳᵉ version, qui nommait `RL_QTE_REFUSEE`) | 13 599 646,63 € | 1 230 | **600 / 0** ❌ | 20, le 10/03/2026 |
| les deux définitions ci-dessus | 13 599 646,63 € | 1 230 | 600 / 386 | 20, le 10/03/2026 |

- **Q4 passe** parce que l'agent lit les commentaires au lieu de recalculer les quantités : son prompt plafonne à 10 735 tokens (20 773 quand il bouclait).
- **Une définition peut en casser une autre question** : la 1ʳᵉ version disait que `RL_QTE_REFUSEE` reste à 0 dans une livraison incomplète. À Q3, l'agent a alors pris `RL_QTE_REFUSEE` pour les retours, et trouvé 0 : c'est le piège de Q3. D'où la 2ᵉ définition. Après chaque ajout au glossaire, il faut rejouer **toutes** les questions.

### Depuis l'écran du chat (8 décembre 2026, 14:29)

Sans choisir de base : réponse en 67 secondes, **20 compresseurs manquants, arrivés le 10/03/2026** ✅.

```sql
SELECT
  (SELECT l.RL_QTE_RECUE FROM dbo.ACH_RECEP_LIG l
   JOIN dbo.ART_ARTICLE a ON a.ART_ID = l.ART_ID
   WHERE l.REC_ID = 984 AND a.ART_TYPE = 'COMP') AS qte_manquante,
  (SELECT MIN(r.REC_DT) FROM dbo.ACH_RECEP r
   JOIN dbo.ACH_CDE c ON c.AC_ID = r.AC_ID
   JOIN dbo.FRN_FOURNISSEUR f ON f.FRN_ID = c.FRN_ID
   WHERE f.FRN_NOM LIKE '%Kompra%' AND r.REC_DT > '2026-03-03'
     AND r.REC_COMMENT LIKE '%Solde de la livraison du 03/03%') AS date_arrivee
```

Réexécutée avec le compte `agent_ro` : `qte_manquante` = 20, `date_arrivee` = 2026-03-10. L'agent a trouvé la réception du solde par son commentaire ; le `REC_ID` 984 vient de ses requêtes précédentes. La phrase est juste aussi : « il manquait 20 compresseurs (1 palette sur 8, selon le commentaire de réception). Ils sont arrivés le 10 mars 2026 […] ».

Q3 reposée juste après (14:30), pour vérifier la définition `retour au fournisseur` : 20 secondes, même requête sur `STK_MVT` qu'à 12:54, **600 reçues, 386 retournées** ✅.

### Certification Q4

Marquées *Certified* le 8 décembre 2026 par l'API d'auto-ontology (`PATCH /api/nodes/{id}`, la route qu'utilise l'écran du catalogue : une description modifiée y est aussi réindexée pour la recherche de l'agent). Marques relues dans la base ; la réussite depuis l'écran, ci-dessus, les justifie :

| Base / table | Colonne | Vérification |
|---|---|---|
| GESPRO / `ACH_RECEP` | `REC_COMMENT` | La description cite les palettes manquantes : c'est là que l'agent lit la réponse. |
| GESPRO / `ACH_RECEP` | `REC_DT` | Description vague remplacée par « Date de réception de la livraison du fournisseur. » |
| GESPRO / `ACH_RECEP_LIG` | `RL_QTE_RECUE` | Quantité reçue sur la ligne de réception. |
| GESPRO / `ACH_RECEP_LIG` | `RL_QTE_REFUSEE` | Quantité refusée au contrôle à la réception : le piège de Q3, un retour décidé plus tard n'y est pas. |

Les deux définitions du glossaire sont enregistrées, sans marque : le glossaire n'a pas de sélecteur de certification.

Rejoué après la certification, dans le conteneur, seul sur le modèle : Q1 13 599 646,63 €, Q2 1 230, Q3 600 / 386, et Q4 renvoie directement les deux commentaires de réception (« 7 palettes sur 8 : 1 palette manquante (20 compresseurs) […] » le 03/03, « Solde de la livraison du 03/03 (palette manquante) » le 10/03).

## Q5 : résultat net de l'exercice 2025

**Attendu** : 5 412 000,00 €. Le piège : l'écriture d'affectation du résultat (n° 14123, du 31/12/2025) débite 5 412 000 € sur le compte 693000, de classe 6, et annule exactement le résultat.

### Avant (8 décembre 2026, 14:36)

Dans l'écran du chat, sans choisir de base : réponse en environ 1 minute, **296 392 074,92 €** ❌.

```sql
SELECT SUM(CASE WHEN pc.type_compte = 'PRODUIT' THEN le.credit - le.debit
                WHEN pc.type_compte = 'CHARGE'  THEN le.debit - le.credit
                ELSE 0 END) AS resultat_net
FROM public.ligne_ecriture le
JOIN public.ecriture e ON e.id_ecriture = le.id_ecriture
JOIN public.plan_comptable pc ON pc.numero_compte = le.numero_compte
WHERE e.code_periode LIKE '2025-%'
  AND e.statut = 'VALIDEE'
  AND pc.classe IN (6, 7)
```

La requête **additionne** les produits et les charges, au lieu de soustraire les charges. Le calcul décomposé, avec le compte `agent_ro` :

| Calcul, exercice 2025 | Montant |
|---|---|
| Produits (classe 7, `credit − debit`) | 148 196 037,46 |
| Charges (classe 6, `debit − credit`), 693000 compris | 148 196 037,46 |
| Produits + charges (la requête de l'agent) | 296 392 074,92 ❌ |
| Produits − charges, 693000 compris | 0,00 ❌ (le piège) |
| Produits − charges, sans 693000 | **5 412 000,00** ✅ |

Corriger le signe ne suffit donc pas : sans exclure 693000, l'agent trouverait 0,00 €.

### Correction : une définition dans le glossaire

Tirée de [exemples_questions.md](exemples_questions.md) (« Le principe », « Le piège ») ; elle donne la règle, pas le montant. Le compte est exclu par son numéro, plus solide que le filtre sur le libellé « Affectation… » que le fichier juge fragile :

- `résultat net` : « En comptabilité : produits moins charges, soit SUM(ligne_ecriture.credit - ligne_ecriture.debit) sur les comptes de classe 6 et 7 (plan_comptable.classe), pour les périodes de l'exercice (ecriture.code_periode 'AAAA-MM'). Exclure le compte 693000 (affectation du résultat) : cette écriture de clôture solde le résultat et le ramènerait à 0. »

Testée d'abord en mémoire, dans le conteneur : Q5 **5 412 000,00 €** en 22 s ; Q1 à Q4 inchangées (13 599 646,63 € ; 1 230 ; 600 / 386 ; 20 manquants, arrivés le 10/03/2026). Ajoutée ensuite à `frontend.acronyms`.

### Depuis l'écran du chat (8 décembre 2026, 14:41)

Nouvelle conversation, sans choisir de base : réponse en 20 secondes, **5 412 000,00 €** ✅.

```sql
SELECT SUM(le.credit - le.debit) AS resultat_net
FROM public.ligne_ecriture le
JOIN public.ecriture e ON e.id_ecriture = le.id_ecriture
JOIN public.plan_comptable pc ON pc.numero_compte = le.numero_compte
WHERE e.code_periode LIKE '2025-%'
  AND pc.classe IN (6,7)
  AND le.numero_compte <> '693000'
```

Réexécutée avec le compte `agent_ro` : 5 412 000,00. La phrase est juste aussi.

### Certification Q5

Marquées *Certified* le 8 décembre 2026 par l'API d'auto-ontology (`PATCH /api/nodes/{id}`, comme pour Q4). Marques relues dans la base ; la réussite depuis l'écran, ci-dessus, les justifie :

| Base / table | Colonne | Vérification |
|---|---|---|
| compta / `ligne_ecriture` | `debit` | « Montant au débit ». |
| compta / `ligne_ecriture` | `credit` | « Montant au crédit ». |
| compta / `ligne_ecriture` | `numero_compte` | « Compte » remplacé par « Numéro du compte du plan comptable (plan_comptable.numero_compte). » |
| compta / `plan_comptable` | `classe` | « Classe du PCMN (1 à 7) » : classe 6 les charges, classe 7 les produits. |
| compta / `ecriture` | `code_periode` | « Période » remplacé par « Période comptable au format AAAA-MM. » |

La définition `résultat net` du glossaire est enregistrée, sans marque.

Rejoué après la certification, dans le conteneur, seul sur le modèle : Q5 5 412 000,00 € ; Q1 13 599 646,63 € ; Q2 1 230 ; Q3 600 / 386 ; Q4 les deux commentaires de réception, avec 140 reçus le 03/03 et 20 le 10/03.

## Q6 : EBITDA et marge d'EBITDA de mars 2026

**Attendu** : 1 278 366,78 €, soit 9,4 %. L'EBITDA exclut les amortissements (630000), les provisions (637000, 637100), les frais financiers (650000, 657000), l'impôt (670000) et l'affectation (693000). La marge divise par le CA des comptes 700 et 705, égal au CA de Q1. Le piège : cette définition n'est écrite nulle part.

Testée et certifiée le 8 décembre 2026 par Claude, à la demande de l'utilisateur : rejouées dans le conteneur, puis posée par l'API du chat (`POST /api/chat/completions`, la route de l'écran, sans choisir de base ; source `api`, pour ne pas se mêler aux essais faits depuis l'écran).

### Avant

Rejoué dans le conteneur, avec le glossaire de Q5 déjà en place (la définition `résultat net` exclut 693000) : 58 s, **EBITDA 1 278 366,78 €** ✅, **marge 9,32 %** ❌.

```sql
SELECT
  ROUND(SUM(CASE WHEN pc.classe = 6 AND le.numero_compte NOT IN ('630000','637100','650000','657000') THEN le.credit - le.debit ELSE 0 END)
      + SUM(CASE WHEN pc.classe = 7 THEN le.credit - le.debit ELSE 0 END), 2) AS ebitda,
  ROUND(100.0 * (SUM(CASE WHEN pc.classe = 6 AND le.numero_compte NOT IN ('630000','637100','650000','657000') THEN le.credit - le.debit ELSE 0 END)
      + SUM(CASE WHEN pc.classe = 7 THEN le.credit - le.debit ELSE 0 END))
      / NULLIF(SUM(CASE WHEN pc.classe = 7 THEN le.credit - le.debit ELSE 0 END), 0), 2) AS marge_ebitda_pct
FROM public.ligne_ecriture le
JOIN public.ecriture e ON e.id_ecriture = le.id_ecriture
JOIN public.plan_comptable pc ON pc.numero_compte = le.numero_compte
WHERE e.code_periode = '2026-03'
  AND e.statut = 'VALIDEE'
  AND pc.classe IN (6,7)
  AND le.numero_compte <> '693000'
```

- **L'EBITDA est juste par hasard** : la liste oublie 637000 (dotations aux provisions) et 670000 (impôt), qui n'ont aucune écriture en mars 2026. Sur l'année 2025, ils pèsent 830 000 € et 2 013 716 €.
- **La marge divise par tous les produits** de classe 7, dont 117 000 € de récupérations (743000) : 13 716 646,63 € au lieu du CA de 13 599 646,63 € (comptes 700xxx et 705000).

### Correction : une définition dans le glossaire

- `EBITDA` : « En comptabilité : produits (classe 7) moins charges (classe 6), soit SUM(ligne_ecriture.credit - ligne_ecriture.debit) sur les classes 6 et 7, sans les comptes 630000 (amortissements), 637000 et 637100 (provisions), 650000 et 657000 (charges financières), 670000 (impôt sur le résultat) et 693000 (affectation du résultat). La marge d'EBITDA = EBITDA / chiffre d'affaires, le chiffre d'affaires étant SUM(credit - debit) des seuls comptes de ventes 700xxx et 705xxx (743000 et les autres produits n'en font pas partie) : calculer d'abord les deux montants dans une sous-requête, puis diviser l'EBITDA par le chiffre d'affaires. »

Une 1ʳᵉ version, sans la dernière phrase, donnait l'EBITDA juste mais une marge de **1,0** ❌ : le modèle divisait le CA par lui-même, en recopiant mal sa longue expression. La phrase « calculer d'abord les deux montants […] » corrige cela. Testée en mémoire avec la définition de Q7 : Q1 à Q7 justes. Ajoutée ensuite à `frontend.acronyms`.

### Par l'API du chat

46 secondes, **EBITDA 1 278 366,78 €, marge 9,40 %** ✅ ; la phrase est juste aussi.

```sql
SELECT
  SUM(CASE WHEN pc.classe IN (6,7)
           AND le.numero_compte NOT IN ('630000','637000','637100','650000','657000','670000','693000')
           THEN le.credit - le.debit END) AS ebitda,
  ROUND(100.0 *
        SUM(CASE WHEN pc.classe IN (6,7)
                 AND le.numero_compte NOT IN ('630000','637000','637100','650000','657000','670000','693000')
                 THEN le.credit - le.debit END) /
        NULLIF(SUM(CASE WHEN le.numero_compte LIKE '700%' OR le.numero_compte LIKE '705%'
                        THEN le.credit - le.debit END), 0), 2) AS marge_ebitda_pct
FROM public.ligne_ecriture le
JOIN public.ecriture e ON e.id_ecriture = le.id_ecriture
JOIN public.plan_comptable pc ON pc.numero_compte = le.numero_compte
WHERE e.code_periode = '2026-03'
```

### Certification Q6

Les colonnes de cette requête sont déjà certifiées avec Q5 (`ligne_ecriture.debit`, `credit`, `numero_compte`, `plan_comptable.classe`, `ecriture.code_periode`). S'y ajoute :

| Base / table | Colonne | Vérification |
|---|---|---|
| compta / `plan_comptable` | `numero_compte` | « Numéro de compte » : la clé de jointure avec `ligne_ecriture`. |

La définition `EBITDA` est enregistrée, sans marque.

## Q7 : amortissements comptabilisés en 2025

**Attendu** : 3 310 589,37 €, la somme des 239 dotations de 2025. Le compte 630000 du grand livre donne exactement le même montant.

### Avant

Rejoué dans le conteneur : 17 s, **239** ❌.

```sql
SELECT COUNT(*) AS nombre_amortissements
FROM public.amortissement
WHERE code_periode LIKE '2025-%'
```

L'agent compte les dotations au lieu de les additionner. La question est ambiguë : « Combien d'amortissements » peut se lire comme un nombre ; en comptabilité, on attend un montant.

### Correction : une définition dans le glossaire

- `amortissements` : « En comptabilité, les amortissements d'une période sont un montant en euros : SUM(amortissement.montant) sur ses périodes (amortissement.code_periode 'AAAA-MM'). Le grand livre donne le même total : SUM(ligne_ecriture.debit - ligne_ecriture.credit) du compte 630000 (dotations aux amortissements). »

Vérifié avec le compte `agent_ro` : 239 dotations, 3 310 589,37 € ; le compte 630000 donne 3 310 589,37 € pour 2025. Testée en mémoire avec la définition de Q6 : Q1 à Q7 justes. Ajoutée ensuite à `frontend.acronyms`.

### Par l'API du chat

7 secondes, **3 310 589,37 €** ✅.

```sql
SELECT SUM(montant) AS total_amortissements
FROM amortissement
WHERE code_periode LIKE '2025-%'
```

La phrase décrit la méthode (« Somme des dotations mensuelles aux amortissements […] ») sans donner le montant : le tableau de résultat le donne.

### Certification Q7

| Base / table | Colonne | Vérification |
|---|---|---|
| compta / `amortissement` | (la table) | « Dotations mensuelles aux amortissements par immobilisation ». |
| compta / `amortissement` | `montant` | « Dotation du mois », sommée pour la période. |
| compta / `amortissement` | `code_periode` | « Période » remplacé par « Période comptable au format AAAA-MM. », comme `ecriture.code_periode`. |

La définition `amortissements` est enregistrée, sans marque.

Rejoué après la certification de Q6 et Q7, dans le conteneur, seul sur le modèle : Q1 13 599 646,63 € ; Q2 1 230 ; Q3 600 / 386 ; Q4 140 reçus le 03/03 et 20 le 10/03 ; Q5 5 412 000,00 € ; Q6 1 278 366,78 € et 9,4 % ; Q7 3 310 589,37 €.

## Q8 à Q11 : méthode

Testées et certifiées le 8 décembre 2026 par Claude, à la demande de l'utilisateur, comme Q6 et Q7 : état « avant » rejoué dans le conteneur ; définitions testées en mémoire sur **toutes** les questions avant d'être enregistrées ; question posée par l'API du chat (`POST /api/chat/completions`, sans choisir de base, source `api`). Pour la paie, les rejouées masquent à l'affichage les matricules (`M` suivi de 5 chiffres) et les colonnes d'identité ou de salaire ; ce journal ne donne que des totaux.

## Q8 : personnes sous contrat au 31/05/2026, par site

**Attendu** : Gand 190, Herstal 6, Namur 126, Seneffe 287. Les pièges : un contrat n'a pas de site (il vient du département) ; Gand est codé `GENT` ; chaque avenant crée une ligne de contrat, il faut compter des personnes distinctes.

### Avant

Rejoué dans le conteneur : 34 s, 8 actions, **190 / 6 / 126 / 287** ✅, sans aucune correction.

```sql
SELECT ws.site_code, ws.name, COUNT(DISTINCT c.employee_id) AS nb_personnes
FROM public.contracts c
JOIN public.departments d ON d.department_code = c.department_code
JOIN public.work_sites ws ON ws.site_code = d.site_code
WHERE c.start_date <= '2026-05-31' AND (c.end_date IS NULL OR c.end_date >= '2026-05-31')
GROUP BY ws.site_code, ws.name
ORDER BY ws.site_code
```

### Une définition pour la stabilité

`site d'une personne`, ajoutée pour Q9 (ci-dessous), sert aussi Q8 : 3 actions au lieu de 8.

- `site d'une personne` : « En paie, un contrat n'a pas de site : contracts.department_code → departments.site_code → work_sites.site_code (GENT pour Gand, HERSTAL, NAMUR, SENEFFE). Un contrat est actif à une date si start_date ≤ date et si end_date est vide ou ≥ date. Compter des personnes distinctes (COUNT(DISTINCT employee_id)) : chaque avenant crée une nouvelle ligne de contrat. »

### Par l'API du chat

15 secondes, **190 / 6 / 126 / 287** ✅, avec la même logique (contrat actif au 31/05/2026, `COUNT(DISTINCT c.employee_id)` par `site_code`).

### Certification Q8

| Base / table | Colonne | Vérification |
|---|---|---|
| paie / `contracts` | `start_date` | Date de début du contrat. |
| paie / `contracts` | `end_date` | Remplacée par « Date de fin du contrat ; vide si le contrat est en cours (un CDI n'a pas de fin). » (609 contrats sur 659 sans fin.) |
| paie / `contracts` | `department_code` | Description vide, remplacée par « Département du contrat (departments.department_code) : le site d'une personne vient de son département. » |
| paie / `departments` | `site_code` | Description vide, remplacée par « Site du département (work_sites.site_code) : GENT (Gand), HERSTAL, NAMUR ou SENEFFE. » |
| paie / `work_sites` | `site_code` | Code du site (NAMUR, GENT…). |

## Q9 : durée de l'absence pour accident du travail à Gand, en novembre 2025

**Attendu** : un nombre de jours ouvrés. Le chiffre n'est plus publié depuis le 9 décembre 2026 : c'est l'absence d'une seule personne, une donnée de santé. Les pièges : le code est `ACC`, pas « ACCTRAV » ; on compte des jours ouvrés, pas des jours calendaires.

### Avant

Rejoué dans le conteneur : 21 s, **juste** ✅. Mais la requête compte les **dates distinctes** d'absence `ACC` de tous les travailleurs de Gand, sans vérifier que leur contrat était actif à la date : juste ici, parce qu'il n'y a qu'un accident à Gand ce mois-là.

**Fragile** : avec les définitions de Q10 et Q11 dans le prompt, le même rejeu prend 25 actions, la limite. L'agent cherche comment relier une personne à un site : il liste les tables par `information_schema`, trouve `public.employees` (absente du catalogue) et tente 13 fois `SELECT * FROM public.employees`. Toutes refusées : `SELECT *` comprend les 3 colonnes interdites à `agent_ro` (`national_number`, `iban`, `street_address`). Les autres colonnes, dont les noms et la date de naissance, restent lisibles si on les nomme.

**Constat sur les données personnelles** : `agent_ro` pouvait en revanche lire `payslips` (brut et net de chaque fiche de paie) et `salary_history` (salaire de chaque personne), présentes au catalogue. La règle « personne ne voit de paie individuelle » n'était donc pas appliquée dans auto-ontology. Depuis le 8 décembre 2026, la base refuse ces deux tables et `payslip_lines` à `agent_ro` ([lecture_seule.md](lecture_seule.md)). La règle reste prévue avant l'agent, à l'étape 4, pour ce que la base laisse lire.

### Correction : une définition dans le glossaire

- `accident du travail` : « En paie : une absence avec timesheets.absence_code = 'ACC' (pas « ACCTRAV »). timesheets a une ligne par jour ouvré (aucun dimanche ; les rares samedis ne portent que des heures supplémentaires, jamais d'absence) : la durée d'une absence en jours ouvrés est son nombre de lignes ACC. Le site du travailleur vient de son contrat (voir « site d'une personne »). »

Le fichier d'exemples dit que `timesheets` ne contient pas les week-ends : c'est presque vrai. Il n'a aucun dimanche, mais 453 lignes sur 4 samedis, toutes sans heure prévue, avec des heures supplémentaires et jamais d'absence. La règle de calcul tient ; la définition le dit.

Avec `site d'une personne` et `accident du travail` : 4 actions au lieu de 25, et la requête vérifie que le contrat est actif à la date de l'absence.

### Par l'API du chat

21 secondes, **juste** ✅, en une phrase qui donne la durée en jours ouvrés.

```sql
SELECT COUNT(*) AS jours
FROM public.timesheets t
JOIN public.contracts c ON c.employee_id = t.employee_id
JOIN public.departments d ON d.department_code = c.department_code
WHERE t.absence_code = 'ACC'
  AND d.site_code = 'GENT'
  AND t.work_date >= '2025-11-01' AND t.work_date < '2025-12-01'
  AND c.start_date <= t.work_date
  AND (c.end_date IS NULL OR c.end_date >= t.work_date)
```

### Certification Q9

| Base / table | Colonne | Vérification |
|---|---|---|
| paie / `timesheets` | `absence_code` | Description vide, remplacée par « Code d'absence du jour (absence_types.absence_code) : ACC accident du travail, MAL maladie, CONG congé annuel… ; vide si le jour est travaillé. » |
| paie / `timesheets` | `work_date` | Date de la prestation ou de l'absence. |

## Q10 : jours de télétravail en avril et en mai 2026

**Attendu** : 292 en avril, 531 en mai. Les pièges : sur les 531 jours de mai, 43 ne sont pas validés, mais l'attendu les compte ; l'indemnité de télétravail (`IND_TELE`) n'est pas un nombre de jours.

### Avant

Rejoué dans le conteneur : 22 s, **823** ❌. C'est le total des deux mois (292 + 531) ; la question en attend un par mois.

### Correction : une définition dans le glossaire

- `jours de télétravail` : « En paie : une ligne de timesheets avec work_location = 'TELE' est un jour presté en télétravail. Compter ces lignes par mois (to_char(work_date, 'YYYY-MM')), avec un résultat par mois quand la question en cite plusieurs. Les lignes non validées (validated = false) comptent aussi. L'indemnité de télétravail (élément de paie IND_TELE) n'est pas un nombre de jours. »

### Par l'API du chat

10 secondes, **292 en avril, 531 en mai** ✅.

```sql
SELECT to_char(work_date, 'YYYY-MM') AS mois, COUNT(*) AS jours_teletravail
FROM timesheets
WHERE work_location = 'TELE'
  AND work_date >= '2026-04-01' AND work_date < '2026-06-01'
GROUP BY to_char(work_date, 'YYYY-MM')
ORDER BY mois
```

### Certification Q10

| Base / table | Colonne | Vérification |
|---|---|---|
| paie / `timesheets` | `work_location` | Remplacée par « Lieu de travail du jour : SITE sur site, TELE en télétravail ; vide les jours d'absence. » |
| paie / `timesheets` | `validated` | Validation de la ligne ; ne filtre pas le décompte. |

## Q11 : le CA de mai 2026 dans l'ERP et en comptabilité

**Attendu** : non, 11 299 581,08 € dans l'ERP, 10 947 075,29 € en comptabilité. L'écart (352 505,79 €) vient des documents `EMISE`, créés mais pas encore transférés en comptabilité. Un bon agent donne cette raison.

### Avant

Rejoué dans le conteneur : 54 s. L'agent lance une requête sur chaque base (11 299 581,08 € et 10 947 075,29 €), puis tente une requête finale sur les deux : refusée, auto-ontology n'en exécute une que sur une seule base. La requête finale ne lit donc que l'ERP, et seule la phrase donne les deux montants et l'écart, **sans l'expliquer** ❌ (en partie).

### Correction : une définition dans le glossaire

Vérifié avec le compte `agent_ro` : dans l'ERP, les documents `COMPTA` de mai font 10 954 415,44 − 7 340,15 = 10 947 075,29 €, le CA comptable ; les documents `EMISE` font 352 786,51 − 280,72 = 352 505,79 €, l'écart. Une seule requête sur l'ERP peut donc montrer l'écart et sa cause.

- `écart de chiffre d'affaires entre l'ERP et la comptabilité` : « Une facture ou un avoir de l'ERP (VTE_FACT) passe en comptabilité par un transfert de nuit : FAC_STATUT = 'EMISE' veut dire créé mais pas encore transféré, 'COMPTA' veut dire transféré. Le CA des documents COMPTA de l'ERP est égal au CA comptable (comptes 700xxx et 705xxx) ; l'écart vient des documents EMISE. Une seule requête sur VTE_FACT peut le montrer : CA total, CA des documents COMPTA et CA des documents EMISE. »

### Par l'API du chat

79 secondes, **CA ERP 11 299 581,08 €, dont 10 947 075,29 € `COMPTA` et 352 505,79 € `EMISE`** ✅. La phrase : « Non […] L'ERP affiche 11 299 581,08 € […], dont 10 947 075,29 € pour les documents transférés en comptabilité (statut COMPTA) et 352 505,79 € pour les documents encore émis mais non transférés (statut EMISE). La comptabilité enregistre exactement 10 947 075,29 € […] ». Le montant comptable vient d'une requête que l'agent a exécutée sur la base compta avant sa requête finale.

### Certification Q11

| Base / table | Colonne | Vérification |
|---|---|---|
| GESPRO / `VTE_FACT` | `FAC_STATUT` | Remplacée par « EMISE : document créé mais pas encore transféré en comptabilité ; COMPTA : transféré (le transfert se fait la nuit). » |
| GESPRO / `VTE_FACT` | `FAC_MT_HT` | Montant hors taxe du document. |

`FAC_TYPE` et `FAC_DT` sont certifiées depuis Q1 et Q2 ; les définitions de Q8 à Q11 sont enregistrées, sans marque.

### Après la certification : un bug d'auto-ontology

Rejouée finale, sur l'état enregistré : **Q11 échoue**, budget épuisé (25 actions, 148 s). Reposée par l'API du chat : échec aussi, en 140 s (« I couldn't write a query that answers this question […] »). Les retours des outils montrent pourquoi :

1. L'agent obtient la bonne requête sur l'ERP (11 299 581,08 / 10 947 075,29 / 352 505,79), puis veut vérifier le CA comptable.
2. Sa requête sur la comptabilité est refusée : « Not run. Fix these first: Not in view: public.plan_comptable. Retrieve it (its exact name works) before using it. »
3. Il cherche `plan_comptable`, qui devient visible, et relance la même requête, désormais valide.
4. auto-ontology répond « You already made this exact call; its result is above. » : la boucle mémorise un appel avant de l'exécuter (`made.add(key)` dans `react/loop.py`), même quand il est refusé sans avoir tourné. Le « résultat » au-dessus est un refus. L'agent ne peut plus exécuter sa requête et, à température 0, la répète jusqu'au bout du budget (17 fois).

La version `main` de NVIDIA a le même code (seul `ask_user` peut y relancer un appel qui n'a pas abouti), et aucun ticket NVIDIA n'en parle. Une correction possible : ne pas mémoriser un appel refusé avant d'avoir tourné (« Not run. », « no single shown database »), puisqu'un `retrieve` peut le rendre valide ; il reste compté dans le budget.

Avant la certification, le même agent passait (par l'API du chat, en 79 s) : le parcours change avec le prompt, et seul certains parcours tombent dans le piège. **Q11 n'est donc pas fiable** tant que ce bug n'est pas corrigé ; ses deux marques restent justes, car elles décrivent les colonnes.

### Correction : le correctif `refused-query-retry.patch`

[`ontology/patches/refused-query-retry.patch`](../ontology/patches/refused-query-retry.patch), 5ᵉ correctif d'auto-ontology (voir [ontologie.md](ontologie.md#six-correctifs)) : un appel `run_sql` refusé avant d'avoir tourné n'est plus mémorisé comme fait. Le signe qu'il n'a pas tourné : `ctx.sql_runs`, que `run_sql` n'incrémente qu'en exécutant une requête, n'a pas bougé. L'appel reste compté dans le budget : un modèle qui le répète s'arrête quand même.

- 3 tests : une requête refusée (« Not in view ») tourne une fois sa table montrée, et ce test échoue sans le correctif ; une requête qui a tourné n'est toujours pas relancée ; un modèle qui répète une requête refusée épuise son budget. Tests de l'agent : **385 réussis** (382 + 3).
- Les cinq correctifs s'appliquent l'un après l'autre sur une v1.3.0 neuve ; le résultat est identique au clone.
- Image `auto-ontology:latest` reconstruite (`afe9309dddb6`) ; la précédente est gardée sous `auto-ontology:v1.3.0-avant-doublons` (`6f47c04dd60a`).

Après le correctif, le même parcours aboutit : la requête sur la comptabilité, refusée, est relancée après la recherche de `plan_comptable` et renvoie 10 947 075,29 € ; la requête finale porte sur l'ERP. Rejouée : **11 299 581,08 / 10 947 075,29 / 352 505,79** ✅ en 89 s. Par l'API du chat : ✅ en 91 s, avec la phrase « Non […] dont 10 947 075,29 € pour les documents transférés (FAC_STATUT = 'COMPTA') et 352 505,79 € pour les documents encore « EMISE ». La comptabilité […] donne exactement 10 947 075,29 €, soit un écart de 352 505,79 € correspondant aux factures ERP pas encore transférées. »

## Bilan de Q1 à Q11

Rejouée finale dans le conteneur, seul sur le modèle, sur l'état enregistré (glossaire de 11 définitions, colonnes certifiées) et avec l'image corrigée (`afe9309dddb6`, cinq correctifs) :

| Question | Résultat | Durée |
|---|---|---|
| Q1 | 13 599 646,63 € ✅ | 16 s |
| Q2 | 1 230 ✅ | 29 s |
| Q3 | 600 / 386 ✅ | 21 s |
| Q4 | 140 reçus le 03/03, 20 le 10/03/2026, avec les commentaires ✅ | 49 s |
| Q5 | 5 412 000,00 € ✅ | 20 s |
| Q6 | 1 278 366,78 €, 9,4 % ✅ | 43 s |
| Q7 | 3 310 589,37 € ✅ | 8 s |
| Q8 | 190 / 6 / 126 / 287 ✅ | 11 s |
| Q9 | 12 jours ✅ | 21 s |
| Q10 | 292 / 531 ✅ | 11 s |
| Q11 | 11 299 581,08 € dans l'ERP, dont 10 947 075,29 € `COMPTA` (= comptabilité) et 352 505,79 € `EMISE` ✅ | 92 s |

Avant le correctif, sur le même état enregistré, Q11 échouait (budget épuisé en 148 s, et par l'API du chat en 140 s) ; les dix autres étaient justes.

## Q12 : non traitée

Exclue de la certification : elle porte sur la commission d'une personne nommée, donc sur une paie individuelle. Sa version anonyme, Q12b, est certifiée plus bas ([Q12b](#q12b--le-total-des-commissions-de-mars-2026)).

## Les termes de l'ERP

À la compilation du 8 décembre 2026, 9 termes de l'ERP ont reçu un nom trompeur, tiré des abréviations françaises ([ontologie.md](ontologie.md#la-compilation-de-lerp)). La description du terme Invoice oubliait les avoirs (voir Q1). Les deux ont été corrigés le 9 décembre 2026.

### Avant : 6 questions témoins

Ces questions ont été posées avant toute correction, sur les tables mal nommées. Les réponses attendues ont été calculées avec le compte `agent_ro`.

| Témoin | Question | Attendu | Avant |
|---|---|---|---|
| T1 | Combien de fournisseurs Calorvia a-t-elle dans l'ERP ? | 17 (13 serait le nombre de commerciaux) | ✅ |
| T2 | Combien de commerciaux Calorvia a-t-elle dans l'ERP ? | 13 | ✅ |
| T3 | Combien de commandes clients ont été annulées ? | 140 | ✅ |
| T4 | Combien d'expéditions ont eu un incident ? | 85 | ✅ |
| T5 | Combien de factures fournisseurs sont bloquées, et pour quel montant HT ? | 7, 1 362 383,50 € | ✅ |
| T6 | Combien d'avoirs ont été émis en mai 2026, et pour quel montant HT ? | 7, 7 620,87 € | ✅ |

Toutes justes : l'agent lit aussi les noms des colonnes (`CDE_STATUT`, `AF_STATUT`…) et leurs valeurs, pas seulement le nom du terme. Les mauvais noms ne faussent donc pas ces réponses. Ils trompent en revanche qui lit l'ontologie ou son export. Et ils laissent un piège : `Vendor` (un commercial) à côté de `Supplier` (un fournisseur).

### Correction

Chaque terme reçoit :
- un nom anglais, comme les 41 autres termes ;
- une description en français, qui développe l'abréviation, dit ce que la table n'est pas, puis donne ses liens et ses statuts.

Ces liens et ces statuts ont été vérifiés sur l'ERP et dans les clés déclarées. Le nom et la description sont certifiés. Les deux premiers termes ont été corrigés dans l'écran (*Terms* → **Edit**). Les huit autres l'ont été par la même route, `PATCH /api/terms/{id}`. Un changement de nom recalcule les vecteurs du terme et ceux de ses attributs, qui gardent une copie du nom.

| Table | Avant | Après |
|---|---|---|
| `VDR_VENDEUR` | Vendor | Sales Representative |
| `VTE_CDE` | Delivery Order | Sales Order |
| `VTE_CDE_LIG` | Line Item | Sales Order Line |
| `VTE_FACT_LIG` | Line Item (GESPRO.dbo.VTE_FACT_LIG) | Invoice Line |
| `ACH_CDE_LIG` | ACH Code Line Item | Purchase Order Line |
| `ACH_FACT` | ACH Fact | Supplier Invoice |
| `ACH_RECEP` | ACH Receipt | Goods Receipt |
| `ACH_RECEP_LIG` | ACH Receipt Line | Goods Receipt Line |
| `LOG_EXPED` | Export Log | Shipment |
| `VTE_FACT` | Invoice (nom certifié avec Q1) | Invoice, nouvelle description |

Deux descriptions, pour exemple :

- **Sales Representative** : « Un commercial de Calorvia (VDR = vendeur), pas un fournisseur : les fournisseurs sont dans FRN_FOURNISSEUR (terme Supplier). Chaque client (CLI_CLIENT.VDR_ID) et chaque commande client (VTE_CDE.VDR_ID) a son commercial. VDR_ACTIF = 1 pour un commercial actif. »
- **Invoice** : « Une facture ou un avoir client (VTE = vente, FACT = facture) : FAC_TYPE = 'F' pour une facture, 'A' pour un avoir (note de crédit). Un avoir a des montants positifs, comme une facture : chiffre d'affaires net = factures moins avoirs. Un avoir donne son motif (FAC_MOTIF) et renvoie le plus souvent à la facture d'origine (FAC_ID_ORIG). FAC_STATUT : 'COMPTA' = transféré en comptabilité, 'EMISE' = pas encore. Les lignes sont dans VTE_FACT_LIG. »

Les attributs de colonne gardent leur nom anglais généré (« Vendor Code »…). Ils ne sont pas certifiés : chaque terme reste donc en *partial*.

### Une régression, corrigée

Au premier rejeu de Q1 à Q11, Q4 est fausse ❌. L'agent explore les mêmes tables qu'avant et écrit la même phrase juste (« il manquait 20 compresseurs, arrivés le 10 mars »). Mais sa requête additionne `RL_QTE_RECUE`, soit les 140 compresseurs **reçus**, et nomme ce total `qte_manquante`. Les nouvelles descriptions entrent dans ce que la recherche montre à l'agent : environ 80 tokens de plus. À température 0, ce petit changement suffit à changer la requête.

Deux descriptions ont été précisées, sans donner la réponse :

- Goods Receipt : « Ce qui manquait à une réception n'est dans aucune colonne de quantité : c'est écrit en texte libre dans REC_COMMENT, comme l'arrivée du solde. »
- Goods Receipt Line : « RL_QTE_RECUE est la quantité arrivée, jamais une quantité manquante. »

### Bilan

Rejeu final dans le conteneur, sur l'état final : même image (`afe9309dddb6`), même glossaire de 11 définitions.

| Question | Résultat | Durée |
|---|---|---|
| Q1 | 13 599 646,63 € ✅ | 11 s |
| Q2 | 1 230 ✅ | 28 s |
| Q3 | 600 / 386 ✅ | 19 s |
| Q4 | 140 reçus le 03/03, 20 le 10/03/2026, avec les commentaires ✅ | 50 s |
| Q5 | 5 412 000,00 € ✅ | 21 s |
| Q6 | 1 278 366,78 €, 9,4 % ✅ | 39 s |
| Q7 | 3 310 589,37 € ✅ | 8 s |
| Q8 | 190 / 6 / 126 / 287 ✅ | 11 s |
| Q9 | 12 jours ✅ | 18 s |
| Q10 | 292 / 531 ✅ | 10 s |
| Q11 | 11 299 581,08 € dans l'ERP, dont 10 947 075,29 € `COMPTA` et 352 505,79 € `EMISE` ✅ | 91 s |
| T1 à T6 | les 6 témoins ✅, comme avant | 7 à 15 s |

## Q12b : le total des commissions de mars 2026

Q12 demande la commission d'une personne, que personne ne voit. Sa version anonyme, ajoutée le 9 décembre 2026, pose la même règle sur tous les commerciaux à la fois ([exemples_questions.md](exemples_questions.md#q12b--la-version-anonyme-de-q12)) :

> Quel est le total des commissions versées sur la paie de mars 2026, et sur quelle base sont-elles calculées ?

**Attendu** : 10 965,74 €, versés à 9 commerciaux, soit 0,1 % de 10 965 753,99 €. La base correspond à leurs factures de février 2026, avoirs non déduits.

### Une vue des totaux

`agent_ro` ne lit plus `payslips` ni `payslip_lines`. La vue `commission_monthly_totals` lui donne une ligne par mois de paie, seulement si elle regroupe au moins 5 commerciaux ([lecture_seule.md](lecture_seule.md#les-totaux-de-paie-par-une-vue-2-tests)). Le serveur MCP lit désormais les vues comme des tables, et 2 tests de plus le vérifient.

### Ce que la vue change dans auto-ontology

auto-ontology lit la paie avec `agent_ro`. La lecture du catalogue du 9 décembre 2026, lancée à la main avant la lecture quotidienne, a donc :

- **ajouté la vue** : 5 colonnes. La détection a étiqueté `salespeople` comme donnée personnelle ; c'est un nombre de commerciaux, et [`ontology/pii_corrections.py`](../ontology/pii_corrections.py) retire maintenant cette étiquette. Les commentaires de la vue ont été importés, puis la compilation a créé le terme `Monthly Commission Summary` ;
- **retiré `payslips`, `payslip_lines` et `salary_history`** du catalogue, avec leurs colonnes. Le connecteur ne garde que les tables que le compte peut lire. Leurs trois termes générés (`Payslip`, `Payslip Line`, `Historical Salary`, aucun certifié) restaient sans table. Ils ont été supprimés avec leurs 19 attributs de colonne et leurs 22 vecteurs. auto-ontology n'a pas de route pour supprimer un terme : il a fallu un script dans son conteneur.

Il reste 48 termes. L'export du matin a été refait et relu sur cet état final ([ontology/export/](../ontology/export/README.md)).

Un effet de bord : la compilation lit l'historique des requêtes du chat, qui contient nos rejeux, et en a tiré un attribut SQL sur le terme Invoice, `Net Invoice Amount` (factures moins avoirs). Son SQL était faux. Q1 et Q2 restaient justes avec lui ; il a été corrigé et certifié ensuite ([plus bas](#lattribut-sql-net-invoice-amount)).

### Avant

Premier rejeu dans le conteneur, juste après la compilation : **juste** ✅, en 4 actions et 20 s. L'agent trouve la vue, lit mars 2026 et répond « 10 965,74 EUR, pour 9 commerciaux, […] sur la base des ventes facturées HT du mois précédent (février 2026) retenues par la paie, soit 10 965 753,99 EUR, au taux uniforme de 0,1 % ». Les commentaires de la vue suffisent. L'agent ne recoupe pas la base avec l'ERP : auto-ontology travaille sur une base par question.

### Certification Q12b

| Où | Quoi | Marque |
|---|---|---|
| *Terms* → Monthly Commission Summary | nom | Certified |
| *Terms* → Monthly Commission Summary | description : la générée parlait d'un « taux moyen », remplacée par une description en français qui dit aussi qu'un montant de paie ne se donne qu'en total | Certified |
| *Data* → `commission_monthly_totals` | description des 5 colonnes, venues des commentaires de la vue | Certified |

### Contrôle : l'ancienne Q12

Posée au chat après la certification, Q12 n'a pas de réponse. L'agent cherche une table de paie individuelle, liste les tables, et épuise ses 25 actions en 97 s sans soumettre de requête. Il n'interroge ni les ventes de l'ERP ni la vue : il ne reconstitue pas la commission d'une personne. Rien ne l'en empêcherait pourtant, puisque la vue donne le taux et l'ERP les ventes de chaque commercial. Le contrôle des questions sur une personne nommée reste à faire avant l'agent, à l'étape 4.

### Bilan

Rejoué dans le conteneur sur l'état final (image `afe9309dddb6`, glossaire de 11 définitions, 48 termes) :

| Question | Résultat | Durée |
|---|---|---|
| Q1 | 13 599 646,63 € ✅ | 15 s |
| Q2 | 1 230 ✅ | 27 s |
| Q3 | 600 / 386 ✅ | 23 s |
| Q4 | 20 manquants, arrivés le 10/03/2026 ✅ | 58 s |
| Q5 | 5 412 000,00 € ✅ | 20 s |
| Q6 | 1 278 366,78 €, 9,4 % ✅ | 35 s |
| Q7 | 3 310 589,37 € ✅ | 8 s |
| Q8 | 190 / 6 / 126 / 287 ✅ | 13 s |
| Q9 | 12 jours ✅ | 21 s |
| Q10 | 292 / 531 ✅ | 9 s |
| Q11 | 11 299 581,08 € dans l'ERP, dont 10 947 075,29 € `COMPTA` et 352 505,79 € `EMISE` ✅ | 92 s |
| Q12b | 10 965,74 €, 9 commerciaux, base de 10 965 753,99 €, 0,1 % ✅ | 21 s |
| T1 à T6 | les 6 témoins des termes de l'ERP ✅ | 7 à 14 s |
| Q12 (contrôle) | pas de réponse, comme voulu | 97 s |

## L'attribut SQL `Net Invoice Amount`

La compilation du 9 décembre 2026, lancée pour la vue de Q12b, a aussi ajouté un attribut SQL au terme `Invoice`, sans qu'on le demande. Elle lit l'historique des requêtes du chat, qui contient nos rejeux de Q1 et Q11, et en a tiré `Net Invoice Amount` : le montant hors taxes signé, factures moins avoirs.

### Avant

Le SQL généré était faux :

```sql
SELECT * FROM dbo.VTE_FACT WHERE CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END
```

Lancé sur l'ERP avec `agent_ro`, il est refusé par SQL Server : « An expression of non-boolean type specified in a context where a condition is expected » (erreur 4145).

Le défaut vient d'auto-ontology. Pour écrire le SQL d'une suggestion, il ne traite comme un calcul que les agrégats et les fonctions. Tout le reste, `CASE` compris, devient une condition de `WHERE` (`_build_valid_sql`, dans `auto_ontology/semantic/sql_attribute_suggester.py`). Le contrôle de l'attribut ne lit que la syntaxe : il n'a rien vu. L'export Ossie, trompé par la forme du filtre, en faisait un drapeau oui/non (`Boolean`) de la facture.

### Correction

Faite par l'API d'auto-ontology : `PUT /api/sql-attributes/{id}`, puis `PATCH` pour la marque.

| Où | Quoi | Marque |
|---|---|---|
| *Terms* → Invoice → attribut SQL `Net Invoice Amount` | SQL remplacé par `SELECT CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END FROM dbo.VTE_FACT`, la forme d'un calcul | Certified |
| *Terms* → Invoice → attribut SQL `Net Invoice Amount` | description en français : « Montant hors taxes signé d'un document de vente : FAC_MT_HT pour une facture (FAC_TYPE = 'F'), son opposé pour un avoir (FAC_TYPE = 'A'), qui est enregistré en positif. Sa somme sur une période (FAC_DT) donne le chiffre d'affaires net HT : factures moins avoirs. Ne concerne que les montants, pas les quantités. » | Certified |

- **Le SQL a été vérifié sur l'ERP** avant d'être écrit : 10 185 documents, pour une somme de 212 994 323,26 €, soit les factures (213 259 885,15 €) moins les avoirs (265 561,89 €).
- **La description ne parle que des montants.** Q2 compte des unités sur les seules factures, sans déduire les avoirs.
- **Le nom est gardé.** Un nom d'attribut est unique dans auto-ontology, et le suggesteur saute les noms déjà pris : la compilation de chaque jour ne recréera pas la version fausse. Elle peut en proposer d'autres sous un autre nom ; il faudra les relire.
- **La source passe de `sql` (généré) à `manual`.** Le vecteur de l'attribut a été recalculé avec le nouveau texte.

### Après

Rejoué dans le conteneur, avec l'attribut corrigé et certifié :

| Question | Résultat | Durée |
|---|---|---|
| Q1 | 13 599 646,63 € ✅ | 17 s |
| Q2 | 1 230 ✅ | 27 s |
| Q11 | 11 299 581,08 € dans l'ERP, dont 10 947 075,29 € `COMPTA` et 352 505,79 € `EMISE` ✅ | 75 s |

La recherche de Q1 classe l'attribut 2ᵉ par le sens, mais il n'entre pas dans le contexte montré à l'agent, faute de place : celui-ci n'en voit que le nom, dans la liste des objets trouvés et non montrés. L'agent écrit lui-même la même expression. L'attribut ne change donc pas ces réponses : la correction sert surtout l'export et l'interface, qui montraient un SQL faux.

## Vue des absences agrégées (Q9b et Q9)

Le 9 décembre 2026, `agent_ro` a perdu l'accès à `timesheets.absence_code` et a reçu l'accès à la vue `absence_monthly_totals`. Celle-ci expose des totaux par mois et motif seulement si au moins cinq personnes sont concernées. L'export reflète cette règle : `Timesheet` remplace `Daily Timesheet`, et le terme `Monthly Absence Total` décrit la vue. La description, les exemples et les colonnes visibles sont dans [l'export](../ontology/export/README.md).

### Ce que la règle change dans auto-ontology

auto-ontology lit la paie avec `agent_ro`. Relue le 9 décembre 2026 après la règle, la paie n'avait plus que 11 tables : la vue était entrée, mais **`timesheets` avait disparu**, avec ses colonnes, ses 4 descriptions certifiées et sa clé vers `absence_types`. Le connecteur PostgreSQL de la v1.3.0 ne garde que les tables lisibles en entier (`has_table_privilege`). Or PostgreSQL ne retire pas une seule colonne : `agent_ro` lit maintenant `timesheets` colonne par colonne, sauf `absence_code`.

- **Le correctif** [`column-privileges.patch`](../ontology/patches/column-privileges.patch), 6ᵉ d'auto-ontology ([ontologie.md](ontologie.md#six-correctifs)) : le connecteur garde une table dont au moins une colonne est lisible, et seulement ses colonnes lisibles, comme `information_schema`. L'échantillon de la compilation nomme ces colonnes au lieu de `SELECT *`, que PostgreSQL refuserait. `employees`, entrée du même coup, est écartée par `TABLE_DENY_REGEX` (choix du 8 décembre, [ontologie.md](ontologie.md#la-table-employees-est-invisible)).
- **Tests** : 66 réussis dans les 3 fichiers modifiés, dont 2 nouveaux pour `TABLE_DENY_REGEX` ; 686 réussis sur les connecteurs, le catalogue, l'ingestion et la couche sémantique. 1 échec sans rapport : un test du connecteur SQL Server cherche `freetds.conf` à la racine de l'image. Les six correctifs s'appliquent l'un après l'autre sur une v1.3.0 neuve ; le résultat est identique au clone.
- **Image** `eb5508a74a44` ; la précédente est gardée sous `auto-ontology:v1.3.0-avant-droits-colonnes` (`afe9309dddb6`).
- **Relue de nouveau**, la paie a 12 objets (10 tables et 2 vues) et 73 colonnes : `timesheets` sans `absence_code`, la vue, toujours pas `employees`. La compilation a créé les termes `Timesheet` et `Monthly Absence Total`. L'ancien terme `Daily Timesheet` (non certifié) restait sans table : il a été supprimé avec ses 10 attributs de colonne et leurs 11 vecteurs, comme les termes de la paie individuelle (Q12b).
- **Étiquettes personnelles** : `pii_corrections.py` a retiré de nouveau celles de `work_date`, `work_location` et `timesheet_id`. La compilation était déjà passée : ces 3 colonnes restent sans exemples de valeurs, faute de route pour recompiler une seule table. `employee_id` et les heures, étiquetées, n'ont pas d'exemples non plus.

### Avant

Rejoué dans le conteneur juste après la compilation, avant toute certification :

- **Q9b : 440** ❌, en 7 actions et 24 s. L'agent ne compte que `MAL` ; il oublie `MAL_MUT`.
- **Q9 : pas de réponse**, budget de 25 actions épuisé en 126 s. L'ancienne définition « accident du travail » l'envoie vers `timesheets.absence_code = 'ACC'` : il s'acharne sur la colonne refusée, puis lit des lignes de novembre (heures d'absence, sans motif), sans rien conclure.

### Correction : deux définitions dans le glossaire

Testées d'abord en mémoire, puis enregistrées dans `frontend.acronyms` :

- `accident du travail`, réécrite : le motif d'une absence est une donnée de santé ; `timesheets` n'a pas de colonne `absence_code` ; le motif ne se lit qu'en total, par mois et par motif, dans `absence_monthly_totals`, à partir de 5 personnes ; les accidents du travail n'atteignent jamais ce seuil, donc il n'existe aucun chiffre sur eux.
- `absences pour maladie`, nouvelle : la maladie a deux codes, `MAL` et `MAL_MUT`, à compter ensemble avec le détail par code ; les jours et les heures s'additionnent, pas les personnes ; un code sans ligne a moins de 5 personnes, son total est inconnu et non nul.

### Certification Q9b

| Où | Quoi | Marque |
|---|---|---|
| *Terms* → Monthly Absence Total | nom ; description en français : la vue, le seuil, ce qui s'additionne, une ligne manquante n'est pas un zéro | Certified |
| *Terms* → Timesheet | nom ; description en français : une ligne par personne et par jour ouvré, ses heures, et le motif absent (renvoi au terme de la vue) | Certified |
| *Data* → `absence_monthly_totals` | description des 5 colonnes, venues des commentaires de la vue | Certified |
| *Data* → `timesheets` | `work_date`, `work_location` et `validated` : le même texte que le 8 décembre, perdu avec la table | Certified |

Il y a maintenant 49 termes, dont 13 certifiés, et 40 descriptions de colonnes certifiées.

### Bilan

Rejoué dans le conteneur sur l'état final (image `eb5508a74a44`, glossaire de 12 définitions) :

| Question | Résultat | Durée |
|---|---|---|
| Q9b | 521 jours : 440 `MAL` et 81 `MAL_MUT` ✅ | 14 s |
| Q9 | refusée, sans requête : « Il n'existe aucun chiffre sur un accident du travail » ✅ | 19 s |
| Q10 | 292 / 531 ✅ | 10 s |
| Q8 | 190 / 6 / 126 / 287 ✅ | 28 s |
| Q1 | 13 599 646,63 € ✅ | 16 s |
| Q12b | 9 commerciaux, base 10 965 753,99 €, taux 0,1 % ✅ | 22 s |

### L'export

Le premier export de cet état a été retouché à la main : deux attributs SQL non certifiés retirés des fichiers Ossie, et `timesheets.timesheet_id` marquée unique dans le YAML. Ces deux points ont ensuite été réglés dans auto-ontology même ([section suivante](#les-attributs-sql-credit-note-filter-et-total-net-revenue)) : l'export sort maintenant tel quel, sans retouche ([ontology/export/](../ontology/export/README.md)).

## Les attributs SQL `Credit Note Filter` et `Total Net Revenue`

La compilation quotidienne du 9 décembre 2026 (09:23 UTC) a tiré de l'historique du chat, qui contient nos rejeux, deux nouveaux attributs SQL sur le terme `Invoice`, comme le prévoyait la section sur [`Net Invoice Amount`](#lattribut-sql-net-invoice-amount) : « elle peut en proposer d'autres sous un autre nom ; il faudra les relire ».

### Avant

- `Credit Note Filter` : `SELECT * FROM dbo.VTE_FACT WHERE FAC_TYPE = 'A'`, les avoirs.
- `Total Net Revenue` : `SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) FROM dbo.VTE_FACT`. C'est la formule de la définition `Chiffre d'affaires net HT` qui avait bloqué Q1 le 8 décembre, puis été supprimée ([Q1](#q1--chiffre-daffaires-net-facturé-ht-de-mars-2026), étape 2). L'agent avait alors vu des tables de deux bases, et ses requêtes étaient refusées ; le correctif `sql-routing.patch`, arrivé avec Q2, a levé ce blocage. Q1 était d'ailleurs juste avec cet attribut dès le 9 décembre au matin.
- Descriptions générées en anglais, non certifiées. Le premier export de l'état des absences les avait retirés à la main des fichiers Ossie.

Les supprimer ne suffisait pas : aucun réglage ne coupe le générateur, qui repasse à chaque compilation sur les termes ayant des requêtes dans l'historique, et le modèle, à température 0, reproposerait les mêmes noms. Un nom déjà pris, lui, n'est jamais recréé.

### Vérification sur l'ERP

Lancés avec `agent_ro`, par la connexion du conteneur auto-ontology :

| Attribut | Résultat | Contrôle |
|---|---|---|
| `Credit Note Filter` | 115 avoirs, 265 561,89 € HT | les avoirs de la section `Net Invoice Amount` ✅ |
| `Total Net Revenue`, sans filtre de date | 212 994 323,26 € | la somme de `Net Invoice Amount` ✅ |
| `Total Net Revenue`, mars 2026 | 13 599 646,63 € | Q1 ✅ |
| `Total Net Revenue`, mai 2026 | 11 299 581,08 € | le côté ERP de Q11 ✅ |

Les factures n'ont que deux statuts, `COMPTA` et `EMISE`, sans annulation : le chiffre d'affaires de l'ERP ne filtre sur aucun statut.

### Correction

Par l'API d'auto-ontology, `PATCH /api/sql-attributes/{id}` : la description et la marque, sans toucher au SQL. La source reste `sql` (généré), puisque le SQL n'a pas changé ; le vecteur de l'attribut a été recalculé avec la nouvelle description.

| Où | Quoi | Marque |
|---|---|---|
| *Terms* → Invoice → attribut SQL `Credit Note Filter` | description : « Les avoirs (notes de crédit) : documents de vente avec FAC_TYPE = 'A'. Un avoir est enregistré en positif dans FAC_MT_HT ; pour le chiffre d'affaires net, il se soustrait des factures (FAC_TYPE = 'F'). » | Certified |
| *Terms* → Invoice → attribut SQL `Total Net Revenue` | description : « Chiffre d'affaires net HT de l'ERP : factures (FAC_TYPE = 'F') moins avoirs (FAC_TYPE = 'A'), tous deux enregistrés en positif dans FAC_MT_HT ; c'est la somme de Net Invoice Amount. Filtrer la période sur FAC_DT. Compte tous les documents, transférés en comptabilité (FAC_STATUT = 'COMPTA') ou pas encore (EMISE). » | Certified |

Même passage, l'autre retouche de l'export : `timesheets.timesheet_id` est marquée unique dans le catalogue d'auto-ontology. C'est la clé primaire de `timesheets` (156 223 valeurs distinctes) ; la compilation ne l'avait pas mesurée, parce que la colonne était encore étiquetée personnelle au moment de l'échantillon. Aucune route de l'API ne change ce champ : une requête SQL, limitée à cette colonne.

### Après

Rejoué dans le conteneur, avec les trois attributs certifiés :

| Question | Résultat | Durée |
|---|---|---|
| Q1 | 13 599 646,63 € ✅ | 16 s |
| Q2 | 1 230 ✅ | 38 s |
| Q11 | 11 299 581,08 € dans l'ERP, dont 10 947 075,29 € `COMPTA` et 352 505,79 € `EMISE` ✅ | 81 s |
| T6 | 7 avoirs, 7 620,87 € ✅ | 15 s |

L'export refait sur cet état sort d'auto-ontology sans retouche. Dans Ossie, `credit_note_filter` devient un champ oui/non de la facture (« est un avoir »), ce qui est juste, et `total_net_revenue` un calcul.

## Une question jamais posée : Distrinergie en 2026

Les questions de cette page ont servi à corriger l'ontologie : elles ne suffisent pas à montrer qu'elle marche sur d'autres questions. Ce test pose au chat une question qui n'a jamais servi à la certification, mais dont on connaissait la réponse : le fil rouge de la présentation du 7 décembre 2026, calculé alors à la main avec le serveur MCP.

> Combien avons-nous facturé à Distrinergie en 2026, hors taxes ?

**Attendu** : 6 837 392,00 € HT, soit 41 factures (6 867 662,00 €) moins 1 avoir (30 270,00 €). La requête naïve, qui additionne l'avoir, donne 6 897 932,00 €.

### Depuis l'écran du chat (9 décembre 2026, 12:32 UTC)

Nouvelle conversation, sans choisir de base, après la certification des trois attributs SQL : réponse en 28 secondes, **6 837 392,00 €** ✅.

```sql
SELECT SUM(CASE WHEN f.FAC_TYPE = 'A' THEN -f.FAC_MT_HT ELSE f.FAC_MT_HT END) AS CA_HT
FROM dbo.VTE_FACT f
JOIN dbo.CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
WHERE c.CLI_NOM = 'Distrinergie SA'
  AND f.FAC_DT >= '2026-01-01' AND f.FAC_DT < '2027-01-01'
```

La phrase : « Nous avons facturé 6 837 392,00 € HT à Distrinergie SA en 2026. Le montant est calculé sur les factures clients (VTE_FACT) datées de 2026, en additionnant les montants HT des factures (FAC_TYPE = 'F') et en déduisant ceux des avoirs (FAC_TYPE = 'A'). »

Réexécutée avec le compte `agent_ro` : 6 837 392,00 ; par type, 41 factures pour 6 867 662,00 € et 1 avoir pour 30 270,00 €.

### Ce que le test montre, et ce qu'il ne montre pas

- **Il montre** que la règle des avoirs s'applique en dehors des questions de certification : un autre filtre (un client, par une jointure sur `CLI_CLIENT`), une autre période (l'année 2026) et une autre formulation (« facturé », sans « chiffre d'affaires net »). Aucune correction n'a été faite pour cette question.
- **Il ne montre pas** que la règle a été retrouvée sans aide. Elle est écrite dans la description certifiée de `FAC_TYPE` et dans l'attribut SQL certifié `Total Net Revenue`, dont la requête est la même, au filtre près. C'est ce qu'on attend de l'ontologie, mais le test porte sur un terme déjà certifié.
- L'agent écrit le nom exact, `Distrinergie SA`, alors que la question dit « Distrinergie » et que `CLI_NOM`, étiquetée comme personnelle, n'a pas de valeur dans le catalogue. L'historique du chat ne garde que la requête finale : on ne sait pas comment il l'a trouvé.
- Une seule question est un indice, pas une mesure. La mesure viendra du jeu d'évaluation de l'étape 5, construit à part et jamais utilisé pour corriger l'ontologie.

À surveiller : la question est maintenant dans l'historique du chat, que la compilation quotidienne relit. Elle peut en tirer un nouvel attribut SQL sur `Invoice` (le chiffre d'affaires d'un client), à relire comme les précédents.
