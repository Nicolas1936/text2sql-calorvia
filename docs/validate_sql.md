# L'outil `validate_sql`

`validate_sql` vérifie une requête **sans l'exécuter**. L'agent l'appelle avant `execute_sql` : si la requête est refusée, le message lui dit pourquoi, et souvent comment corriger. Le code est la fonction `validate_sql` de [server.py](../src/calorvia_t2sql/mcp_server/server.py), qui appelle `validate` de [validation.py](../src/calorvia_t2sql/mcp_server/validation.py). Les autres outils sont résumés dans le [README](../README.md#le-serveur-mcp).

## Ce que renvoie l'outil

L'appel est `validate_sql(source, sql, question=None)`, où `source` vaut `erp`, `compta` ou `paie`, et `question` la question de l'utilisateur, notée dans le [journal](journal.md). La requête s'écrit dans le dialecte de la source : `tsql` pour l'ERP, `postgres` pour la compta et la paie (voir `list_sources`).

| Résultat | Contenu |
|---|---|
| `{"valid": true, "sql": ...}` | La requête est acceptée. `sql` est la requête **telle qu'elle sera exécutée** : réécrite par sqlglot, avec sa limite de lignes. |
| `{"valid": false, "error": ...}` | La requête est refusée. `error` donne la raison, en anglais, pour que le modèle corrige. |

Un refus est un **résultat normal**, pas une erreur : le modèle le lit comme n'importe quelle réponse d'outil. Seule une source inconnue lève une erreur, comme pour les autres outils.

## Le fonctionnement, étape par étape

1. **Contrôler la source** et prendre son dialecte, comme `execute_sql`.
2. **Lire le schéma de la source.** `_schema` lit `information_schema.columns` et range le résultat en `{schéma: {table: {colonne: type}}}`. Grâce à `@cache`, la base n'est interrogée qu'une fois par source et par démarrage du serveur. Comme dans les autres outils, `information_schema` ne montre que les colonnes lisibles par `agent_ro`.
3. **Analyser la requête avec sqlglot**, dans le dialecte de la source. Une erreur de syntaxe est refusée.
4. **Une seule instruction, et un `SELECT`.** Le contrôle est une liste blanche : tout ce qui n'est pas un `SELECT` est refusé (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `EXEC`...), sans avoir à les énumérer. `SELECT ... INTO`, qui crée une table en SQL Server, est refusé aussi.
5. **Les tables existent.** `_check_tables` compare chaque table citée, en minuscules, aux tables du schéma. Les tables temporaires d'un `WITH` sont sautées. Pour une table inconnue, `get_close_matches` (module `difflib` de Python) propose jusqu'à 3 noms proches par l'orthographe.
6. **Les colonnes existent.** `_check_columns` appelle `qualify` de sqlglot, qui rattache chaque colonne à sa table, en suivant les alias, les `WITH` et les sous-requêtes. Une colonne qu'il ne peut rattacher à aucune table est refusée. `qualify` réécrit l'arbre : il travaille sur une copie, on ne garde que son verdict.
7. **Poser la limite de lignes.** Une limite absente est ajoutée ; une limite au-dessus de 500 est ramenée à 500. sqlglot écrit `TOP` pour l'ERP et `LIMIT` pour PostgreSQL.
8. **Renvoyer la requête réécrite par sqlglot**, et non l'original : ce qui sera exécuté est exactement ce qui a été validé.

Les étapes 5 et 6 sont dans cet ordre parce que `qualify` ne vérifie pas que les tables existent. La validation s'arrête à la première erreur : une requête avec une mauvaise table et une mauvaise colonne demande deux corrections.

| Source | Tables | Colonnes dans le schéma | Lecture du schéma (une fois) |
|---|---|---|---|
| ERP | 23 | 211 | 0,02 s |
| compta | 14 | 103 | 0,03 s |
| paie | 14 | 100 | 0,03 s |

Une validation prend ensuite environ 2 ms, sans toucher la base.

### `validate_sql` et `execute_sql`

`execute_sql` appelle la même fonction `validate`, avec le même schéma. Il **revalide toujours** : l'agent peut sauter `validate_sql`, ou changer sa requête entre les deux appels.

