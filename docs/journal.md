
# Le journal des requêtes

Chaque appel à `validate_sql`, `execute_sql` ou `find_values` laisse une ligne dans la base de l'application : la question, les paramètres ou le SQL, la source, le statut, l'erreur, le nombre de résultats et la durée. C'est la couche « traçabilité » demandée par l'[énoncé](../projet_text2sql_enonce.md#la-lecture-seule-en-plusieurs-couches). Elle n'empêche rien : elle permet de vérifier après coup ce que l'agent a lu et ce qu'il a tenté.

| Fichier                                                  | Rôle                                                                                                                |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| [journal.py](../src/calorvia_t2sql/mcp_server/journal.py) | `logged` chronomètre un appel d'outil et note son statut ; `write` écrit la ligne sans jamais bloquer l'agent. |
| [db.py](../src/calorvia_t2sql/db.py)                      | La connexion à la base de l'application et l'insertion, sur le modèle de `calorvia_rag/db.py`.                   |
| [sql/schema.sql](../sql/schema.sql)                       | La table `query_log`.                                                                                              |
| [server.py](../src/calorvia_t2sql/mcp_server/server.py)   | `validate_sql`, `execute_sql` et `find_values` appellent `journal.logged`.                                                    |

## La base de l'application

- **Un PostgreSQL propre au projet** : le service `t2sql-postgres` du [docker-compose.yml](../docker-compose.yml) (conteneur `calorvia-t2sql`, base `calorvia_t2sql`). Le projet ne dépend pas du PostgreSQL du cours ni de celui de `calorvia_rag`.
- **Port 5435.** Le 5432 est pris par le PostgreSQL du cours et par celui de `calorvia_rag`. Les deux projets peuvent tourner en même temps, ce qui servira pour les assembler.
- **PostgreSQL 17 avec pgvector** (`pgvector/pgvector:pg17`), la même version que `calorvia_rag`. pgvector est prévu pour l'ontologie (auto-ontology stocke la sienne dans PostgreSQL avec pgvector) ou pour la mémoire de l'agent. [docker/t2sql/00_extensions.sql](../docker/t2sql/00_extensions.sql) l'active au premier démarrage.
- **Les mêmes noms de variables que `calorvia_rag`** dans le `.env` : `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_URL`.
- **La table est créée par le code**, au premier appel du journal : `db.init_db()` exécute `sql/schema.sql`, qui ne contient que des `CREATE TABLE IF NOT EXISTS`. Une table ajoutée plus tard (les expériences de l'étape 5) sera créée de la même façon.

```bash
docker compose up -d t2sql-postgres
docker exec -it calorvia-t2sql sh -c 'psql -U "$POSTGRES_USER" -d calorvia_t2sql'     # lire le journal
```

## Ce qui est noté

| Colonne                      | Contenu                                                                                        |
| ---------------------------- | ---------------------------------------------------------------------------------------------- |
| `logged_at`                | Date et heure de l'appel                                                                       |
| `tool`                     | `validate_sql`, `execute_sql` ou `find_values`                                                            |
| `source`                   | `erp`, `compta` ou `paie`, tel qu'envoyé par l'agent                                    |
| `question`                 | La question de l'utilisateur, si l'agent la transmet                                           |
| `sql`                      | La requête reçue de l'agent ; vide pour `find_values`                                                                  |
| `tool_input`               | Arguments JSON des outils sans requête SQL ; pour `find_values`, la valeur et la table recherchées |
| `validated_sql`            | La requête après validation, réécrite avec sa limite. `NULL` si elle est refusée        |
| `status`                   | `ok` ; `refused` (refus de la validation) ; `error` (erreur de la base, source inconnue) |
| `error`                    | La raison du refus, ou le message de la base                                                   |
| `row_count`, `truncated` | Les lignes renvoyées par `execute_sql`, ou les couples table/colonne trouvés par `find_values` ; `truncated` ne concerne que `execute_sql` |
| `duration_ms`              | Validation, exécution ou recherche, sans l'écriture du journal                                          |

Pour `find_values`, `sql` est vide et `tool_input` contient la valeur recherchée et la table facultative. `row_count` compte les couples table/colonne qui ont trouvé au moins une valeur ; `truncated` et `validated_sql` restent vides.

- **Les lignes du résultat ne sont pas copiées**, seulement leur nombre : aucun salaire n'arrive dans le journal.
- **`validate_sql`, `execute_sql` et `find_values` laissent une ligne.** `get_table_card` et `list_*` n'en laissent pas. Pour `find_values`, le journal conserve les arguments de recherche dans `tool_input`, pas les requêtes SQL internes ni les valeurs trouvées.
- **Pour l'agent, un refus de `validate_sql` est une réponse normale** (`{"valid": false}`). Le journal le note quand même `refused`.

## Le paramètre `question`

Le serveur MCP ne voit pas la question d'origine. `validate_sql`, `execute_sql` et `find_values` acceptent donc un paramètre facultatif, `question` : la question de l'utilisateur, recopiée telle quelle. Sans lui, la colonne reste vide. C'est l'agent (étape 4) qui devra le remplir.

## Une panne du journal ne bloque pas l'agent

Si la base du journal ne répond pas, la requête s'exécute quand même, et `write` écrit sur stderr : `Journal unavailable, query not logged: ...`.

- **Pourquoi.** Ce sont la validation, le compte `agent_ro` et la transaction en lecture seule qui empêchent d'écrire. Le journal sert au contrôle après coup : bloquer l'agent parce que sa base est arrêtée serait disproportionné ici.
- **Le prix.** Une requête peut passer sans laisser de trace. Dans un déploiement réel, on refuserait plutôt la requête.
- **Pourquoi stderr, et pas `print`.** Le serveur parle à l'agent par stdout (protocole MCP en stdio) : un `print` casserait ses messages.

## Les données personnelles

Le journal ne contient aucun résultat. Mais la question et le SQL peuvent contenir un nom (« le salaire de Dupont », `WHERE last_name = 'Dupont'`). Le journal est donc lui-même une donnée personnelle : il ne se publie pas.

## Un exemple

La démo [explore/demo_mcp.py](../explore/demo_mcp.py), lancée le 7 décembre 2026, laisse 5 lignes :

| id | tool         | source | status  | row_count | duration_ms | error ou validated_sql                                       |
| -- | ------------ | ------ | ------- | --------- | ----------- | ------------------------------------------------------------ |
| 39 | validate_sql | erp    | refused |           | 4.9         | `Unknown table 'VTE_FACTURE'. Did you mean: VTE_FACT, ...` |
| 40 | validate_sql | erp    | ok      |           | 4.3         | `SELECT TOP 500 f.FAC_TYPE, COUNT(*) AS nb, ...`           |
| 41 | execute_sql  | erp    | ok      | 2         | 9.4         | `SELECT TOP 501 f.FAC_TYPE, COUNT(*) AS nb, ...`           |
| 42 | validate_sql | erp    | refused |           | 0.3         | `Only a SELECT statement is allowed.`                      |
| 43 | validate_sql | paie   | refused |           | 38.5        | `Column 'iban' could not be resolved. ...`                 |

- **Dans ce rejeu historique**, `find_values`, première étape de la démo, ne laisse pas de ligne : l'outil n'était pas encore journalisé.
- **`TOP 501` à l'exécution** : `execute_sql` demande une ligne de plus que le plafond, pour savoir si le résultat est coupé.
- **38,5 ms pour la ligne 43** : premier appel sur la paie, le serveur lit son schéma une fois. **0,3 ms pour le `DELETE`** : il est refusé au premier contrôle.
- **La ligne 43 garde la trace d'une demande d'IBAN**, refusée parce que `agent_ro` ne voit pas cette colonne.

## Des requêtes utiles

```sql
-- Les tentatives refusées
SELECT logged_at, tool, source, question, sql, error FROM query_log WHERE status = 'refused' ORDER BY logged_at DESC;

-- Les requêtes les plus lentes
SELECT duration_ms, source, sql FROM query_log WHERE tool = 'execute_sql' ORDER BY duration_ms DESC LIMIT 10;
```

## Les tests

[tests/test_journal.py](../tests/test_journal.py) contient 5 tests.

| Test                                 | Ce qu'il vérifie                                                                                                          |
| ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------- |
| `test_journal_down_does_not_block` | Journal injoignable : `validate_sql` répond normalement, l'avertissement est écrit.                                    |
| `test_validated_query_is_logged`   | Validation acceptée : `sql`, `validated_sql` avec sa limite, statut `ok`.                                           |
| `test_refused_write_is_logged`     | Un `DELETE` laisse une ligne `refused`, par `validate_sql` (refus renvoyé) comme par `execute_sql` (refus levé). |
| `test_executed_query_is_logged`    | Exécution : `row_count`, `truncated`, statut `ok`. Besoin de la base compta.                                        |
| `test_database_error_is_logged`    | `SELECT 1 / 0` passe la validation mais échoue dans la base : statut `error`. Besoin de la base compta.               |

- **Les autres tests n'écrivent pas dans le journal.** La fixture `journal_off` de [tests/conftest.py](../tests/conftest.py) l'éteint pour chaque test. Sans elle, chaque lancement de `test_readonly.py` ajoutait 15 lignes.
- **`test_journal.py` le rallume** avec `journal_on`. Chaque test reçoit une question unique (un `uuid`), qui retrouve ses lignes puis les efface.
- **Une base arrêtée fait sauter les tests qui en ont besoin**, sans les faire échouer.

## Limites et pistes

- **`find_values` peut contenir une donnée personnelle.** La valeur recherchée est donc conservée dans le journal privé de l'application ; comme pour une question ou un `WHERE`, ne pas publier ces lignes.
- **Pas d'identifiant de conversation ni d'expérience.** À l'étape 5, une colonne `experiment_id`, comme dans les `answers` de `calorvia_rag`, donnera le taux de requêtes valides et d'erreurs par expérience.
- **La question vient de l'agent** : rien ne garantit qu'il la recopie fidèlement.
- **Le journal peut se taire** quand sa base est arrêtée (voir plus haut).
