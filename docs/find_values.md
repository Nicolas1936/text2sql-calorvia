# L'outil `find_values`

`find_values` cherche un texte dans les colonnes d'une source : un nom de client, de fournisseur, un numéro de facture, un lot. L'agent l'appelle avant d'écrire un `WHERE` sur un nom : il apprend dans quelle table et quelle colonne se trouve la valeur, et son orthographe exacte. Le code est la fonction `find_values` de [server.py](../src/calorvia_t2sql/mcp_server/server.py). Les autres outils sont résumés dans le [README](../README.md#serveur-mcp-en-cours).

## Ce que renvoie l'outil

L'appel est `find_values(source, value, table=None, question=None)` : `question` est facultatif et recopie la question d'origine dans le journal.

Chaque appel est journalisé dans la base de l'application. La valeur recherchée et la table éventuelle sont conservées dans `tool_input` ; elles peuvent contenir des données personnelles. Voir [le journal](journal.md#les-données-personnelles).

- `source` vaut `erp`, `compta` ou `paie`. La recherche porte sur **une seule source** ;
- `value` est le texte cherché, d'au moins 3 caractères. La casse n'a pas d'importance ;
- `table`, optionnel, limite la recherche à une table. La casse de son nom n'a pas d'importance non plus.

Le résultat est une liste, une entrée par colonne où le texte apparaît :

| Champ | Contenu |
|---|---|
| `table` | Le nom exact de la table. |
| `column` | Le nom exact de la colonne. |
| `values` | Jusqu'à 5 valeurs distinctes de la colonne qui contiennent le texte, avec leur orthographe exacte. |

Une liste vide veut dire que le texte n'apparaît nulle part.

## Le fonctionnement, étape par étape

1. **Contrôler l'entrée.** La source doit exister. Les espaces autour de la valeur sont retirés. Une valeur de moins de 3 caractères est refusée : « a » trouverait presque toutes les colonnes.
2. **Choisir les tables.** Avec `table`, `_find_table` vérifie que la table existe et renvoie son nom exact. Sans `table`, ce sont toutes les tables de `list_tables`.
3. **Préparer le motif.** La valeur est mise en minuscules, puis `%` et `_` sont échappés : ce sont des jokers de `LIKE`, et `x_y` trouverait sinon aussi `xAy`. Le motif `%valeur%` cherche le texte n'importe où dans la colonne. Il passe par le paramètre lié `:pattern`, jamais par concaténation.
4. **Lire le catalogue.** Une seule connexion sert à toute la recherche. `_protect` met la transaction PostgreSQL en lecture seule avec un délai de 30 s ; pour l'ERP, le délai est posé par le driver. La requête lit `information_schema.columns`, qui ne montre que les colonnes lisibles par `agent_ro`.
5. **Interroger chaque colonne texte.** Les colonnes d'un autre type (nombres, dates) sont sautées. Pour chaque colonne texte, une requête par dialecte :
   ```sql
   -- ERP (tsql)
   SELECT DISTINCT TOP 5 [CLI_NOM] FROM dbo.[CLI_CLIENT] WHERE LOWER([CLI_NOM]) LIKE :pattern ESCAPE '\'
   -- compta, paie (postgres)
   SELECT DISTINCT libelle FROM public.ecriture WHERE LOWER(libelle) LIKE :pattern ESCAPE '\' LIMIT 5
   ```
   Les noms de table et de colonne viennent du catalogue, et `quote` les met entre délimiteurs si nécessaire.
6. **Renvoyer les colonnes trouvées.** Une colonne sans résultat n'apparaît pas.

| Source | Colonnes texte parcourues | Durée sans `table` | Durée avec `table` |
|---|---|---|---|
| ERP | 78 sur 211 | 0,3 s | 0,04 s (`CLI_CLIENT`) |
| compta | 60 sur 103 | 0,2 s | |
| paie | 53 sur 100 | 0,2 s | |

### Pourquoi pas `execute_sql`

`execute_sql` reçoit un texte SQL complet, sans paramètre lié. Il faudrait y coller la valeur de l'agent, et une valeur comme `O'Neil'; DROP TABLE x --` deviendrait une injection. `find_values` exécute donc ses requêtes lui-même, avec les mêmes protections : `_protect`, délai du driver pour l'ERP, `rollback` à la sortie du `with`. Avec la valeur ci-dessus, l'outil renvoie simplement une liste vide.

| Ce qui vient de... | Traitement |
|---|---|
| l'agent : la valeur | paramètre lié `:pattern`, jamais dans le texte SQL |
| l'agent : le nom de table | comparé à la liste réelle des tables par `_find_table` |
| la base : noms de tables et de colonnes | dans le texte SQL, protégés par `quote` |

## Quatre exemples

Ces résultats ont été obtenus le 4 décembre 2026, avec le compte `agent_ro`.

### Exemple 1 : `find_values("erp", "kompra")`

```json
[{"table": "FRN_FOURNISSEUR", "column": "FRN_NOM", "values": ["Kompra GmbH", "KOMPRA GMBH (NE PAS UTILISER)"]}]
```

L'ERP contient **deux fiches fournisseur** Kompra. La seconde est un doublon marqué « NE PAS UTILISER ». Une requête avec `LIKE '%Kompra%'` sur le nom mélangerait les deux fiches.

### Exemple 2 : `find_values("erp", "FA26-00012")`

```json
[{"table": "VTE_FACT", "column": "FAC_NUM", "values": ["FA26-00012"]}]
```

Un numéro de facture est trouvé comme un nom : c'est du texte. Le `-` n'est pas un joker de `LIKE`, il n'a pas besoin d'être échappé.

### Exemple 3 : `find_values("compta", "distrinergie")`

```json
[
  {"table": "ecriture",           "column": "libelle",          "values": ["Avoir AV26-0009 Distrinergie SA", "Facture FA25-00001 Distrinergie SA", "... 3 autres ..."]},
  {"table": "ligne_ecriture",     "column": "libelle",          "values": ["Avoir AV26-0009 Distrinergie SA", "... 4 autres ..."]},
  {"table": "mouvement_bancaire", "column": "contrepartie_nom", "values": ["Distrinergie SA", "DISTRINERGIE SA"]},
  {"table": "tiers",              "column": "nom",              "values": ["Distrinergie SA"]}
]
```

- Dans `mouvement_bancaire`, le client est écrit de deux façons, 27 lignes chacune. `WHERE contrepartie_nom = 'Distrinergie SA'` ne trouve que la moitié des mouvements. Dans l'ERP, au contraire, le client n'a qu'une orthographe (`CLI_CLIENT.CLI_NOM`).
- Les libellés d'écriture contiennent le nom du client, mais ce n'est pas la bonne colonne pour filtrer : le client est dans `tiers`.
- Les libellés s'arrêtent à 5 valeurs. L'agent ne sait pas qu'il y en a d'autres.

### Exemple 4 : `find_values("paie", "claes")`

```json
[
  {"table": "employees", "column": "last_name",  "values": ["Claes", "CLAES"]},
  {"table": "employees", "column": "work_email", "values": "... 5 adresses e-mail ..."}
]
```

Les adresses ne sont pas reproduites ici : ce sont des données personnelles, fictives, mais à traiter comme réelles.

- Les noms de famille sont écrits de deux façons (voir aussi [get_table_card.md](get_table_card.md#exemple-3--get_table_cardpaie-employees)). Une égalité stricte sur `last_name` peut ne rien trouver.
- `find_values` renvoie des noms et des e-mails de la paie : la même question de données personnelles que pour `get_table_card`.

## Ce que montrent les quatre exemples

| | `erp` « kompra » | `erp` « FA26-00012 » | `compta` « distrinergie » | `paie` « claes » |
|---|---|---|---|---|
| Colonnes trouvées | 1 | 1 | 4 | 2 |
| Plusieurs orthographes ou fiches | oui (doublon) | non | oui (casse) | oui (casse) |
| Valeurs coupées à 5 | non | non | oui | oui |

## Limites et pistes

- **Les accents ne sont pas ignorés.** `helene` ne trouve pas le prénom `Hélène`. Pistes, non testées : l'extension `unaccent` de PostgreSQL, une collation insensible aux accents en SQL Server (`COLLATE Latin1_General_CI_AI`).
- **Pas d'indicateur de troncature.** Au-delà de 5 valeurs, l'agent ne sait pas qu'il en manque. Piste : lire 6 valeurs et renvoyer `truncated`, comme `execute_sql`.
- **Seules les colonnes texte sont parcourues.** Un identifiant numérique (`FAC_ID`) n'est pas trouvé. Les numéros de facture, de lot et les codes sont du texte, donc trouvés.
- **Une source à la fois.** Pour savoir si un client est aussi en compta, l'agent appelle l'outil sur chaque source.
- **Pas journalisé.** Le [journal](journal.md) ne garde que le SQL écrit par l'agent. Chercher un nom dans la paie mériterait pourtant une trace : à trancher avec la règle des données personnelles.
- **Les données personnelles.** Décision ouverte, commune avec `get_table_card` : exclure la paie, ou certaines colonnes, de la recherche.
