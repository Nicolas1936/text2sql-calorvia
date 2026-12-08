# L'ontologie

L'[énoncé](../projet_text2sql_enonce.md) demande une ontologie des trois sources : le vocabulaire métier (chiffre d'affaires, client, effectif, EBITDA...) et la manière de le calculer dans chaque base (tables, colonnes, filtres, jointures). On la construit avec [NVIDIA auto-ontology](https://github.com/NVIDIA/auto-ontology), version 1.3.0, branché sur les [modèles locaux](modeles.md) du projet.

Cette page décrit l'installation, la configuration, le démarrage, la première lecture des sources et la compilation de compta et de paie. L'ERP, la certification et l'export viendront au fil de l'[étape 3](feuille_de_route.md).

## Installer auto-ontology

auto-ontology est un projet à part, avec son propre dépôt git, ses conteneurs et ses dépendances. On le clone **à côté** de calorvia_t2sql, pas dedans : sinon git y verrait un dépôt dans le dépôt, et pytest ramasserait ses tests. Les exemples de cette page utilisent `../23-auto-ontology`.

```bash
git clone --branch v1.3.0 --depth 1 https://github.com/NVIDIA/auto-ontology.git ../23-auto-ontology
```

### Deux correctifs

La v1.3.0 a besoin de deux corrections, gardées dans [`ontology/patches/`](../ontology/patches/) :

- [`vector-size.patch`](../ontology/patches/vector-size.patch) : **des vecteurs de 1 024 dimensions.** auto-ontology range ses vecteurs dans des colonnes de 2 048 dimensions, la taille du modèle d'embeddings de NVIDIA. bge-m3 en produit 1 024 : PostgreSQL refuserait de les enregistrer. Le correctif lit la taille dans la variable `AUTO_ONTOLOGY_VECTOR_SIZE` (2 048 si elle est absente). NVIDIA prépare la même variable, sous le même nom, dans la [PR #711](https://github.com/NVIDIA/auto-ontology/pull/711) : quand une version l'inclura, il suffira de ne plus appliquer ce correctif, et le `.env` restera valable.
- [`empty-key-probe.patch`](../ontology/patches/empty-key-probe.patch) : **une colonne de clé entièrement vide.** Pour chaque colonne qui ressemble à une clé, la compilation lit ses valeurs distinctes. Si la colonne n'a aucune valeur, comme `budget.code_centre` dans compta, la requête ne renvoie aucune ligne, le code plante (`IndexError`) et toute la table est abandonnée. C'est la correction de NVIDIA, reprise telle quelle : la [PR #599](https://github.com/NVIDIA/auto-ontology/pull/599), fusionnée le 23 novembre 2026 mais absente de la v1.3.0.

```bash
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/vector-size.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/vector-size.patch"
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/empty-key-probe.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/empty-key-probe.patch"
git -C ../23-auto-ontology diff --stat    # 2 files changed, 11 insertions(+)
```

`git -C` exécute git dans le clone, d'où le chemin complet des correctifs (`$PWD/...`). `--check` vérifie qu'un correctif s'applique sans rien modifier. Les deux s'appliquent l'un après l'autre sur une v1.3.0 neuve (vérifié).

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
| `CONNECTION_STRINGS` | compta seule au départ, paie ensuite, avec `agent_ro` | Voir la section suivante. |
| `POSTGRES_PORT` | 5436 | La base interne d'auto-ontology. 5432 est pris par le PostgreSQL du cours, 5433 à 5435 par ce projet. |
| `PGADMIN_EMAIL`, `AUTO_ONTOLOGY_ADMIN_EMAIL` | `admin@example.com` | pgAdmin refuse les adresses en `.local`. |

## Les données personnelles : compta d'abord, paie ensuite

La règle du projet : personne ne voit de rémunération individuelle, seulement des totaux ([feuille de route](feuille_de_route.md), étape 2).

auto-ontology traite les sources en deux temps :

- **la lecture**, à chaque démarrage puis toutes les 24 heures : la structure des tables (noms, types, clés), et la détection des données personnelles si elle est allumée. Le LLM classe chaque colonne d'après son nom et son type, **sans voir ses valeurs**, et étiquette `PII` celles qui sont personnelles ;
- **la compilation**, qui écrit l'ontologie : elle lit jusqu'à 1 000 lignes par table et garde les 5 valeurs les plus fréquentes de chaque colonne, **sauf celles des colonnes `PII`**, retirées de la requête elle-même (`auto_ontology/semantic/visit_enter.py`).

Les étiquettes doivent donc être en place avant la compilation. Or la détection est coupée au départ, et elle s'allume dans l'interface web (*Settings*, onglet *PII Settings*), donc après le démarrage. D'où l'ordre :

1. démarrer avec compta seule ;
2. allumer la détection des données personnelles dans l'interface ;
3. ajouter paie (la ligne est prête en commentaire dans le modèle) et relancer : paie est classée dès sa première lecture ;
4. vérifier les étiquettes et les corriger (voir plus bas), puis seulement compiler.

Tout reste sur la machine : les modèles sont locaux, et la base d'auto-ontology aussi. L'export YAML sera relu avant d'être commité, pour vérifier qu'il ne contient ni nom ni salaire.

## Démarrer

Le `docker-compose.yml` d'auto-ontology suppose que les modèles sont hébergés en ligne. Le fichier [`ontology/auto-ontology.compose.yml`](../ontology/auto-ontology.compose.yml) le complète, sans toucher au clone : il déclare `host.docker.internal` dans les deux services qui appellent les modèles et lisent les sources (`auto-ontology` et `ingestion-service`). Sous Linux, Docker ne connaît pas ce nom tout seul. Depuis la racine de calorvia_t2sql, avec les modèles démarrés :

```bash
AO="docker compose --project-directory ../23-auto-ontology -f ../23-auto-ontology/docker-compose.yml -f ontology/auto-ontology.compose.yml"
$AO build
$AO up -d
$AO ps -a
```

- `-f` deux fois : compose fusionne les deux fichiers.
- `--project-directory` : compose lit le `.env` du clone. Sans cette option, il risquerait de lire celui de calorvia_t2sql, qui définit aussi `POSTGRES_USER` et `POSTGRES_PASSWORD`.
- `build` construit les images à partir du clone, correctifs compris : `auto-ontology:latest` (1,4 Go), partagée par le serveur, la lecture des sources et les migrations, et `auto-ontology-frontend:latest` (1 Go). NVIDIA ne publie pas d'images toutes prêtes.

Au démarrage, les deux migrations créent les tables puis s'arrêtent (`Exited (0)`), et les autres services doivent être `healthy`. Pour vérifier que les conteneurs joignent la machine :

```bash
docker exec auto-ontology python -c "import urllib.request; print('LLM :', urllib.request.urlopen('http://host.docker.internal:8000/v1/models', timeout=5).status)"
docker exec auto-ontology python -c "import socket; socket.create_connection(('host.docker.internal', 5433), 5); print('compta : joignable')"
```

L'interface web est sur http://localhost:3000, avec `admin@example.com` et le mot de passe `AUTO_ONTOLOGY_ADMIN_PASSWORD` du `.env` du clone.

## La première lecture

Mesurée le 8 décembre 2026 :

| | compta | paie |
|---|---|---|
| Tables, colonnes | 14, 103 | 13, 88 |
| Vecteurs (un par table et par colonne) | 117 | 101 |
| Durée avec la détection des données personnelles | 185 s | 129 s |
| Colonnes étiquetées `PII` par la détection | 29 | 44 |
| Valeurs copiées dans la base d'auto-ontology | 0 | 0 |

Sans la détection, compta se lit en 1,5 s : la détection fait un appel au LLM par colonne, 3 à la fois. Les vecteurs de 1 024 dimensions sont acceptés : le correctif fonctionne. La compilation, elle, ne démarre pas seule : elle s'allume dans *Settings → Semantic Compilation*.

### La table `employees` est invisible

paie a 14 tables, mais auto-ontology n'en voit que 13. Le script de restauration ne donne à `agent_ro` que 12 des 15 colonnes d'`employees` : le numéro national, l'IBAN et la rue (`national_number`, `iban`, `street_address`) sont exclus (`sql/03_paie_postgres.sql`). Or auto-ontology ne retient que les tables entièrement lisibles (`has_table_privilege`, dans `auto_ontology/connectors/postgres.py`).

C'est bien pour la vie privée, mais l'ontologie n'aura pas d'entité « salarié ».

**Choix retenu (8 décembre 2026) : laisser `employees` hors de l'ontologie.** Ce qu'il faut savoir d'un salarié est ailleurs :

- l'effectif se calcule sur `contracts` (contrats actifs, personnes distinctes, site par le département), sans `employees` ([explore/notes.md](../explore/notes.md), Q8) ;
- le lien entre l'ERP et la paie passe par `employee_id` (matricule ERP précédé de `M`), présent aussi dans `contracts`, `payslips` et `timesheets` ;
- `employees` apporte surtout des données personnelles : noms, date de naissance, ville. L'agent pourra toujours la lire par le serveur MCP, avec les colonnes accordées à `agent_ro`, par exemple pour retrouver une personne par son nom.

Si la certification montre qu'un terme en a besoin, on créera une vue sans données personnelles, lisible en entier par `agent_ro`.

## Corriger les étiquettes de données personnelles

La détection protège bien la paie individuelle : les montants des fiches de paie, `payslip_lines.amount`, `salary_history.monthly_gross` et `hourly_rate`, les heures de `timesheets` et tous les `employee_id` sont étiquetés. Mais elle se trompe dans les deux sens :

- **un oubli** : `payslip_lines.rate` et `quantity`, avec lesquels on recalcule le montant d'une ligne ;
- **des fausses alertes**, qui priveraient la compilation de valeurs utiles. Le pire : `numero_compte`, sans doute pris pour un compte bancaire, dans les 5 tables de compta où il apparaît. Or ce sont ces numéros qui montrent que les comptes 70 sont les ventes, ce dont dépendent le chiffre d'affaires et l'EBITDA. S'y ajoutent des identifiants techniques, des codes, les noms des départements et des sites, et les barèmes collectifs.

La règle suivie :

- **garder** l'étiquette sur ce qui identifie une personne ou un tiers (noms, IBAN, n° de TVA, `employee_id`, identifiants de connexion), et sur les montants et heures individuels ;
- **la retirer** des codes, des identifiants techniques de ligne, des comptes du plan comptable et des données qui décrivent l'entreprise. Les virements de salaires de compta sont groupés par lots : leurs montants ne révèlent pas de salaire individuel.

Le script [`ontology/pii_corrections.py`](../ontology/pii_corrections.py) applique cette règle colonne par colonne. Ses trois listes (ajouter, retirer, garder) donnent la raison de chaque groupe. Il passe par les fonctions d'auto-ontology (`attach_tag`, `detach_tag`), et se relance tout seul dans le conteneur, où elles se trouvent :

```bash
python ontology/pii_corrections.py            # montre ce qu'il ferait
python ontology/pii_corrections.py --apply    # l'applique
```

Résultat : 73 étiquettes avant, 29 après (7 dans compta, 22 dans paie). On corrige avant de compiler, parce qu'une table déjà compilée n'est pas relue (`auto_ontology/semantic/pii_values.py`) : sinon, il faudrait la recompiler. Les corrections tiennent : la lecture quotidienne ne refait pas la détection sur une colonne déjà traitée.

## Importer les commentaires des bases

auto-ontology ne lit pas les commentaires des bases (`COMMENT ON`) : rien dans son code ne les cherche, et son catalogue n'a aucune description après la lecture. Or compta commente ses 14 tables et ses 103 colonnes, avec des règles métier : `budget.version` est « Version du budget (V1, V2, FINAL : seule FINAL est approuvée) », `ecriture.statut` est « VALIDEE ou BROUILLARD (provisoire) ». paie commente ses 14 tables, mais aucune colonne.

La compilation garde une description existante et s'en sert dans ses requêtes au LLM : elle n'écrit que celles qui manquent (`store_column_descriptions`, dans `auto_ontology/dal/datasources.py`). La lecture quotidienne ne touche pas aux descriptions (`auto_ontology/catalog/diff.py`). Le script [`ontology/import_comments.py`](../ontology/import_comments.py) recopie donc les commentaires dans le catalogue, avant la compilation :

```bash
python ontology/import_comments.py            # montre ce qu'il ferait
python ontology/import_comments.py --apply    # l'applique
```

Il lit les commentaires avec le compte `agent_ro`, par les adresses `CONNECTION_STRINGS` du conteneur, et n'écrit que dans les descriptions vides, sans les marquer certifiées : ce sont les commentaires de la base, pas une relecture humaine. Résultat : 27 tables et 103 colonnes décrites. Le commentaire d'`employees` est ignoré, puisque la table n'est pas au catalogue.

Les vecteurs de la lecture ne contiennent que les noms et les types : les descriptions ne servent qu'à la compilation.

## La compilation

Elle s'allume dans l'interface (*Settings → Semantic Compilation*), en laissant allumée la lecture des valeurs distinctes (*Distinct Value Scanning*), qui donne toutes les valeurs des colonnes de codes. Elle compile alors toutes les bases, puis repasse toutes les 24 heures, mais seulement sur les tables qui n'ont pas encore de terme.

Mesurée le 8 décembre 2026 :

| | compta | paie |
|---|---|---|
| Termes (un par table) | 14 | 13 |
| Attributs (colonnes rattachées à un terme) | 80 | 77 |
| Liens entre tables repris des clés déclarées | 23 | 11 |
| Liens devinés par le LLM | 0 | 0 |
| Durée | 2 min 37 (la reconstruction) | 4 min 15 |

Le premier passage, sur les deux bases, a duré 7 min 20, et `budget` y a planté (voir le second correctif). Après le correctif, on a reconstruit la couche sémantique de compta seule : le service d'ingestion efface ses termes et ses vecteurs, puis la recompile, sans toucher au catalogue (étiquettes `PII` et descriptions comprises) :

```bash
curl -X POST "http://localhost:3002/semantic/reset?database_name=compta"
```

Une seconde demande pendant la reconstruction annule celle en cours et repart de zéro : n'en envoyer qu'une.

Ce que la compilation a donné :

- **Les commentaires importés servent.** Ils figurent en français dans le texte des attributs, à côté des valeurs : *« Budget Version of Term Budget Line. Version du budget (V1, V2, FINAL : seule FINAL est approuvée) Sample values: V1, V2, FINAL. »* Une question en français trouvera ces règles.
- **Les termes sont en anglais** (« Journal Entry Line », « Payslip », « Chart Of Accounts »…), comme les requêtes d'auto-ontology au LLM. La recherche n'en souffre pas, bge-m3 étant multilingue, mais à la certification il faudra ajouter les mots de Calorvia : avoir, effectif, chiffre d'affaires.
- **Les `employee_id` ne relient pas les tables de paie entre elles.** Leur clé étrangère pointe vers `employees`, absente du catalogue : ils sont restés de simples attributs de leurs 5 termes. L'ontologie ne dit donc pas que `timesheets.employee_id` rejoint `contracts.employee_id`, dont la question Q9 a besoin. À vérifier à la certification.
- **Les noms sont stables.** Les 14 termes de compta portent exactement les mêmes noms dans les deux compilations, grâce à la température 0 : on pourra comparer deux versions de l'ontologie.
- **Les données personnelles restent protégées.** Aucune des 29 colonnes `PII` n'a de valeur, ni dans le catalogue, ni dans le texte des vecteurs (vérifié dans la base d'auto-ontology). Pour deviner un lien, auto-ontology peut comparer les valeurs de deux colonnes d'identifiants (`auto_ontology/semantic/semantic_fk.py`) ; ici, aucun lien n'a été deviné.

## Les fichiers

| Fichier | Rôle |
|---|---|
| [`ontology/patches/vector-size.patch`](../ontology/patches/vector-size.patch) | Le correctif des 1 024 dimensions. |
| [`ontology/patches/empty-key-probe.patch`](../ontology/patches/empty-key-probe.patch) | Le correctif de NVIDIA pour une colonne de clé vide (PR #599). |
| [`ontology/auto-ontology.env.template`](../ontology/auto-ontology.env.template) | Le `.env` d'auto-ontology, sans les secrets. |
| [`ontology/auto-ontology.compose.yml`](../ontology/auto-ontology.compose.yml) | Le complément au compose du clone : `host.docker.internal`. |
| [`ontology/pii_corrections.py`](../ontology/pii_corrections.py) | Les corrections des étiquettes de données personnelles. |
| [`ontology/import_comments.py`](../ontology/import_comments.py) | L'import des commentaires des bases dans le catalogue. |
| [`ontology/README.md`](../ontology/README.md) | Ces fichiers, où chacun agit et comment l'utiliser. |
| [`docker-compose.yml`](../docker-compose.yml), service `t2sql-llm` | `--temp 0` et `--reasoning off`, pour les appels d'auto-ontology. |

## La suite

- [X] Démarrer auto-ontology, lire compta puis paie, corriger les étiquettes de données personnelles.
- [X] La table `employees` : laissée hors de l'ontologie (une vue si la certification en montre le besoin).
- [X] Importer les commentaires des bases, compiler compta et paie.
- [ ] L'ERP : auto-ontology n'a pas de connecteur SQL Server. Comparer au moins deux pistes (Trino, copie dans PostgreSQL, description en YAML).
- [ ] Certifier avec les [questions d'exemple](exemples_questions.md) et `explore/notes.md`, en gardant des exemples avant et après correction.
- [ ] Exporter le YAML, le relire, et écrire la note qui explique les choix.
