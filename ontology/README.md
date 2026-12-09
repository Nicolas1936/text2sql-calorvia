# ontology/

La configuration d'[auto-ontology](https://github.com/NVIDIA/auto-ontology) pour calorvia_t2sql. L'outil lui-même est cloné **à côté** du projet (`../23-auto-ontology` dans les exemples) : ce dossier garde seulement ce qu'on y change, pour pouvoir tout refaire sur un clone neuf. Les raisons des choix sont dans [docs/ontologie.md](../docs/ontologie.md).

| Fichier | À quoi il sert | Où il agit | Comment l'utiliser |
|---|---|---|---|
| [`patches/vector-size.patch`](patches/vector-size.patch) | Des vecteurs de 1 024 dimensions (bge-m3) au lieu de 2 048 | Le code du clone, avant de construire les images | `git -C ../23-auto-ontology apply "$PWD/ontology/patches/vector-size.patch"` |
| [`patches/empty-key-probe.patch`](patches/empty-key-probe.patch) | La correction de NVIDIA (PR #599) : une colonne de clé vide ne fait plus planter la compilation de sa table | Le code du clone, avant de construire les images | `git -C ../23-auto-ontology apply "$PWD/ontology/patches/empty-key-probe.patch"` |
| [`patches/sql-server-connector.patch`](patches/sql-server-connector.patch) | Le connecteur SQL Server proposé à NVIDIA (PR #512, pas encore fusionnée), adapté à la v1.3.0 : auto-ontology lit l'ERP directement | Le code du clone, après les deux correctifs précédents, avant de construire les images | `git -C ../23-auto-ontology apply "$PWD/ontology/patches/sql-server-connector.patch"` |
| [`patches/sql-routing.patch`](patches/sql-routing.patch) | La correction de NVIDIA (PR #634, sans sa partie BigQuery) : la base d'une requête de l'agent est celle des tables que la requête lit, et non de toutes les tables que la recherche a montrées ; plus notre retouche : une table seulement citée par la recherche ne bloque plus ce choix | Le code du clone, après les trois correctifs précédents, avant de construire les images | `git -C ../23-auto-ontology apply "$PWD/ontology/patches/sql-routing.patch"` |
| [`patches/refused-query-retry.patch`](patches/refused-query-retry.patch) | Notre correction de la boucle de l'agent : une requête refusée avant d'avoir tourné (table pas encore montrée par la recherche) n'est pas mémorisée comme faite, et peut être relancée une fois la table montrée ; elle reste comptée dans le budget | Le code du clone, après les quatre correctifs précédents, avant de construire les images | `git -C ../23-auto-ontology apply "$PWD/ontology/patches/refused-query-retry.patch"` |
| [`patches/column-privileges.patch`](patches/column-privileges.patch) | Respecte les droits `SELECT` accordés colonne par colonne dans PostgreSQL, et échantillonne seulement les colonnes visibles ; les tables refusées restent exclues | Le code du clone, après les cinq correctifs précédents, avant de construire les images | `git -C ../23-auto-ontology apply "$PWD/ontology/patches/column-privileges.patch"` |
| [`auto-ontology.env.template`](auto-ontology.env.template) | Le `.env` d'auto-ontology, sans les secrets : modèles locaux, sources, réglages | Copié dans le clone | `cp ontology/auto-ontology.env.template ../23-auto-ontology/.env`, puis remplir les `<...>` et `MOT_DE_PASSE` |
| [`auto-ontology.compose.yml`](auto-ontology.compose.yml) | Ajoute `host.docker.internal`, monte `freetds.conf`, exclut la table `employees` avec `TABLE_DENY_REGEX` et ne publie les ports que sur `127.0.0.1` | Ajouté au `docker-compose.yml` du clone | Voir ci-dessous |
| [`freetds.conf`](freetds.conf) | Connexion chiffrée à l'ERP sans vérifier son certificat auto-signé, que la configuration de la PR #512 refuse | Monté dans les conteneurs `auto-ontology` et `ingestion-service` | Rien à faire : `auto-ontology.compose.yml` le monte |
| [`pii_corrections.py`](pii_corrections.py) | Corrige les étiquettes de données personnelles posées par la détection, avant la compilation | Dans le conteneur `auto-ontology` : le script s'y relance tout seul | `python ontology/pii_corrections.py` montre ce qu'il ferait, `--apply` l'applique |
| [`import_comments.py`](import_comments.py) | Recopie les commentaires des bases dans les descriptions vides du catalogue, avant la compilation | Dans le conteneur `auto-ontology` : le script s'y relance tout seul | `python ontology/import_comments.py` montre ce qu'il ferait, `--apply` l'applique |
| [`export/`](export/README.md) | L'ontologie certifiée, exportée le 9 décembre 2026 et relue : formats Ossie et auto-ontology, glossaire | Rien : c'est un résultat, pas une configuration | Lire sa note ; la refaire avec les commandes qu'elle donne |

## Lancer auto-ontology

Depuis la racine de calorvia_t2sql, avec les modèles démarrés (`docker compose --profile models up -d --wait t2sql-llm`) :

```bash
AO="docker compose --project-directory ../23-auto-ontology -f ../23-auto-ontology/docker-compose.yml -f ontology/auto-ontology.compose.yml"
$AO build      # la première fois, et après chaque changement du clone
$AO up -d
$AO ps -a
```

`--project-directory` fait lire à compose le `.env` du clone, pas celui de calorvia_t2sql. L'interface web est sur http://localhost:3000.
