# L'outil `get_table_card`

`get_table_card` renvoie la fiche d'une table. L'agent la lit avant d'écrire une requête : elle lui donne le nom exact des colonnes, leur type, leur sens (la description de l'ontologie certifiée, sinon le commentaire de la base), les clés qui servent aux jointures, le nombre de lignes, les valeurs possibles des colonnes de codes, trois lignes d'exemple, et les termes de l'ontologie qui représentent la table. Le code est la fonction `get_table_card` de [server.py](../src/calorvia_t2sql/mcp_server/server.py). Les autres outils sont résumés dans le [README](../README.md#le-serveur-mcp).

## Ce que renvoie l'outil

L'appel est `get_table_card(source, table)`, où `source` vaut `erp`, `compta` ou `paie`. La casse du nom de la table n'a pas d'importance : `stk_etat` trouve `STK_ETAT`.

| Champ | Contenu |
|---|---|
| `source`, `schema`, `table` | La table, avec son nom exact dans la base. |
| `description` | Le commentaire de la table (`COMMENT ON TABLE`), ou `null`. |
| `row_count` | Le nombre de lignes de la table. |
| `columns` | Pour chaque colonne : `name`, `type`, `nullable` et `description` : celle de l'ontologie certifiée, sinon le commentaire de la base (`COMMENT ON COLUMN`), sinon `null`. |
| `primary_key` | Les colonnes de la clé primaire, dans l'ordre de la clé. |
| `foreign_keys` | Pour chaque colonne d'une clé étrangère : `column` et `references`, la colonne visée (`table.colonne`). |
| `code_values` | Pour chaque colonne de codes : ses valeurs, triées ([la règle](#les-colonnes-de-codes)). |
| `sample_rows` | 3 lignes d'exemple, dans l'ordre de `columns`. |
| `terms` | Les termes de l'ontologie qui représentent la table : `name` et `description` ([détail](#lontologie-dans-la-fiche)). |
| `sql_attributes` | Les attributs SQL de ces termes : `name`, `description` et `sql`, la formule. |

## Le fonctionnement, étape par étape

1. **Retrouver la table.** `_find_table` compare le nom demandé, en minuscules, à ceux que renvoie `list_tables`. Elle renvoie le schéma et le nom exact. Si la table est inconnue, le message d'erreur conseille d'appeler `list_tables` : l'agent peut se corriger.
2. **Lire les colonnes, avec une requête par dialecte.**
   - **PostgreSQL** (compta, paie) : la requête lit `information_schema.columns`. Les commentaires viennent de `col_description` et `obj_description`. Ces deux fonctions attendent l'identifiant interne (oid) de la table, que `format('%I.%I', schéma, table)::regclass` calcule.
   - **SQL Server** (ERP) : la requête lit `information_schema.columns` et renvoie `NULL` en 4ᵉ colonne, car l'ERP n'a aucun commentaire. Les deux requêtes renvoient la même forme de résultat, donc la suite du code est commune.
3. **Exécuter avec des paramètres liés.** Le schéma et le nom passent par `:schema` et `:name`, jamais par concaténation : pas d'injection SQL possible. La requête du commentaire de table écrit `CAST(:schema AS text)` pour deux raisons :
   - PostgreSQL ne devine pas le type d'un paramètre passé à `format` ;
   - SQLAlchemy ne reconnaît pas `:schema::text` comme un paramètre.
4. **Lire les clés primaire et étrangères.** Une clé composée donne une ligne par colonne : `(ART_ID, SIT_ID)` pour `STK_ETAT`.
   - **PostgreSQL** : la requête lit le catalogue `pg_constraint`, et non `information_schema`. PostgreSQL n'y montre une contrainte qu'à un compte qui a sur la table un droit autre que `SELECT` : `agent_ro` y voyait 0 clé ([détail](../explore/notes.md#pièges-découverts-pour-get_table_card-7-décembre-2026)). `conkey` et `confkey` sont des tableaux de numéros de colonnes, celles de la table et celles qu'elles visent. `unnest(c.conkey, c.confkey)` les déplie côte à côte, et `array_position` garde l'ordre de la clé primaire.
   - **SQL Server** : la clé primaire vient d'`INFORMATION_SCHEMA` (`TABLE_CONSTRAINTS` et `KEY_COLUMN_USAGE`). Les clés étrangères viennent de `sys.foreign_key_columns` : l'`INFORMATION_SCHEMA` de SQL Server n'a pas `POSITION_IN_UNIQUE_CONSTRAINT`, la colonne qui associe une colonne à la colonne visée.
5. **Prendre le nombre de lignes.** `_row_counts` compte toutes les tables d'une source (`COUNT(*)`) au premier appel de `list_tables`, puis garde le résultat (`@cache`). `_find_table` appelle `list_tables` : la fiche ne fait donc aucune requête de plus. Les bases ne changent pas pendant le projet ; sinon, il faut redémarrer le serveur.
6. **Lire les valeurs des colonnes de codes**, avec `_code_values` (voir [plus bas](#les-colonnes-de-codes)).
7. **Prendre 3 lignes d'exemple.** La requête liste les colonnes une à une. `quote` ne les met entre délimiteurs que si c'est nécessaire (`[STK_ETAT]` en SQL Server). La requête passe par `execute_sql`, donc par la validation sqlglot ([détail](validate_sql.md)), la transaction en lecture seule et le timeout. Pour l'ERP, sqlglot traduit `LIMIT 3` en `TOP 3`.
8. **Ajouter l'ontologie certifiée.** `ontology.table_ontology` donne la description des colonnes, les termes de la table et leurs attributs SQL ([détail](#lontologie-dans-la-fiche)).
9. **Renvoyer la fiche.** `_jsonable` convertit les montants en texte exact (`"97.000"`) et les dates au format ISO.

### Pourquoi jamais `SELECT *`

Le compte `agent_ro` ne peut pas lire toutes les colonnes de `paie.employees` (voir l'exemple 3). PostgreSQL ne montre dans `information_schema.columns` que les colonnes que le compte peut lire. La liste construite à l'étape 7 ne contient donc que celles-là.

Un `SELECT *` demanderait aussi les colonnes interdites, et PostgreSQL refuserait toute la requête :

```
execute_sql('paie', 'SELECT * FROM employees LIMIT 3')
→ Database error: permission denied for table employees
```

## Les colonnes de codes

Un statut, un type, un code de journal : l'agent doit écrire `WHERE FAC_STATUT = 'EMISE'`, et non `'émise'` ou `'Emise'`. `code_values` lui donne les valeurs exactes. Une **colonne de codes** remplit trois conditions :

1. c'est une colonne texte ;
2. elle a au plus 20 valeurs différentes (`CODE_MAX_VALUES`) ;
3. chaque valeur sert en moyenne au moins deux fois : `2 × valeurs ≤ lignes`.

La 3ᵉ condition écarte les petites tables où chaque ligne a sa propre valeur : les 13 noms et 12 e-mails de `VDR_VENDEUR`, les adresses des 4 lignes de `work_sites`. Sans elle, la fiche recopierait ces tables entières.

`_code_values` compte d'abord les valeurs différentes de toutes les colonnes texte, en une seule requête (`COUNT(DISTINCT ...)`). Elle fait ensuite un `SELECT DISTINCT` par colonne retenue. Les deux requêtes passent par `_execute`, donc par la validation et la lecture seule. `NULL` ne compte pas comme une valeur : `COUNT(DISTINCT)` l'ignore, et la liste aussi. Le résultat est gardé (`@cache`) : de 15 à 310 ms par table au premier appel (`ligne_ecriture`, 69 803 lignes, est la plus lente), rien ensuite.

La règle retient 34 colonnes dans l'ERP, 24 en compta et 20 en paie. Par exemple, `get_table_card("erp", "VTE_FACT")` renvoie :

```json
"code_values": {
  "FAC_TYPE":   ["A", "F"],
  "FAC_MOTIF":  ["AVARIE", "ERR_PRIX", "GESTE_COM", "REGUL_TARIF", "RETOUR"],
  "FAC_STATUT": ["COMPTA", "EMISE"]
}
```

Deux effets de la règle :

- **Des colonnes de commentaires passent**, parce qu'elles sont presque toujours vides : `ACH_FACT.AF_COMMENT` (4 textes, dont « Facture en double ? Vérification en cours »), `LOG_EXPED.EXP_INCIDENT` (4 incidents). Ce ne sont pas des codes, mais ils aident l'agent : on les garde.
- **Une table de référence n'a pas de colonne de codes.** `journal` a 6 lignes et 6 codes : chaque valeur ne sert qu'une fois. L'agent les trouve dans la table qui s'en sert (`ecriture.code_journal`), ou dans les 6 lignes de `journal`.

## L'ontologie dans la fiche

Depuis le 9 décembre 2026, la fiche ajoute ce que l'ontologie certifiée dit de la table. Le code est dans [ontology.py](../src/calorvia_t2sql/mcp_server/ontology.py). Il lit l'export d'auto-ontology, [auto-ontology-model.yaml](../ontology/export/auto-ontology-model.yaml) (réglage `ONTOLOGY_FILE`), une seule fois par démarrage du serveur, en 0,04 s. auto-ontology n'a pas besoin de tourner, et l'ontologie lue est celle du commit.

| Ajout | Règle | Pourquoi |
|---|---|---|
| La description des colonnes | Celle de l'export d'abord, sinon le commentaire de la base. | L'ERP n'a aucun commentaire : 230 colonnes étaient sans description. 106 descriptions sont identiques, car auto-ontology a importé les commentaires de la compta et de la paie. Les 7 qui diffèrent sont meilleures dans l'export : « Période » devient « Période comptable au format AAAA-MM », « Compte » devient « Numéro du compte du plan comptable (plan_comptable.numero_compte) ». |
| `terms` | Les termes dont `represents` contient la table. Toutes les tables en ont au moins un. | Les définitions certifiées, comme celle d'`Invoice` : un avoir est enregistré en positif. |
| `sql_attributes` | Les attributs SQL de ces termes, avec leur formule. | Les formules métier certifiées, comme `Total Net Revenue`. |
| ~~Les attributs de colonne~~ | Non retenus. | Des paraphrases en anglais des colonnes : 1 677 caractères de plus pour `VTE_FACT`. |

Ce que cela coûte, en caractères de la fiche :

| Table | Avant | Après |
|---|---|---|
| `erp.VTE_FACT` | 1 984 | 4 771 (1 terme, 3 attributs SQL) |
| `compta.ligne_ecriture` | 2 347 | 2 622 (1 terme) |
| `paie.contracts` | 1 882 | 2 936 (1 terme) |

Pour `VTE_FACT`, voici ce que la fiche gagne (descriptions abrégées) :

```json
"columns": [
  {"name": "FAC_TYPE", "type": "nvarchar", "nullable": true,
   "description": "F = facture, A = avoir. Un avoir a un montant POSITIF : CA net = SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END)."}
],
"terms": [
  {"name": "Invoice",
   "description": "Une facture ou un avoir client (VTE = vente, FACT = facture) : FAC_TYPE = 'F' pour une facture, 'A' pour un avoir (note de crédit). Un avoir a des montants positifs, comme une facture : chiffre d'affaires net = factures moins avoirs. [...]"}
],
"sql_attributes": [
  {"name": "Net Invoice Amount", "description": "[...]", "sql": "SELECT CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END FROM dbo.VTE_FACT"},
  {"name": "Credit Note Filter", "description": "[...]", "sql": "SELECT * FROM dbo.VTE_FACT WHERE FAC_TYPE = 'A'"},
  {"name": "Total Net Revenue", "description": "[...]", "sql": "SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) FROM dbo.VTE_FACT"}
]
```

Au premier essai de l'agent, la question « et pour avril ? » a repris mot pour mot la formule de `Total Net Revenue` ([détail](agent.md#les-premiers-essais)).

## Trois exemples

Ces résultats ont été obtenus le 3 décembre 2026 avec le compte `agent_ro`, puis complétés le 7 décembre (nombre de lignes, clés, colonnes de codes). Ils datent d'avant l'ontologie : depuis le 9 décembre, les colonnes ont la description de l'export, et la fiche se termine par `terms` et `sql_attributes` ([plus haut](#lontologie-dans-la-fiche)).

### Exemple 1 : `get_table_card("compta", "Journal")`

Branche PostgreSQL, avec des commentaires sur la table et sur chaque colonne. `Journal` est retrouvé sous son nom exact, `public.journal`.

```json
{
  "source": "compta", "schema": "public", "table": "journal",
  "description": "Journaux comptables", "row_count": 6,
  "columns": [
    {"name": "code_journal", "type": "character varying", "nullable": false, "description": "Code du journal"},
    {"name": "libelle",      "type": "character varying", "nullable": true,  "description": "Libellé"},
    {"name": "type_journal", "type": "character varying", "nullable": true,  "description": "VENTES, ACHATS, FINANCIER, DIVERS, PAIE ou OUVERTURE"}
  ],
  "primary_key": ["code_journal"], "foreign_keys": [], "code_values": {},
  "sample_rows": [
    ["AN",  "À-nouveaux (reprise des soldes au 01/01/2025)", "OUVERTURE"],
    ["VEN", "Ventes (import des factures de l'ERP)",         "VENTES"],
    ["ACH", "Achats et frais généraux",                      "ACHATS"]
  ]
}
```

- Le commentaire de `type_journal` donne les valeurs possibles. L'agent sait qu'il faut écrire `type_journal = 'VENTES'`.
- La requête d'exemple n'est pas modifiée :
  - `quote` n'ajoute rien à des noms en minuscules ;
  - `LIMIT 3` reste sous le plafond de lignes.
- `code_values` est vide : c'est une table de référence, 6 lignes pour 6 codes ([la règle](#les-colonnes-de-codes)).

### Exemple 2 : `get_table_card("erp", "stk_etat")`

Branche SQL Server : la base n'a aucun commentaire.

```json
{
  "source": "erp", "schema": "dbo", "table": "STK_ETAT", "description": null, "row_count": 102,
  "columns": [
    {"name": "ART_ID",          "type": "int",       "nullable": false, "description": null},
    {"name": "SIT_ID",          "type": "int",       "nullable": false, "description": null},
    {"name": "STK_QTE",         "type": "decimal",   "nullable": true,  "description": null},
    {"name": "STK_SEUIL_MIN",   "type": "decimal",   "nullable": true,  "description": null},
    {"name": "STK_DT_DERN_MVT", "type": "datetime2", "nullable": true,  "description": null}
  ],
  "primary_key": ["ART_ID", "SIT_ID"],
  "foreign_keys": [
    {"column": "ART_ID", "references": "ART_ARTICLE.ART_ID"},
    {"column": "SIT_ID", "references": "SOC_SITE.SIT_ID"}
  ],
  "code_values": {},
  "sample_rows": [
    [1, 2, "97.000", "23.000", "2026-05-29T18:00:00"],
    [1, 3, "0.000",  "0.000",  "2026-05-28T17:02:00"],
    [1, 5, "0.000",  "0.000",  "2026-05-26T17:41:00"]
  ]
}
```

La requête d'exemple est réécrite deux fois : `quote` ajoute les crochets, puis la validation traduit `LIMIT` en `TOP`.

```
construite : SELECT [ART_ID], [SIT_ID], [STK_QTE], [STK_SEUIL_MIN], [STK_DT_DERN_MVT] FROM dbo.[STK_ETAT] LIMIT 3
exécutée   : SELECT TOP 3 [ART_ID], [SIT_ID], [STK_QTE], [STK_SEUIL_MIN], [STK_DT_DERN_MVT] FROM dbo.[STK_ETAT]
```

- Sans description, ce sont les clés qui expliquent la table : `ART_ID` renvoie à `ART_ARTICLE`, `SIT_ID` à `SOC_SITE`, et la clé primaire `(ART_ID, SIT_ID)` dit qu'il y a une ligne par article et par site. Avant le 7 décembre, l'agent devait le deviner.
- `row_count` vaut 102 : 57 articles, 3 sites. Le stock total d'un article est donc la somme de `STK_QTE` sur tous ses sites.

### Exemple 3 : `get_table_card("paie", "employees")`

Branche PostgreSQL, avec des droits colonne par colonne.

La table a 15 colonnes ([03_paie_postgres.sql](../sql/03_paie_postgres.sql)). Le script retire à `agent_ro` le droit de lire la table, puis le lui rend pour 12 colonnes seulement :

```sql
REVOKE SELECT ON employees FROM agent_ro;
GRANT SELECT (employee_id, last_name, first_name, gender, birth_date, postal_code, city,
              work_email, hire_date, exit_date, exit_reason, manager_id) ON employees TO agent_ro;
```

La fiche ne contient que ces 12 colonnes. `national_number`, `iban` et `street_address` n'y apparaissent pas : l'agent ne sait même pas qu'elles existent.

```json
{
  "source": "paie", "schema": "public", "table": "employees",
  "description": "Travailleurs (données personnelles : numéro national, IBAN, adresse)",
  "row_count": 648,
  "columns": [
    {"name": "employee_id", "type": "character varying", "nullable": false, "description": null},
    {"name": "last_name",   "type": "character varying", "nullable": true,  "description": null},
    "... 10 autres colonnes, toutes sans description ..."
  ],
  "primary_key": ["employee_id"],
  "foreign_keys": [{"column": "manager_id", "references": "employees.employee_id"}],
  "code_values": {
    "gender": ["F", "M"],
    "exit_reason": ["Démission", "Fin de CDD", "Licenciement", "Pension"],
    "manager_id": ["M10230", "M10237", "... 18 matricules ..."]
  },
  "sample_rows": "... 3 lignes : matricule, nom, prénom, date de naissance, ville, e-mail ..."
}
```

Les lignes d'exemple ne sont pas reproduites ici. Ce sont des données personnelles, fictives, mais à traiter comme réelles.

- Le script de la paie ne contient aucun `COMMENT ON COLUMN`, contre 103 pour la compta. Seule la table est décrite.
- Les noms de famille ne sont pas écrits de façon homogène : 96 sur 648 sont entièrement en majuscules. Une égalité stricte sur un nom peut donc ne rien trouver.
- La clé étrangère vise la table elle-même : un manager est un travailleur. Pour avoir le nom d'un manager, l'agent joint `employees` à elle-même.
- `manager_id` passe la règle des codes : 18 managers pour 648 travailleurs. C'est un identifiant plutôt qu'un code, mais la liste est courte et ne contient aucun nom.
- `gender` et `exit_reason` donnent les valeurs possibles, sans dire à qui chacune correspond.

## Ce que montrent les trois exemples

| | `compta.journal` | `erp.STK_ETAT` | `paie.employees` |
|---|---|---|---|
| Commentaire de la table | oui | non | oui |
| Commentaires des colonnes | oui | non | non |
| Colonnes masquées par les droits | aucune | aucune | 3 sur 15 |
| Requête d'exemple réécrite | non | oui (`[...]`, `TOP 3`) | non |
| Clé primaire | 1 colonne | 2 colonnes | 1 colonne |
| Clés étrangères | aucune | 2 | 1, vers elle-même |
| Colonnes de codes | aucune (table de référence) | aucune | 3 |

## Les tests

[tests/test_table_card.py](../tests/test_table_card.py) (17 tests) appelle `get_table_card` sur les vraies bases. Il a besoin des trois bases : la fixture `skip_if_down` ([tests/conftest.py](../tests/conftest.py)) saute les tests d'une base arrêtée.

| Test | Ce qu'il vérifie |
|---|---|
| `test_primary_key` (3) | Une clé simple (`ecriture`) et deux clés composées (`PAR_CODE`, `salary_scales`), dans l'ordre de la clé. Revenir à `information_schema` pour PostgreSQL donnerait `[]`. |
| `test_foreign_key` (3) | Une clé connue par source, dont `FAC_ID_ORIG` → `VTE_FACT.FAC_ID` : un avoir vise la facture qu'il corrige. |
| `test_row_count` (3) | La fiche donne le même nombre qu'un `COUNT(*)`. Le test ne dépend pas des données. |
| `test_code_values` | `FAC_TYPE` et `FAC_STATUT` sont retenus ; `FAC_NUM`, un numéro par facture, ne l'est pas. |
| `test_one_value_per_row_is_not_a_code` (2) | `VDR_VENDEUR` et `work_sites` n'ont aucune colonne de codes. |
| `test_table_name_ignores_case` | `vte_fact` trouve `VTE_FACT`. |
| `test_unknown_table` | Une table inconnue donne le message `Unknown table`, en `ToolError` pour que l'agent le lise. |
| `test_erp_columns_get_ontology_descriptions` | Une colonne de l'ERP, sans commentaire en base, reçoit la description certifiée de l'export (`FAC_TYPE`). |
| `test_card_has_ontology_terms` | La fiche de `VTE_FACT` a le terme `Invoice` et l'attribut SQL `Total Net Revenue`. |
| `test_table_missing_from_ontology` | Une table absente de l'export n'a ni description, ni terme, ni attribut SQL. Sans base. |

```bash
uv run pytest tests/test_table_card.py -v --tb=short
```

## Ce qui reste à faire

**Les descriptions de l'export ne sont pas toutes certifiées.** 40 colonnes le sont ; les autres ont été écrites en anglais par le LLM d'auto-ontology, à la compilation. L'évaluation dira si l'une d'elles trompe l'agent.

Les termes de l'ontologie, que l'[énoncé](../projet_text2sql_enonce.md#les-outils) demande dans la fiche, y sont depuis le 9 décembre 2026 ([plus haut](#lontologie-dans-la-fiche)).

Une décision reste ouverte : **les données personnelles.** Les exemples de `employees` envoient au LLM le nom, la date de naissance et l'e-mail de 3 personnes. Le LLM tourne en local, mais l'énoncé demande une règle (section « Les données personnelles »). Une piste : pas de lignes d'exemple, ou des colonnes masquées, pour les tables de la paie. Les `code_values` posent moins de problèmes : une liste comme `["F", "M"]` ne dit pas à qui chaque valeur correspond.

La casse des valeurs est réglée : `code_values` donne l'orthographe exacte des codes, et `find_values` cherche les autres valeurs sans tenir compte de la casse ([détail](find_values.md)).
