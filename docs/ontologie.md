# L'ontologie

L'[énoncé](../projet_text2sql_enonce.md) demande une ontologie des trois sources : le vocabulaire métier (chiffre d'affaires, client, effectif, EBITDA...) et la manière de le calculer dans chaque base (tables, colonnes, filtres, jointures). On la construit avec [NVIDIA auto-ontology](https://github.com/NVIDIA/auto-ontology), version 1.3.0, branché sur les [modèles locaux](modeles.md) du projet.

Cette page décrit l'installation et la configuration. La compilation, la certification et l'export viendront au fil de l'[étape 3](feuille_de_route.md).

## Installer auto-ontology

auto-ontology est un projet à part, avec son propre dépôt git, ses conteneurs et ses dépendances. On le clone **à côté** de calorvia_t2sql, pas dedans : sinon git y verrait un dépôt dans le dépôt, et pytest ramasserait ses tests. Les exemples de cette page utilisent `../23-auto-ontology`.

```bash
git clone --branch v1.3.0 --depth 1 https://github.com/NVIDIA/auto-ontology.git ../23-auto-ontology
```

### Le correctif : des vecteurs de 1 024 dimensions

auto-ontology range ses vecteurs dans des colonnes de 2 048 dimensions, la taille du modèle d'embeddings de NVIDIA. bge-m3 en produit 1 024 : PostgreSQL refuserait de les enregistrer. Le correctif [`ontology/patches/vector-size.patch`](../ontology/patches/vector-size.patch) lit la taille dans la variable `AUTO_ONTOLOGY_VECTOR_SIZE` (2 048 si elle est absente) :

```bash
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/vector-size.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/vector-size.patch"
git -C ../23-auto-ontology diff --stat    # 1 file changed, 7 insertions(+)
```

`git -C` exécute git dans le clone, d'où le chemin complet du correctif (`$PWD/...`). `--check` vérifie qu'il s'applique sans rien modifier.

NVIDIA prépare la même variable, sous le même nom, dans la [PR #711](https://github.com/NVIDIA/auto-ontology/pull/711), qui n'est pas dans la v1.3.0. Quand une version l'inclura, il suffira de ne plus appliquer le correctif : le `.env` restera valable.

## Le configurer

Le modèle [`ontology/auto-ontology.env.template`](../ontology/auto-ontology.env.template) est le `.env.example` de NVIDIA, avec nos réglages et sans les secrets :

```bash
cp ontology/auto-ontology.env.template ../23-auto-ontology/.env
```

Puis, dans `../23-auto-ontology/.env` :

- les 3 mots de passe `<openssl rand -hex 16>` : lancer `openssl rand -hex 16` pour chacun. Ce format, uniquement des chiffres et les lettres a à f, ne casse jamais une adresse de connexion ;
- `AUTH_SECRET` : le résultat de `openssl rand -base64 32`. Cette clé signe les sessions de l'interface web ;
- `MOT_DE_PASSE` : la valeur d'`AGENT_RO_PASSWORD` du `.env` de calorvia_t2sql.

Le `.env` du clone est ignoré par son git : les secrets ne sont jamais commités.

### Les choix

| Réglage | Valeur | Pourquoi |
|---|---|---|
| `DEFAULT_MODELS_*`, `REASONING_*`, `NON_REASONING_*`, `EMBED_*`, `RERANK_*` | Les modèles locaux, **chaque champ rempli** | Un champ vide retombe sur les serveurs de NVIDIA (`auto_ontology/utils/model_config.py`), qui recevraient les noms et les valeurs des tables. |
| `…_ENDPOINT` | `http://host.docker.internal:8000/v1` (8001 pour les embeddings) | auto-ontology tourne dans des conteneurs. Pour un conteneur, `localhost` désigne le conteneur lui-même, et `host.docker.internal` désigne la machine. |
| `REASONING_MODEL`, `NON_REASONING_MODEL` | `openai/qwen3.8-27b` | Le préfixe `openai/` choisit le client OpenAI, qui parle le format de llama.cpp. D'après le code d'auto-ontology, c'est ce client qui gère la sortie structurée (`auto_ontology/utils/llm_invoke.py`). llama.cpp accepte ce nom. |
| `--temp 0` (dans le `docker-compose.yml` du projet) | 0 | Le client `openai/` n'envoie pas de température : c'est le serveur qui l'impose ([détail](modeles.md#la-température-est-fixée-à-0---temp-0)). |
| `RERANK_ENDPOINT` | `http://host.docker.internal:8002/v1/rerank` | Sans `/v1/rerank` à la fin, auto-ontology envoie le format de NVIDIA, que vLLM ne connaît pas ([détail](modeles.md#ladresse-du-reranker-doit-finir-par-v1rerank)). |
| `AUTO_ONTOLOGY_VECTOR_SIZE` | 1024 | La taille des vecteurs de bge-m3 (voir le correctif). |
| `LLM_MAX_INFLIGHT` | 3 | Le LLM traite 3 requêtes à la fois (`-np 3`). Au-delà, les appels attendent, et risquent de dépasser leur délai de 120 s. |
| `KUMO_RFM_API_KEY` | Absent | Avec une clé, la prédiction KumoRFM s'allume et envoie les tables à un service en ligne. L'énoncé l'interdit. |
| `CONNECTION_STRINGS` | compta seule, avec `agent_ro` | Voir la section suivante. |
| `POSTGRES_PORT` | 5436 | La base interne d'auto-ontology. 5432 est pris par le PostgreSQL du cours, 5433 à 5435 par ce projet. |
| `PGADMIN_EMAIL`, `AUTO_ONTOLOGY_ADMIN_EMAIL` | `admin@example.com` | pgAdmin refuse les adresses en `.local`. |

## Les données personnelles : compta d'abord, paie ensuite

La règle du projet : personne ne voit de rémunération individuelle, seulement des totaux ([feuille de route](feuille_de_route.md), étape 2).

Au démarrage, auto-ontology lit toutes les sources de `CONNECTION_STRINGS` : leur structure, mais aussi des valeurs de colonnes, qu'il copie dans sa propre base. Or sa détection des données personnelles est coupée au départ, et elle s'allume dans l'interface web (onglet *PII Settings*), donc après le démarrage. D'où l'ordre :

1. démarrer avec compta seule ;
2. allumer la détection des données personnelles dans l'interface ;
3. ajouter paie : la ligne est prête en commentaire dans le modèle, puis relancer la lecture des sources.

Tout reste sur la machine : les modèles sont locaux, et la base d'auto-ontology aussi. L'export YAML sera relu avant d'être commité, pour vérifier qu'il ne contient ni nom ni salaire.

## Les fichiers

| Fichier | Rôle |
|---|---|
| [`ontology/patches/vector-size.patch`](../ontology/patches/vector-size.patch) | Le correctif des 1 024 dimensions. |
| [`ontology/auto-ontology.env.template`](../ontology/auto-ontology.env.template) | Le `.env` d'auto-ontology, sans les secrets. |
| [`docker-compose.yml`](../docker-compose.yml), service `t2sql-llm` | `--temp 0` et `--reasoning off`, pour les appels d'auto-ontology. |

## La suite

- [ ] Démarrer auto-ontology : déclarer `host.docker.internal` (sous Linux, Docker ne le connaît pas seul), vérifier les noms de ses conteneurs (`postgres`, `pgadmin`) et ses ports (3000 à 3002, 5050, 5436).
- [ ] Compiler compta, puis paie.
- [ ] L'ERP : auto-ontology n'a pas de connecteur SQL Server. Comparer au moins deux pistes (Trino, copie dans PostgreSQL, description en YAML).
- [ ] Certifier avec les [questions d'exemple](exemples_questions.md) et `explore/notes.md`, en gardant des exemples avant et après correction.
- [ ] Exporter le YAML, le relire, et écrire la note qui explique les choix.
