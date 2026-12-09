# L'ontologie

L'[énoncé](../projet_text2sql_enonce.md) demande une ontologie des trois sources : le vocabulaire métier (chiffre d'affaires, client, effectif, EBITDA...) et la manière de le calculer dans chaque base (tables, colonnes, filtres, jointures). On la construit avec [NVIDIA auto-ontology](https://github.com/NVIDIA/auto-ontology), version 1.3.0, branché sur les [modèles locaux](modeles.md) du projet.

Cette page décrit l'installation, la configuration, le démarrage, la première lecture des sources, la compilation de compta et de paie, puis l'arrivée de l'ERP. La certification et l'export viendront au fil de l'[étape 3](feuille_de_route.md).

## Installer auto-ontology

auto-ontology est un projet à part, avec son propre dépôt git, ses conteneurs et ses dépendances. On le clone **à côté** de calorvia_t2sql, pas dedans : sinon git y verrait un dépôt dans le dépôt, et pytest ramasserait ses tests. Les exemples de cette page utilisent `../23-auto-ontology`.

```bash
git clone --branch v1.3.0 --depth 1 https://github.com/NVIDIA/auto-ontology.git ../23-auto-ontology
```

### Six correctifs

La v1.3.0 a besoin de six corrections, gardées dans [`ontology/patches/`](../ontology/patches/) :

- [`vector-size.patch`](../ontology/patches/vector-size.patch) : **des vecteurs de 1 024 dimensions.** auto-ontology range ses vecteurs dans des colonnes de 2 048 dimensions, la taille du modèle d'embeddings de NVIDIA. bge-m3 en produit 1 024 : PostgreSQL refuserait de les enregistrer. Le correctif lit la taille dans la variable `AUTO_ONTOLOGY_VECTOR_SIZE` (2 048 si elle est absente). NVIDIA prépare la même variable, sous le même nom, dans la [PR #711](https://github.com/NVIDIA/auto-ontology/pull/711) : quand une version l'inclura, il suffira de ne plus appliquer ce correctif, et le `.env` restera valable.
- [`empty-key-probe.patch`](../ontology/patches/empty-key-probe.patch) : **une colonne de clé entièrement vide.** Pour chaque colonne qui ressemble à une clé, la compilation lit ses valeurs distinctes. Si la colonne n'a aucune valeur, comme `budget.code_centre` dans compta, la requête ne renvoie aucune ligne, le code plante (`IndexError`) et toute la table est abandonnée. C'est la correction de NVIDIA, reprise telle quelle : la [PR #599](https://github.com/NVIDIA/auto-ontology/pull/599), fusionnée le 23 novembre 2026 mais absente de la v1.3.0.
- [`sql-server-connector.patch`](../ontology/patches/sql-server-connector.patch) : **un connecteur SQL Server**, pour lire l'ERP. C'est la [PR #512](https://github.com/NVIDIA/auto-ontology/pull/512), pas encore fusionnée, adaptée à la v1.3.0 (voir [L'ERP](#lerp-sql-server)).
- [`sql-routing.patch`](../ontology/patches/sql-routing.patch) : **le choix de la base d'une requête.** Le chat ne dit pas à l'agent sur quelle base travailler : l'agent la déduit de toutes les tables que la recherche lui a montrées. Dès qu'elles viennent de deux bases (l'ERP et compta, par exemple), chacune de ses requêtes est refusée (« no database to run on »), et il abandonne au bout de ses 24 actions. Avec le correctif, c'est la requête qui décide : la base qui contient toutes les tables qu'elle lit. C'est la correction de NVIDIA ([ticket #585](https://github.com/NVIDIA/auto-ontology/issues/585)), arrivée dans la [PR #634](https://github.com/NVIDIA/auto-ontology/pull/634), fusionnée le 24 novembre 2026 mais absente de la v1.3.0. Cette PR ajoute surtout un connecteur BigQuery : seuls ses 9 fichiers du routage sont repris, sans le code propre à BigQuery. Plus une retouche à nous, absente de NVIDIA : une table que la recherche a seulement citée, sans la montrer en entier, ne bloque plus le choix de la base (sans elle, Q2 tournait en rond sur `ART_ARTICLE`). Voir [certification.md](certification.md), Q2.
- [`refused-query-retry.patch`](../ontology/patches/refused-query-retry.patch) : **une requête refusée, puis rendue valide.** L'agent ne peut pas refaire un appel identique (« You already made this exact call »). Or la boucle mémorise l'appel avant de l'exécuter, même quand `run_sql` le refuse sans le lancer, parce qu'une table n'a pas encore été montrée par la recherche (« Not in view »). Quand l'agent suit le conseil du refus et cherche la table, il ne peut plus lancer sa requête, et la répète jusqu'au bout de son budget. Avec le correctif, un appel qui n'a pas tourné n'est pas mémorisé ; il reste compté dans le budget. Correction à nous : NVIDIA a le même code dans `main`, et aucun ticket n'en parle. Voir [certification.md](certification.md), Q11.
- [`column-privileges.patch`](../ontology/patches/column-privileges.patch) : **les droits PostgreSQL accordés colonne par colonne.** Le connecteur cataloguait la table uniquement si le rôle avait `SELECT` sur toute la table, et l'échantillonnage utilisait `SELECT *`. Un rôle qui ne peut lire que certaines colonnes perdait donc la table ou obtenait une erreur. Le correctif catalogue les colonnes autorisées et échantillonne explicitement ces colonnes. Le compose exclut aussi `employees`, qui doit rester hors de l'ontologie.

```bash
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/vector-size.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/vector-size.patch"
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/empty-key-probe.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/empty-key-probe.patch"
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/sql-server-connector.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/sql-server-connector.patch"
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/sql-routing.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/sql-routing.patch"
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/refused-query-retry.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/refused-query-retry.patch"
git -C ../23-auto-ontology apply --check "$PWD/ontology/patches/column-privileges.patch"
git -C ../23-auto-ontology apply "$PWD/ontology/patches/column-privileges.patch"
git -C ../23-auto-ontology diff --stat    # 28 files changed, 919 insertions(+), 82 deletions(-), plus 7 fichiers nouveaux
```

`git -C` exécute git dans le clone, d'où le chemin complet des correctifs (`$PWD/...`). `--check` vérifie qu'un correctif s'applique sans rien modifier. Les six s'appliquent l'un après l'autre, dans cet ordre, sur une v1.3.0 neuve (vérifié). `diff --stat` ne compte pas les fichiers nouveaux.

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
| `CONNECTION_STRINGS` | compta seule au départ, paie ensuite, puis l'ERP, avec `agent_ro` | Voir la section suivante, et [L'ERP](#lerp-sql-server). |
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

Le `docker-compose.yml` d'auto-ontology suppose que les modèles sont hébergés en ligne. Le fichier [`ontology/auto-ontology.compose.yml`](../ontology/auto-ontology.compose.yml) le complète, sans toucher au clone : il déclare `host.docker.internal` dans les deux services qui appellent les modèles et lisent les sources (`auto-ontology` et `ingestion-service`). Sous Linux, Docker ne connaît pas ce nom tout seul : il prend l'adresse de Docker sur la machine (`172.17.0.1`), où le `docker-compose.yml` de calorvia_t2sql publie les sources et les modèles en plus de `127.0.0.1`. La surcharge remplace aussi les ports du clone (`ports: !override`) : l'interface, l'API, la lecture des sources, sa base et pgAdmin ne sont publiés que sur `127.0.0.1`, jamais sur le réseau local. Il y monte aussi [`ontology/freetds.conf`](../ontology/freetds.conf), pour la connexion à l'ERP ([le certificat](#le-certificat-de-sql-server)). Depuis la racine de calorvia_t2sql, avec les modèles démarrés :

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

paie a 14 tables, mais auto-ontology n'en voit que 13. Le script de restauration ne donne à `agent_ro` que 12 des 15 colonnes d'`employees` : le numéro national, l'IBAN et la rue (`national_number`, `iban`, `street_address`) sont exclus (`sql/03_paie_postgres.sql`). Or auto-ontology v1.3.0 ne retient que les tables entièrement lisibles (`has_table_privilege`, dans `auto_ontology/connectors/postgres.py`).

C'est bien pour la vie privée, mais l'ontologie n'aura pas d'entité « salarié ».

**Depuis le 9 décembre 2026**, ce n'est plus un effet de bord des droits. Le même filtre avait fait disparaître `timesheets` quand `agent_ro` a perdu `absence_code`. Le correctif [`column-privileges.patch`](../ontology/patches/column-privileges.patch) fait donc lire au connecteur les droits colonne par colonne ([certification.md](certification.md#vue-des-absences-agrégées-q9b-et-q9)). `employees` reste dehors par une règle écrite : `TABLE_DENY_REGEX: "^employees$$"` dans [`ontology/auto-ontology.compose.yml`](../ontology/auto-ontology.compose.yml), une variable que le même correctif ajoute pour les connexions de `CONNECTION_STRINGS`.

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

## L'ERP (SQL Server)

SQL Server n'est pas dans la liste des moteurs d'auto-ontology 1.3.0 (`auto_ontology/connectors/registry.py`). L'énoncé demande de comparer au moins deux pistes avant de choisir.

### Quatre pistes comparées

Ce qu'on sait de l'ERP (mesuré le 8 décembre 2026, avec `agent_ro`) : 23 tables, 211 colonnes, environ 139 000 lignes, **aucun commentaire**, mais 23 clés primaires et **41 clés étrangères déclarées**. Ses données sont **figées** : elles s'arrêtent au 31 mai 2026, dernière photo de GesPro 7 avant le nouvel ERP ([présentation des sources](../presentation_sources_calorvia.md)).

| | A. Trino | B. Copie dans PostgreSQL | C. Description YAML importée | D. Connecteur SQL Server (PR #512) |
|---|---|---|---|---|
| Les 41 liens déclarés | **perdus** : le connecteur Trino n'en lit aucun (`connectors/trino.py`) | gardés, si la copie recrée les clés | gardés (lus dans SQL Server) | gardés (vérifié : 41) |
| Génération automatique (échantillons, descriptions) | oui | oui | **non** : tout à écrire à la main | oui |
| Fraîcheur | directe | figée : sans effet ici. Avec un ERP vivant, au mieux une nuit de retard | sans objet | directe |
| Ce qu'on ajoute | un service Trino (Java), avec le mot de passe d'`agent_ro` dans sa configuration | un script de copie et une base de plus | un générateur de YAML | un correctif de 1 600 lignes, pas encore relu par NVIDIA |
| SQL de l'ontologie | dialecte Trino, à traduire en T-SQL | dialecte PostgreSQL, à traduire en T-SQL (8 colonnes `bit` deviennent `boolean`) | T-SQL | **T-SQL, celui de l'agent** |
| Certification | sur la vraie base, par Trino | **sur la copie**, pas sur la base que l'agent interroge | impossible dans auto-ontology, qui n'a pas de connexion | sur la vraie base |
| Données personnelles | lues sur place | copiées une fois de plus | rien de copié | lues sur place |

**Choix retenu : D, avec B en secours.** D est la piste la plus fidèle : le SQL de l'ontologie est celui que l'agent exécutera, avec les vrais noms (`GESPRO.dbo.VTE_FACT`), la certification porte sur la vraie base, rien n'est copié et les 41 liens sont gardés. Son risque est la robustesse d'un code pas encore fusionné : on l'a donc essayé d'abord, en gardant B possible à tout moment, puisque l'ERP est figé. A perd les liens, alors que sur compta et paie auto-ontology n'en a deviné aucun par lui-même : l'ERP n'en aurait eu aucun. C écarte la génération automatique là où elle sert le plus, sur des abréviations sans documentation.

### Le correctif `sql-server-connector.patch`

C'est la [PR #512](https://github.com/NVIDIA/auto-ontology/pull/512) au commit `46c8cbb`, ouverte le 14 novembre 2026 par un contributeur extérieur. Elle ajoute le connecteur (`auto_ontology/connectors/mssql.py`, pilote `pymssql`) et adapte au T-SQL les requêtes que la compilation envoie aux sources (`TOP` au lieu de `LIMIT`). Faite sur une version plus récente que la 1.3.0, elle ne s'applique pas telle quelle. Deux conflits ont été résolus à la main :

- `pyproject.toml` : la ligne `pymssql` est ajoutée à la fin des dépendances ;
- `visit_enter.py` : la requête d'échantillons de la 1.3.0 **garde sa liste de colonnes sans les colonnes `PII`**, et seule sa limite passe par la fonction de la PR. Reprendre la version de la PR (`SELECT *`) relirait les données personnelles.

La PR change aussi trois choses hors du connecteur : le client du LLM envoie désormais la température (0.0 à chaque appel, comme notre `--temp 0`), une variable `EMBEDDING_DIMENSIONS` règle la taille des vecteurs (sans effet, `vector-size.patch` passe déjà la taille), et une variable `LLM_CLIENT` change de client (inactive par défaut).

Vérifié avant de l'adopter : les tests de la PR et des fichiers touchés passent (151) ; sur une table SQL Server avec une colonne `PII`, la requête devient `SELECT TOP 1000 [VDR_CODE], [VDR_SITE] FROM [dbo].[VDR_VENDEUR]`, sans la colonne ; les trois correctifs s'appliquent à la suite sur une v1.3.0 neuve. Les images d'avant sont gardées sous un autre nom, pour revenir en arrière :

```bash
docker tag auto-ontology:latest auto-ontology:v1.3.0-avant-mssql                     # avant $AO build
docker tag auto-ontology-frontend:latest auto-ontology-frontend:v1.3.0-avant-mssql
docker tag auto-ontology:v1.3.0-avant-mssql auto-ontology:latest                     # pour revenir en arrière
```

Après la reconstruction, compta et paie sont relues comme avant : mêmes tables, mêmes colonnes, mêmes étiquettes `PII` et mêmes descriptions.

### Le certificat de SQL Server

Le connecteur exige une connexion chiffrée, **et** un certificat du serveur signé par une autorité reconnue et valable pour son nom (`freetds.conf` de la PR). Notre SQL Server n'a qu'un certificat auto-signé : son propre test de santé passe `-C` (« faire confiance au certificat ») à `sqlcmd`. Avec la configuration de la PR, la connexion échoue (`TDS server connection failed`).

**Choix retenu : ne pas vérifier le certificat.** [`ontology/freetds.conf`](../ontology/freetds.conf), monté par le compose, remplace celui de la PR sans `ca file` : la connexion reste chiffrée (`encryption="require"` dans le connecteur), mais l'identité du serveur n'est pas vérifiée. C'est acceptable ici, la connexion allant d'un conteneur à la machine elle-même ; c'est le même niveau de confiance que le `-C` du test de santé. La bonne pratique en entreprise serait un vrai certificat sur SQL Server, pour `host.docker.internal`, et l'autorité qui l'a signé reconnue par auto-ontology : on reviendrait alors à la configuration de la PR.

### La lecture

L'ERP s'ajoute au `.env` du clone, **avec la compilation coupée** (*Settings → Semantic Compilation*), pour corriger ses étiquettes avant qu'elle ne lise des valeurs. La ligne est prête en commentaire dans le modèle :

```
,mssql://agent_ro:MOT_DE_PASSE@host.docker.internal:1433/GESPRO
```

Une adresse qui échoue arrête **toute** la lecture : avec un mauvais mot de passe pour l'ERP (`Login failed for user 'agent_ro'`), compta et paie n'ont pas été relues non plus. Leur catalogue, lui, est resté intact.

Mesurée le 8 décembre 2026 : 23 tables, 211 colonnes, 234 vecteurs, les 23 clés primaires et les 41 clés étrangères, en 6 min 23. La détection des données personnelles fait un appel au LLM par colonne (211), et en a étiqueté 66.

### Les étiquettes de l'ERP

La règle est celle de compta et paie, précisée pour les tiers : on garde l'étiquette sur les noms, n° de TVA, adresses de rue, e-mails, initiales, matricules, noms d'utilisateurs et références en texte libre ; on la retire des identifiants, numéros de documents, montants, dates, codes et lieux (code postal, ville, pays) des ventes et des achats. Pour les colonnes ambiguës, on a regardé la **forme** des valeurs (lettres → `A`, chiffres → `9`), sans les afficher : `VDR_CODE` a trois lettres (sans doute des initiales), `VDR_MATRICULE` cinq chiffres (le lien vers `employee_id`), `CDE_REF_CLI` du texte libre (un nom de chantier est possible), `CLI_CODE` et `RL_LOT` de simples codes.

Résultat, avec [`ontology/pii_corrections.py`](../ontology/pii_corrections.py) : 66 étiquettes avant, **15 après**. 13 sont gardées (`CLI_NOM`, `CLI_TVA`, `CLI_ADR`, les mêmes pour `FRN_`, cinq colonnes de `VDR_VENDEUR`, `MVT_USER`, `CDE_REF_CLI`), 2 ajoutées (`TRP_NOM` et `TRP_TVA` : un transporteur indépendant est une personne) et 53 retirées. Il y a 44 étiquettes en tout : 7 en compta, 22 en paie, 15 dans l'ERP.

Les noms des clients (Distrinergie, Kompra) restent donc cachés à auto-ontology. L'agent les retrouve par `find_values`, qui ne dépend pas de l'ontologie.

### La compilation de l'ERP

Rallumée après les corrections, elle ne compile que les tables sans terme : celles de l'ERP. Mesurée le 8 décembre 2026 : **23 termes, 170 attributs, 41 liens** repris des clés déclarées, aucun lien deviné, aucun attribut SQL (l'ERP n'a pas d'historique de requêtes), en **7 min 27**.

Vérifié ensuite :

- **compta et paie n'ont pas bougé** : leur catalogue, leurs 27 termes, leurs 34 clés et leurs 34 liens sont identiques à l'instantané pris avant l'ERP ;
- **aucune donnée personnelle** : aucune des 44 colonnes `PII` n'a de valeur dans le catalogue, et aucune valeur des 15 colonnes de l'ERP n'est dans l'export ni dans le texte des vecteurs. Les 4 correspondances trouvées sont des coïncidences : une ligne de `VDR_VENDEUR` n'est pas une personne (code et nom sont le même mot courant, sans matricule ni e-mail : sans doute les ventes directes du siège), et ses mots apparaissent ailleurs (type de site, libellé de TVA, code de centre analytique).

Les abréviations françaises trompent le modèle : 14 termes sont justes, **9 seront à corriger** à la certification.

| Table | Terme généré | Ce que c'est |
|---|---|---|
| `ACH_CDE_LIG` | ACH Code Line Item | une ligne de commande d'achat (`CDE` = commande) |
| `ACH_FACT` | ACH Fact | une facture fournisseur (`FACT` = facture) |
| `ACH_RECEP`, `ACH_RECEP_LIG` | ACH Receipt, ACH Receipt Line | une réception de marchandise, et sa ligne |
| `LOG_EXPED` | Export Log | une expédition (`LOG` = logistique) |
| `VDR_VENDEUR` | Vendor | un **commercial** (en anglais, *vendor* est un fournisseur) |
| `VTE_CDE` | Delivery Order | une **commande client** |
| `VTE_CDE_LIG`, `VTE_FACT_LIG` | Line Item, Line Item (GESPRO.dbo.VTE_FACT_LIG) | une ligne de commande, une ligne de facture |

`Vendor` et `Delivery Order` sont les plus dangereux : un agent pourrait confondre les commerciaux avec les fournisseurs.

Corrigés et certifiés le 9 décembre 2026, avec la description du terme Invoice : voir [certification.md](certification.md#les-termes-de-lerp).

### Les instantanés

L'ontologie générée est exportée avant toute correction, au format d'auto-ontology et au format Ossie, dans `ontology/snapshots/` : `2026-12-08-generee/` (compta et paie) et `2026-12-08-generee-avec-erp/` (les trois bases, l'état « avant certification »). Le dossier est ignoré par git : un export se relit (noms, salaires) avant d'être commité. Les deux ont été vérifiés : aucun mot de passe, aucune adresse de connexion, aucun nom, e-mail ou matricule de salarié, aucune valeur des colonnes `PII` de l'ERP.

L'ontologie certifiée a été exportée de la même façon le 9 décembre 2026, avec le glossaire, qui n'est pas dans le modèle, puis à nouveau le même jour après Q12b. Une fois relue, elle a été copiée dans [`ontology/export/`](../ontology/export/), qui est versionné ; sa note dit ce qu'elle contient et comment elle a été relue.

```bash
docker exec -i auto-ontology python - > auto-ontology-model.yaml <<'EOF'
import sys
from auto_ontology.server.model_interchange import service
from auto_ontology.server.model_interchange.schemas import ExportRequest
sys.stdout.write(service.export_model(ExportRequest()))
EOF
```

## Les fichiers

| Fichier | Rôle |
|---|---|
| [`ontology/patches/vector-size.patch`](../ontology/patches/vector-size.patch) | Le correctif des 1 024 dimensions. |
| [`ontology/patches/empty-key-probe.patch`](../ontology/patches/empty-key-probe.patch) | Le correctif de NVIDIA pour une colonne de clé vide (PR #599). |
| [`ontology/patches/sql-server-connector.patch`](../ontology/patches/sql-server-connector.patch) | Le connecteur SQL Server (PR #512), adapté à la v1.3.0. |
| [`ontology/patches/sql-routing.patch`](../ontology/patches/sql-routing.patch) | Le correctif de NVIDIA pour le choix de la base d'une requête (PR #634, sans BigQuery), plus notre retouche pour les tables seulement citées. |
| [`ontology/patches/refused-query-retry.patch`](../ontology/patches/refused-query-retry.patch) | Notre correctif : une requête refusée avant d'avoir tourné peut être relancée une fois la table montrée. |
| [`ontology/patches/column-privileges.patch`](../ontology/patches/column-privileges.patch) | Respecte les privilèges PostgreSQL accordés par colonne et échantillonne les seules colonnes lisibles. |
| [`ontology/auto-ontology.env.template`](../ontology/auto-ontology.env.template) | Le `.env` d'auto-ontology, sans les secrets. |
| [`ontology/auto-ontology.compose.yml`](../ontology/auto-ontology.compose.yml) | Le complément au compose du clone : `host.docker.internal`, `freetds.conf`, `TABLE_DENY_REGEX`, qui garde `employees` hors de l'ontologie, et les ports publiés sur `127.0.0.1` seulement. |
| [`ontology/freetds.conf`](../ontology/freetds.conf) | La connexion à l'ERP, chiffrée sans vérifier son certificat auto-signé. |
| [`ontology/pii_corrections.py`](../ontology/pii_corrections.py) | Les corrections des étiquettes de données personnelles. |
| [`ontology/import_comments.py`](../ontology/import_comments.py) | L'import des commentaires des bases dans le catalogue. |
| [`ontology/export/`](../ontology/export/) | L'ontologie certifiée, exportée et relue : formats Ossie et auto-ontology, glossaire, et sa note. |
| [`ontology/README.md`](../ontology/README.md) | Ces fichiers, où chacun agit et comment l'utiliser. |
| [`docker-compose.yml`](../docker-compose.yml), service `t2sql-llm` | `--temp 0` et `--reasoning off`, pour les appels d'auto-ontology. |

## La suite

- [X] Démarrer auto-ontology, lire compta puis paie, corriger les étiquettes de données personnelles.
- [X] La table `employees` : laissée hors de l'ontologie (une vue si la certification en montre le besoin).
- [X] Importer les commentaires des bases, compiler compta et paie.
- [X] L'ERP : quatre pistes comparées, connecteur SQL Server retenu (PR #512 adaptée), lu, étiquettes corrigées, compilé.
- [X] Certifier avec les [questions d'exemple](exemples_questions.md) et `explore/notes.md`, en gardant des exemples avant et après correction (les 9 termes de l'ERP, les mots de Calorvia, les `employee_id` de la paie) : Q1 à Q11, Q12 exclue ([certification.md](certification.md)).
- [X] Exporter le YAML, le relire, et écrire la note qui explique les choix ([`ontology/export/`](../ontology/export/README.md)).
