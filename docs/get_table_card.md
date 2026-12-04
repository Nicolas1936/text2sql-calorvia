# L'outil `get_table_card`

`get_table_card` renvoie la fiche d'une table. L'agent la lit avant d'écrire une requête : elle lui donne le nom exact des colonnes, leur type, leur sens quand la base le décrit, et trois lignes d'exemple. Le code est la fonction `get_table_card` de [server.py](../src/calorvia_t2sql/mcp_server/server.py). Les autres outils sont résumés dans le [README](../README.md#serveur-mcp-en-cours).

## Ce que renvoie l'outil

L'appel est `get_table_card(source, table)`, où `source` vaut `erp`, `compta` ou `paie`. La casse du nom de la table n'a pas d'importance : `stk_etat` trouve `STK_ETAT`.

| Champ | Contenu |
|---|---|
| `source`, `schema`, `table` | La table, avec son nom exact dans la base. |
| `description` | Le commentaire de la table (`COMMENT ON TABLE`), ou `null`. |
| `columns` | Pour chaque colonne : `name`, `type`, `nullable` et `description` (`COMMENT ON COLUMN`, ou `null`). |
| `sample_rows` | 3 lignes d'exemple, dans l'ordre de `columns`. |

## Le fonctionnement, étape par étape

1. **Retrouver la table.** `_find_table` compare le nom demandé, en minuscules, à ceux que renvoie `list_tables`. Elle renvoie le schéma et le nom exact. Si la table est inconnue, le message d'erreur conseille d'appeler `list_tables` : l'agent peut se corriger.
2. **Lire les colonnes, avec une requête par dialecte.**
   - **PostgreSQL** (compta, paie) : la requête lit `information_schema.columns`. Les commentaires viennent de `col_description` et `obj_description`. Ces deux fonctions attendent l'identifiant interne (oid) de la table, que `format('%I.%I', schéma, table)::regclass` calcule.
   - **SQL Server** (ERP) : la requête lit `information_schema.columns` et renvoie `NULL` en 4ᵉ colonne, car l'ERP n'a aucun commentaire. Les deux requêtes renvoient la même forme de résultat, donc la suite du code est commune.
3. **Exécuter avec des paramètres liés.** Le schéma et le nom passent par `:schema` et `:name`, jamais par concaténation : pas d'injection SQL possible. La requête du commentaire de table écrit `CAST(:schema AS text)` pour deux raisons :
   - PostgreSQL ne devine pas le type d'un paramètre passé à `format` ;
   - SQLAlchemy ne reconnaît pas `:schema::text` comme un paramètre.
4. **Prendre 3 lignes d'exemple.** La requête liste les colonnes une à une. `quote` ne les met entre délimiteurs que si c'est nécessaire (`[STK_ETAT]` en SQL Server). La requête passe par `execute_sql`, donc par la validation sqlglot ([détail](validate_sql.md)), la transaction en lecture seule et le timeout. Pour l'ERP, sqlglot traduit `LIMIT 3` en `TOP 3`.
5. **Renvoyer la fiche.** `_jsonable` convertit les montants en texte exact (`"97.000"`) et les dates au format ISO.

### Pourquoi jamais `SELECT *`

Le compte `agent_ro` ne peut pas lire toutes les colonnes de `paie.employees` (voir l'exemple 3). PostgreSQL ne montre dans `information_schema.columns` que les colonnes que le compte peut lire. La liste construite à l'étape 4 ne contient donc que celles-là.

Un `SELECT *` demanderait aussi les colonnes interdites, et PostgreSQL refuserait toute la requête :

```
execute_sql('paie', 'SELECT * FROM employees LIMIT 3')
→ Database error: permission denied for table employees
```

## Trois exemples

Ces résultats ont été obtenus le 3 décembre 2026, avec le compte `agent_ro`.

### Exemple 1 : `get_table_card("compta", "Journal")`

Branche PostgreSQL, avec des commentaires sur la table et sur chaque colonne. `Journal` est retrouvé sous son nom exact, `public.journal`.

```json
{
  "source": "compta", "schema": "public", "table": "journal",
  "description": "Journaux comptables",
  "columns": [
    {"name": "code_journal", "type": "character varying", "nullable": false, "description": "Code du journal"},
    {"name": "libelle",      "type": "character varying", "nullable": true,  "description": "Libellé"},
    {"name": "type_journal", "type": "character varying", "nullable": true,  "description": "VENTES, ACHATS, FINANCIER, DIVERS, PAIE ou OUVERTURE"}
  ],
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

### Exemple 2 : `get_table_card("erp", "stk_etat")`

Branche SQL Server : la base n'a aucun commentaire.

```json
{
  "source": "erp", "schema": "dbo", "table": "STK_ETAT", "description": null,
  "columns": [
    {"name": "ART_ID",          "type": "int",       "nullable": false, "description": null},
    {"name": "SIT_ID",          "type": "int",       "nullable": false, "description": null},
    {"name": "STK_QTE",         "type": "decimal",   "nullable": true,  "description": null},
    {"name": "STK_SEUIL_MIN",   "type": "decimal",   "nullable": true,  "description": null},
    {"name": "STK_DT_DERN_MVT", "type": "datetime2", "nullable": true,  "description": null}
  ],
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

- Sans description, l'agent doit deviner que `SIT_ID` est le site et que `ART_ID` renvoie à `ART_ARTICLE`. Pourtant, la base déclare ces liens : la clé primaire est `(ART_ID, SIT_ID)`, et des clés étrangères pointent vers `ART_ARTICLE` et `SOC_SITE`. La fiche ne les montre pas encore.
- La table a une ligne par article et par site : 102 lignes, 57 articles, 3 sites. Le stock total d'un article est donc la somme de `STK_QTE` sur tous ses sites.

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
  "columns": [
    {"name": "employee_id", "type": "character varying", "nullable": false, "description": null},
    {"name": "last_name",   "type": "character varying", "nullable": true,  "description": null},
    "... 10 autres colonnes, toutes sans description ..."
  ],
  "sample_rows": "... 3 lignes : matricule, nom, prénom, date de naissance, ville, e-mail ..."
}
```

Les lignes d'exemple ne sont pas reproduites ici. Ce sont des données personnelles, fictives, mais à traiter comme réelles.

- Le script de la paie ne contient aucun `COMMENT ON COLUMN`, contre 103 pour la compta. Seule la table est décrite.
- Les noms de famille ne sont pas écrits de façon homogène : 96 sur 648 sont entièrement en majuscules. Une égalité stricte sur un nom peut donc ne rien trouver.

## Ce que montrent les trois exemples

| | `compta.journal` | `erp.STK_ETAT` | `paie.employees` |
|---|---|---|---|
| Commentaire de la table | oui | non | oui |
| Commentaires des colonnes | oui | non | non |
| Colonnes masquées par les droits | aucune | aucune | 3 sur 15 |
| Requête d'exemple réécrite | non | oui (`[...]`, `TOP 3`) | non |

## Ce qui reste à faire

L'[énoncé](../projet_text2sql_enonce.md#les-outils) demande aussi, dans la fiche :

- **les clés primaires et étrangères.** Les trois bases les déclarent : 41 clés étrangères dans le script de l'ERP, 23 dans celui de la compta, 16 dans celui de la paie. Pour l'ERP, sans commentaires, ce sont les seules indications sur les jointures ;
- **le nombre de lignes** ;
- **les valeurs distinctes des colonnes de codes**, par exemple `AC_STATUT` ou `FAC_TYPE` ;
- **les termes de l'ontologie liés à la table**, à ajouter après l'étape 3.

Deux décisions restent ouvertes :

- **Les données personnelles.** Les exemples de `employees` envoient au LLM le nom, la date de naissance et l'e-mail de 3 personnes. Le LLM tourne en local, mais l'énoncé demande une règle (section « Les données personnelles »). Une piste : pas de lignes d'exemple, ou des colonnes masquées, pour les tables de la paie.
- **La casse des valeurs.** Réglée par `find_values`, qui cherche sans tenir compte de la casse et renvoie l'orthographe exacte ([détail](find_values.md)).