| | `validate_sql` | `execute_sql` |
|---|---|---|
| Vérifie la requête | oui | oui, toujours |
| Touche les données | non | oui, en lecture seule |
| Requête refusée | renvoie `{"valid": false, "error": ...}` | lève une erreur, avec le même message |
| Limite de lignes | 500 | 501 lues en base (pour détecter la troncature), 500 comptées dans `row_count` et le journal, 50 renvoyées au modèle (`rows_returned`, `MAX_ROWS_MODEL`) |

`validate_sql` sert donc à corriger une requête sans toucher la base, avec un résultat simple à lire, et à voir la requête réécrite.

## Trois exemples

Ces résultats ont été obtenus le 4 décembre 2026, avec le compte `agent_ro`.

### Exemple 1 : le parcours complet sur l'ERP

Question : « Combien a-t-on facturé à Distrinergie depuis le 1er janvier 2026 ? » L'agent a déjà appelé `find_values("erp", "distrinergie")`, qui donne `CLI_CLIENT.CLI_NOM = 'Distrinergie SA'`. Il écrit une première requête, avec deux noms inventés :

```sql
SELECT SUM(f.FAC_MONTANT_HT)
FROM VTE_FACTURE f JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
WHERE c.CLI_NOM = 'Distrinergie SA'
```

```
1er essai → {"valid": false, "error": "Unknown table 'VTE_FACTURE'. Did you mean: VTE_FACT, VTE_FACT_LIG, VTE_CDE? Use list_tables to see the tables."}
2e essai  → {"valid": false, "error": "Unknown column: fac_montant_ht. Tables in the query: CLI_CLIENT, VTE_FACT. Use get_table_card to see their columns."}
```

Après `get_table_card("erp", "VTE_FACT")`, l'agent trouve `FAC_MT_HT` et `FAC_DT` :

```sql
SELECT f.FAC_TYPE, COUNT(*) AS nb, SUM(f.FAC_MT_HT) AS total_ht
FROM VTE_FACT f JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID
WHERE c.CLI_NOM = 'Distrinergie SA' AND f.FAC_DT >= '2026-01-01'
GROUP BY f.FAC_TYPE
```

```
3e essai → {"valid": true, "sql": "SELECT TOP 500 f.FAC_TYPE, COUNT(*) AS nb, SUM(f.FAC_MT_HT) AS total_ht FROM VTE_FACT AS f JOIN CLI_CLIENT AS c ON ..."}
```

`execute_sql` renvoie alors `[["A", 1, "30270.00"], ["F", 41, "6867662.00"]]` : 41 factures et 1 avoir.

- Le nom de colonne est en minuscules dans le message : sqlglot normalise les noms, car SQL Server ne distingue pas leur casse.
- **Valide ne veut pas dire juste.** L'avoir (`FAC_TYPE = 'A'`) a un montant positif : un `SUM(FAC_MT_HT)` sans `GROUP BY` l'ajouterait au lieu de le retirer. Le chiffre net est 6 867 662 − 30 270 = 6 837 392 € HT. Ce sens métier viendra de l'ontologie (étape 3).
- Avec `'Distrinergie'` au lieu de `'Distrinergie SA'`, la requête est valide et renvoie 0 facture, sans erreur. La validation vérifie les noms, pas les valeurs : c'est le rôle de `find_values`.

### Exemple 2 : la compta (PostgreSQL)

```
validate_sql("compta", "SELECT code_journal, COUNT(*) FROM ecritures GROUP BY code_journal")
→ {"valid": false, "error": "Unknown table 'ecritures'. Did you mean: ecriture, ligne_ecriture? Use list_tables to see the tables."}

validate_sql("compta", "SELECT numero_compte, SUM(montant) FROM ligne_ecriture GROUP BY numero_compte")
→ {"valid": false, "error": "Column 'montant' could not be resolved. Line: 1, Col: 33. Tables in the query: ligne_ecriture. Use get_table_card to see their columns."}

validate_sql("compta", "SELECT numero_compte, SUM(debit) - SUM(credit) AS solde FROM ligne_ecriture GROUP BY numero_compte")
→ {"valid": true, "sql": "SELECT numero_compte, SUM(debit) - SUM(credit) AS solde FROM ligne_ecriture GROUP BY numero_compte LIMIT 500"}
```

- Un pluriel suffit à proposer le bon nom.
- Il n'y a pas de colonne `montant` : une ligne d'écriture a un `debit` et un `credit`. Le message de colonne n'a pas le même format qu'à l'exemple 1 : sqlglot en a deux, selon que la colonne est préfixée par un alias ou non. Les deux donnent le nom de la colonne et les tables de la requête.

### Exemple 3 : la paie et les colonnes interdites

```
validate_sql("paie", "SELECT last_name, iban FROM employees")
→ {"valid": false, "error": "Column 'iban' could not be resolved. Line: 1, Col: 22. Tables in the query: employees. Use get_table_card to see their columns."}

validate_sql("paie", "SELECT * FROM employees")
→ {"valid": true, "sql": "SELECT * FROM employees LIMIT 500"}

execute_sql("paie", "SELECT * FROM employees")
→ Database error: permission denied for table employees
```

- `iban` existe dans la table, mais `agent_ro` ne peut pas la lire : elle n'est pas dans le schéma, et la validation la refuse comme inconnue, avant d'interroger la base. L'agent ne sait même pas qu'elle existe.
- `SELECT *` passe la validation : `*` n'est pas une colonne, il n'y a rien à vérifier. La base refuse ensuite la requête, parce que `*` comprend les 3 colonnes interdites. Les droits de `agent_ro` restent la vraie protection.

## Ce que montrent les trois exemples

| | ERP | compta | paie |
|---|---|---|---|
| Table inconnue, avec suggestion | oui (`VTE_FACTURE`) | oui (`ecritures`) | |
| Colonne inconnue | oui (`FAC_MONTANT_HT`) | oui (`montant`) | oui (`iban`, interdite) |
| Requête valide mais réponse fausse | oui (avoir positif, valeur mal écrite) | | |
| Validée puis refusée par la base | | | oui (`SELECT *`) |

## Les tests

[tests/test_validation.py](../tests/test_validation.py) teste `validate` sans base, avec un petit schéma écrit dans le test (`VTE_FACT`, `VTE_FACT_LIG`, `CLI_CLIENT`) :

- 8 requêtes à accepter : casse différente, nom de schéma (`dbo.VTE_FACT`), jointure avec alias, `GROUP BY` avec alias, `WITH`, `SELECT *`, `SELECT 1` ;
- une table inconnue, avec la suggestion `VTE_FACT` ;
- une colonne inconnue, avec et sans alias ;
- une colonne qui existe, mais dans une autre table.

Avec les 23 autres tests (`SELECT` seul, limite de lignes, erreur de syntaxe...), `test_validation.py` compte 35 tests. La lecture seule, quand la validation est contournée, est testée à part : [lecture_seule.md](lecture_seule.md). Avec le vrai schéma, les 16 requêtes de référence des 12 questions ([explore/questions.py](../explore/questions.py)) sont toutes acceptées.

## Limites et pistes

- **Les suggestions ne portent que sur les tables.** Pour une colonne inconnue, le message renvoie à `get_table_card`. Piste : appliquer `get_close_matches` aux colonnes des tables de la requête.
- **Les suggestions comparent l'orthographe, pas le sens.** `factures` ne propose rien : les lettres sont trop loin de `VTE_FACT`. Le lien entre un mot et une table viendra de l'ontologie.
- **`SELECT *` n'est pas vérifié** (exemple 3). Pistes : refuser `SELECT *`, ou le remplacer par la liste des colonnes lisibles.
- **`UNION` est refusé.** Choix strict de départ : un `UNION` n'est pas un `exp.Select` pour sqlglot. À revoir si l'agent en a besoin.
- **Le schéma est gardé en mémoire** jusqu'au redémarrage du serveur. Les bases ne changent pas pendant le projet ; si elles changeaient, il faudrait redémarrer le serveur.
- **La validation vérifie les noms, pas le sens** : ni les valeurs (`'Distrinergie'`), ni les règles métier (avoir positif).
- **Chaque validation est journalisée**, un refus avec le statut `refused` ([journal.md](journal.md)).
