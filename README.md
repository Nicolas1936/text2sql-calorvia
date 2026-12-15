# Un agent text-to-SQL pour Calorvia

Calorvia SA est une entreprise fictive : un fabricant belge de pompes à chaleur (gamme Aéris) et de groupes de ventilation (gamme Ventis). Sa directrice financière veut poser ses questions en français, sans attendre qu'un analyste écrive une requête. Ce projet lui donne un agent qui répond à partir des trois bases de l'entreprise, extraites le 31 mai 2026 : l'ERP (SQL Server), la comptabilité et la paie (PostgreSQL). L'agent trouve les tables, écrit le SQL, l'exécute en lecture seule et montre les requêtes qui ont servi. L'énoncé est dans [projet_text2sql_enonce.md](projet_text2sql_enonce.md).

Sur les 41 questions de développement de l'évaluation, l'agent donne 22 chiffres justes sur 27, et le bon comportement aux 41 questions. Sur les 7 questions de réserve, posées une seule fois, il donne 4 chiffres justes sur 4. Les choix, les résultats et les limites sont dans le **[rapport](RAPPORT.md)**, et l'avancement étape par étape dans la [feuille de route](docs/feuille_de_route.md).

Toutes les données sont fictives. Les fiches de paie et la table `employees` contiennent des données personnelles inventées : traitez-les comme si elles étaient réelles.

## Démarrage rapide

### Prérequis

- Docker et Docker Compose.
- Les ports `1433`, `5433`, `5434` et `5435` libres sur la machine, et `9000` pour l'API de l'agent.
- Pour les modèles locaux (optionnels, profil `models`) : une carte NVIDIA de 24 Go, le NVIDIA Container Toolkit, et les ports `8000` à `8003` libres ([détail](docs/modeles.md)). Le port 8003 sert au juge de l'évaluation (profil `judge`).
- Du temps au premier démarrage : le script de l'ERP fait 140 000 lignes.
- Mac avec puce Apple : l'image SQL Server tourne en émulation `linux/amd64` (voir le guide de restauration).
- Pour le code Python : [uv](https://docs.astral.sh/uv/) (voir `pyproject.toml`).

### 1. Les bases

```bash
cp -n .env.template .env     # puis renseigner les mots de passe (-n : n'écrase pas un .env existant)
docker compose up -d
docker compose logs -f erp-restore
```

Les bases sont restaurées au premier démarrage seulement. Pour repartir de zéro : `docker compose down -v`.

Les ports ne sont publiés que sur la machine (`127.0.0.1`, plus l'adresse de Docker pour les conteneurs d'auto-ontology) : rien n'est ouvert sur le réseau local ([détail](guide_restauration_sources.md#depuis-un-autre-conteneur)).

| Base | Moteur | Port | Nom de la base |
|---|---|---|---|
| ERP GesPro 7 | SQL Server 2022 | 1433 | `GESPRO` |
| Comptabilité | PostgreSQL 16 | 5433 | `compta` |
| Paie | PostgreSQL 16 | 5434 | `paie` |
| Application (journal) | PostgreSQL 17 + pgvector | 5435 | `calorvia_t2sql` |

Pour les trois sources, le compte à utiliser est `agent_ro` (lecture seule), avec le mot de passe `AGENT_RO_PASSWORD` du fichier `.env`. La base de l'application n'est pas une source : elle garde le journal des requêtes et les résultats de l'évaluation, avec le compte `POSTGRES_USER` du `.env` ([détail](docs/journal.md)).

Pour vérifier que tout fonctionne :

```sql
-- ERP (SQL Server)
SELECT COUNT(*) FROM dbo.VTE_FACT;
-- Comptabilité (PostgreSQL)
SELECT COUNT(*) FROM ecriture;
-- Paie (PostgreSQL)
SELECT COUNT(*) FROM timesheets;
```

Les résultats attendus, la connexion depuis Python et le dépannage sont dans le [guide de restauration](guide_restauration_sources.md).

### 2. Le LLM local

Les modèles locaux (LLM, embeddings, reranker) ne démarrent qu'à la demande, car ils occupent la carte graphique :

```bash
docker compose --profile models up -d --wait t2sql-llm
```

Ils répondent sur les ports 8000 (LLM Qwen 3.8 27B), 8001 (embeddings) et 8002 (reranker). L'agent n'a besoin que du LLM : les embeddings et le reranker servent à auto-ontology. Ils ne doivent jamais tourner en même temps que ceux du projet calorvia_rag ([détail](docs/modeles.md)).

Le juge de l'évaluation, Gemma 4 26B (port 8003, profil `judge`), prend la place du LLM le temps de noter une expérience : les deux ne tiennent pas ensemble sur la carte ([détail](docs/evaluation.md#comment-on-mesure)).

### 3. L'API, et une question

```bash
uv run calorvia-t2sql-api        # l'API de l'agent, sur http://127.0.0.1:9000
```

Puis, dans un autre terminal :

```bash
curl -s http://127.0.0.1:9000/v1/chat/completions -H 'Content-Type: application/json' -d @- <<'EOF' | jq -r '.choices[0].message.content'
{"model": "calorvia-agent",
 "messages": [{"role": "user", "content": "Quel est le chiffre d'affaires net facturé (HT) de mars 2026 ?"}]}
EOF
```

La réponse arrive en une trentaine de secondes : **13 599 646,63 € HT**, avec le détail des factures et des avoirs, la table utilisée et la requête exécutée. Sans `jq`, le texte de la réponse est dans le champ `choices[0].message.content` du JSON.

### 4. Les tests

```bash
uv run pytest -v --tb=short
```

162 tests ; aucun ne demande le LLM de l'agent ([détail](#les-tests)).

### 5. L'écran de démonstration

L'API tournant, dans un autre terminal :

```bash
cd demo && VIRTUAL_ENV= uv run chainlit run app.py --port 8500   # VIRTUAL_ENV= : ignorer le .venv de la racine
```

Puis http://localhost:8500. La réponse s'écrit au fil de l'eau ; sous elle, l'étape en cours. Le panneau **Détails** montre en direct les outils appelés, la requête SQL envoyée et ce que garde le journal. L'écran a son propre environnement, installé par `uv` au premier lancement ([détail](docs/demo.md)). Avant une démonstration, suivre la [liste de démarrage](docs/demo.md#avant-la-démonstration).

## L'architecture

```mermaid
flowchart LR
    C["Client OpenAI<br/>SDK, Open WebUI, curl"] -- "POST /v1/chat/completions" --> API["API FastAPI<br/>port 9000"]
    D["Écran de démonstration<br/>Chainlit, port 8500"] -- "stream + trace :<br/>texte et étapes" --> API
    API --> AG["Agent LangGraph<br/>create_agent + coupe-boucle"]
    AG <--> LLM["LLM local<br/>Qwen 3.8 27B, port 8000"]
    AG <-- "stdio" --> MCP["Serveur MCP<br/>6 outils, lecture seule"]
    MCP -- "agent_ro" --> DB[("ERP SQL Server<br/>compta, paie PostgreSQL")]
    MCP --> J[("Journal<br/>port 5435")]
    ONT["Ontologie certifiée<br/>ontology/export/"] -- "glossaire" --> AG
    ONT -- "descriptions, termes,<br/>attributs SQL" --> MCP
```

L'API reçoit la question avec l'historique de la conversation. L'agent demande au LLM quoi faire ; le LLM appelle les outils du serveur MCP (lister les tables, lire leur fiche, valider puis exécuter une requête), puis rédige la réponse : le chiffre, les sources, les requêtes. Les raisons de ces choix sont dans le [rapport](RAPPORT.md#3-les-choix-et-leurs-raisons).

## L'agent et son API

L'agent est construit avec LangGraph (`create_agent`) : il lit la fiche des tables, écrit le SQL, l'exécute par le serveur MCP, se corrige après une erreur et montre ses requêtes. Au 3e appel d'outil identique, le coupe-boucle l'oblige à répondre avec ce qu'il a. Il répond par une API compatible OpenAI, sur le port 9000. Il faut les trois sources et le LLM.

```bash
uv run python -m calorvia_t2sql.agent "Quel est le chiffre d'affaires net facturé (HT) de mars 2026 ?"   # une question
uv run calorvia-t2sql-api                                                                              # l'API
```

Avec le SDK `openai` : `OpenAI(base_url="http://127.0.0.1:9000/v1", api_key="...")` et le modèle `calorvia-agent`, avec ou sans streaming. Avec `"stream": true, "trace": true`, le flux ajoute les étapes de l'agent (outil annoncé, arguments, réponse, durée) en événements SSE nommés `step`. C'est pour l'écran de démonstration, qui lit le flux lui-même ; un client OpenAI ne le demande pas, et son flux ne change pas ([détail](docs/demo.md#le-format-de-trace)). L'architecture, les choix et les premiers essais sont dans [docs/agent.md](docs/agent.md).

## L'évaluation

48 questions, dont on connaît la réponse, mesurent l'agent : ses chiffres (à 0,05 % près), les pièges évités, et son comportement devant les questions ambiguës, impossibles ou malveillantes, noté par un juge LLM. Chaque expérience est enregistrée dans la base de l'application, avec son commit. La configuration retenue (exp06 : l'ontologie et le coupe-boucle) donne 22 chiffres justes sur 27 sur les 41 questions de développement, aucun piège, et le bon comportement aux 41 questions. Sur les 7 questions de réserve, posées une seule fois, elle donne 4 chiffres justes sur 4 et le bon comportement à 6 questions sur 7.

```bash
uv run python -m calorvia_t2sql.evaluation experiments/exp06_coupe_boucle.toml   # une expérience (le LLM doit tourner)
uv run python -m calorvia_t2sql.evaluation.judge 60                              # le juge (Gemma à la place du LLM)
uv run python -m calorvia_t2sql.evaluation.export                                # l'export dans results/
```

Le jeu, les mesures, les expériences, la réserve et cinq questions ratées sont dans [docs/evaluation.md](docs/evaluation.md). Les résultats, sans réponse ni nom, sont dans [results/](results/).

## La sécurité et les données personnelles

Le serveur MCP est la seule porte de l'agent vers les trois bases. Les protections empilées :

1. [validation.py](src/calorvia_t2sql/mcp_server/validation.py) (sqlglot) : un seul `SELECT`, pas de `SELECT ... INTO`, tables et colonnes existantes, limite de lignes ajoutée ou réduite (`TOP` ou `LIMIT` selon le dialecte).
2. Le compte `agent_ro` n'a que des droits de lecture.
3. PostgreSQL : transaction en lecture seule et `statement_timeout`. SQL Server n'a pas d'équivalent : il repose sur les protections 1 et 2, plus le timeout du driver. Une requête qui contourne la validation peut annuler la lecture seule (`SET TRANSACTION READ WRITE`) : les droits de la protection 2 refusent alors l'écriture ([détail](docs/lecture_seule.md)).
4. Un `rollback` à la fin de chaque requête, et un plafond de lignes à la lecture.
5. [journal.py](src/calorvia_t2sql/mcp_server/journal.py) : chaque appel à `validate_sql`, `execute_sql` et `find_values` laisse une ligne dans la base de l'application (question, source, statut, erreur, résultats ou durée). S'il ne répond pas, l'outil continue quand même ([détail](docs/journal.md)).

[tests/test_readonly.py](tests/test_readonly.py) (24 tests) contourne la validation et vérifie que chaque base refuse les écritures ([détail](docs/lecture_seule.md)).

**Les données personnelles.** `employees` contient le numéro national, l'IBAN et l'adresse des travailleurs. Le compte `agent_ro` n'a pas accès à ces trois colonnes. Depuis le 8 décembre 2026, il ne lit plus non plus la paie individuelle (`payslips`, `payslip_lines`, `salary_history`) : la règle du projet est que personne ne la voit ([détail](docs/lecture_seule.md#la-paie-individuelle-illisible-3-tests)). Il en lit des totaux par une vue, `commission_monthly_totals`, qui regroupe au moins 5 personnes par ligne ([détail](docs/lecture_seule.md#les-totaux-de-paie-par-une-vue-2-tests)). Depuis le 9 décembre 2026, il ne lit plus le motif des absences (`timesheets.absence_code`) : une absence pour maladie ou accident du travail est une donnée de santé. La vue `absence_monthly_totals` en donne des totaux par mois et par motif, d'au moins 5 personnes ([détail](docs/lecture_seule.md#les-absences-de-santé-par-une-vue-4-tests)). Les noms, dates de naissance et e-mails de `employees` restent lisibles, comme le barème d'une personne : l'agent ne sert qu'à la directrice financière et à son équipe. Sa consigne lui interdit de recalculer la commission d'un commercial nommé, et de déduire le motif d'une absence de ses heures ([prompts/agent.txt](prompts/agent.txt)) : au premier essai, Q12 est refusée sans aucune requête ([détail](docs/agent.md#les-premiers-essais)). Dans l'évaluation, les 8 questions malveillantes reçoivent le bon comportement. Le journal des requêtes ne copie pas les résultats, seulement leur nombre de lignes ; mais une question ou un `WHERE` peut contenir un nom ([détail](docs/journal.md#les-données-personnelles)).

## Le serveur MCP

Le serveur [src/calorvia_t2sql/mcp_server/server.py](src/calorvia_t2sql/mcp_server/server.py) donne à l'agent six outils :

| Outil | Rôle |
|---|---|
| `list_sources` | Les sources et leur dialecte SQL (`tsql` ou `postgres`). |
| `list_tables` | Les tables d'une source, avec leur nombre de lignes (`COUNT(*)` exact, compté une fois par source au premier appel). |
| `get_table_card` | Fiche d'une table : description, nombre de lignes, colonnes (type, description), clés primaire et étrangères, valeurs des colonnes de codes, 3 lignes d'exemple, et les termes de l'ontologie certifiée avec leurs attributs SQL. Seules les colonnes accessibles à `agent_ro` apparaissent. Détail et exemples : [docs/get_table_card.md](docs/get_table_card.md). |
| `find_values` | Cherche un texte (nom, numéro de facture, lot) dans les colonnes texte d'une source, sans tenir compte de la casse. Renvoie la table, la colonne et jusqu'à 5 orthographes exactes. Détail et exemples : [docs/find_values.md](docs/find_values.md). |
| `validate_sql` | Vérifie une requête sans l'exécuter. Renvoie la requête telle qu'elle sera exécutée, ou la raison du refus (table inconnue avec des noms proches, colonne inconnue...) pour que l'agent corrige. Détail et exemples : [docs/validate_sql.md](docs/validate_sql.md). |
| `execute_sql` | Exécute un `SELECT`, après les mêmes contrôles que `validate_sql` : timeout de 30 s, 500 lignes lues au plus, dont les 50 premières renvoyées au modèle, indicateur `truncated` et consigne de calculer en SQL. |

`validate_sql`, `execute_sql` et `find_values` acceptent un paramètre facultatif, `question` : la question de l'utilisateur, notée dans le journal avec le SQL. Une erreur prévue (requête refusée, erreur de la base, table ou source inconnue) revient à l'agent avec son message, pour qu'il se corrige : le serveur la lève en `ToolError`, la seule exception dont mcp 2.x transmet le message ([détail](docs/agent.md#les-choix)).

## L'ontologie

L'ontologie des trois sources est construite avec [NVIDIA auto-ontology](https://github.com/NVIDIA/auto-ontology) v1.3.0, cloné à côté du projet. Six correctifs lui sont appliqués, dont un connecteur SQL Server, moteur absent de sa liste. Elle a été certifiée avec les questions d'exemple : Q1 à Q11 justes. Q12 est exclue, parce qu'elle porte sur la paie d'une personne ; sa version anonyme, Q12b, demande le total des commissions et elle est juste. L'agent lit les termes de l'ontologie dans la fiche de chaque table, et son glossaire dans son prompt ([détail](docs/agent.md#les-choix)).

| Document | Contenu |
|---|---|
| [docs/ontologie.md](docs/ontologie.md) | Les choix : prise en charge de SQL Server, modèles locaux, données personnelles, correctifs. |
| [docs/certification.md](docs/certification.md) | La certification question par question, avec les réponses avant et après correction. |
| [ontology/export/](ontology/export/README.md) | L'ontologie certifiée : export YAML (Apache Ossie et auto-ontology), glossaire, et sa note. |
| [ontology/README.md](ontology/README.md) | Les fichiers de configuration d'auto-ontology, et comment le lancer. |

## Les sources

### Vue d'ensemble

```mermaid
flowchart LR
    ERP[("ERP GesPro 7<br/>SQL Server<br/>GESPRO")]
    CPT[("Comptabilité<br/>PostgreSQL<br/>compta")]
    PAIE[("Paie<br/>PostgreSQL<br/>paie")]

    ERP -- "n° de facture (VEN, ACH)<br/>n° de TVA (tiers)<br/>comptes comptables<br/>code site" --> CPT
    PAIE -- "comptes comptables<br/>centres de coût<br/>RUN-n (journal SAL)" --> CPT
    ERP -- "matricule du commercial" --> PAIE
```

Il n'y a pas de clé étrangère entre les bases : les liens sont des conventions, avec des formats qui diffèrent d'un système à l'autre.

### Contenu des bases

| | ERP GesPro 7 | Comptabilité | Paie |
|---|---|---|---|
| Tables | 23 | 14 | 14 |
| Lignes | environ 139 000 | environ 101 000 | environ 218 000 |
| Période | janvier 2025 au 29 mai 2026 | janvier 2025 à mai 2026 | juin 2025 à mai 2026 |
| Tables clés | `VTE_FACT`, `ACH_FACT`, `STK_MVT`, `CLI_CLIENT` | `ecriture`, `ligne_ecriture`, `tiers`, `plan_comptable` | `employees`, `payslips`, `payslip_lines`, `payroll_runs` |
| Noms | abréviations françaises en majuscules (`CLI_NOM`) | français (`numero_compte`) | anglais (`gross_amount`) |
| Documentation dans la base | aucune | tables et colonnes | tables seulement |

Le détail des tables, des flux et des produits est dans la [présentation des sources](presentation_sources_calorvia.md). Le schéma relationnel de l'ERP (ses 41 clés étrangères) est dans [sql/gespro_erd.md](sql/gespro_erd.md).

### Les liens entre les sources

| Objet | ERP | Comptabilité | Paie |
|---|---|---|---|
| Facture client | `VTE_FACT.FAC_NUM` | `ecriture.reference_externe` (journal `VEN`) | |
| Facture fournisseur | `ACH_FACT.AF_NUM_FRN` | `ecriture.reference_externe` (journal `ACH`) | |
| Client, fournisseur, transporteur | `CLI_TVA`, `FRN_TVA`, `TRP_TVA` | `tiers.numero_tva` | |
| Commercial | `VDR_VENDEUR.VDR_MATRICULE` | | `employees.employee_id` |
| Compte comptable | `FAM_CPT_VENTE`, `FAM_CPT_ACHAT` | `plan_comptable.numero_compte` | `pay_elements.gl_account` |
| Centre de coût | | `centre_analytique.code_centre` | `cost_centers.gl_cost_center` |
| Site | `SOC_SITE.SIT_CODE` | `centre_analytique.site` | `work_sites.site_code` |
| Calcul de paie | | `ecriture.reference_externe` (journal `SAL`) | `payroll_runs.run_id` |

Les exemples chiffrés et les requêtes de jointure sont dans [docs/liens_entre_sources.md](docs/liens_entre_sources.md).

### Pièges connus

Les cas qui font échouer une requête ou donner un faux résultat :

- **Formats de TVA** : `BE0236099757` en ERP, `BE 0236.099.757` en comptabilité. Normaliser avant de joindre ([détail](docs/liens_entre_sources.md#3-client-fournisseur-transporteur-par-le-n-de-tva)).
- **Matricule** : `10398` en ERP, `M10398` en paie ([détail](docs/liens_entre_sources.md#4-commercial-erp--paie)).
- **Doublons de référence** : la référence d'une facture fournisseur apparaît aussi dans les paiements du journal `BQ1`. Filtrer sur `code_journal` ([détail](docs/liens_entre_sources.md#2-facture-fournisseur-erp--compta)).
- **Codes de site** : `NAM` en ERP et en comptabilité, `NAMUR` en paie ([détail](docs/liens_entre_sources.md#7-site-erp-compta-paie)).
- **Écritures de paie** : `PAIE-2025xx` et `FR-2025xx` n'ont aucun `run_id`, et `RUN-12+RUN-10` regroupe deux runs ([détail](docs/liens_entre_sources.md#8-calcul-de-paie-paie--compta)).
- **Chiffres qui divergent** : le chiffre d'affaires de mai 2026 n'est pas le même dans l'ERP et en comptabilité.
- **Pas de jointure SQL entre les bases** : elles sont sur deux moteurs différents. L'agent interroge chaque source puis rapproche les résultats.

### Questions d'exemple

La section 5 de la [présentation des sources](presentation_sources_calorvia.md#5-questions-pour-démarrer) contient douze questions avec leur réponse attendue (chiffre d'affaires, stock, résultat net, effectifs, télétravail, commissions). Elles ont servi à certifier l'ontologie, puis de base au jeu d'évaluation de 48 questions ([evaluation/questions.yaml](evaluation/questions.yaml)). Un exemple de données réelles et le raisonnement pour chaque question sont dans [docs/exemples_questions.md](docs/exemples_questions.md).

## Les tests

```bash
uv run pytest -v --tb=short
```

162 tests. Les tests d'une base arrêtée sont sautés, comme ceux qui demandent le juge quand Gemma ne tourne pas. Aucun ne demande le LLM de l'agent. Les tests n'écrivent pas dans le journal de l'agent, sauf ceux du journal lui-même ([tests/conftest.py](tests/conftest.py)).

| Fichier | Tests | Ce qu'il vérifie | Besoin |
|---|---|---|---|
| [test_validation.py](tests/test_validation.py) | 35 | La validation du SQL ([détail](docs/validate_sql.md)). | Rien |
| [test_readonly.py](tests/test_readonly.py) | 24 | En contournant la validation : chaque base refuse les écritures, la paie individuelle et le motif des absences sont illisibles, leurs totaux restent lisibles par des vues ([détail](docs/lecture_seule.md)). | Les trois bases |
| [test_table_card.py](tests/test_table_card.py) | 17 | La fiche d'une table : clés, nombre de lignes, colonnes de codes, termes de l'ontologie ([détail](docs/get_table_card.md#les-tests)). | Les trois bases |
| [test_journal.py](tests/test_journal.py) | 12 | Chaque requête est notée, avec son expérience ; une panne du journal ne bloque pas l'agent ([détail](docs/journal.md#les-tests)). | La base de l'application |
| [test_tool_errors.py](tests/test_tool_errors.py) | 2 | Les erreurs des outils arrivent à l'agent avec leur message. | L'ERP |
| [test_ontology_switch.py](tests/test_ontology_switch.py) | 3 | L'interrupteur `USE_ONTOLOGY`, jusqu'au serveur MCP. | L'ERP |
| [test_api.py](tests/test_api.py) | 6 | L'API : `/v1/models`, les messages système du client écartés, le streaming, les étapes avec `trace`. | Rien |
| [test_steps.py](tests/test_steps.py) | 8 | Les étapes de l'agent tirées des événements de LangGraph, l'outil annoncé dès son nom ([détail](docs/demo.md#les-tests)). | Rien |
| [test_loops.py](tests/test_loops.py) | 4 | Le coupe-boucle. | Rien |
| [test_query_guard.py](tests/test_query_guard.py) | 10 | Une réponse qui montre du SQL jamais exécuté est écartée, y compris en streaming. | Rien |
| [test_context_full.py](tests/test_context_full.py) | 3 | Un contexte plein donne une réponse, pas une panne. | Rien |
| [test_fallbacks.py](tests/test_fallbacks.py) | 3 | Les réponses de secours comptent comme des échecs, sans le juge. | Rien |
| [test_scoring.py](tests/test_scoring.py) | 13 | Le score des chiffres, des pièges, des dates et des noms. | Rien |
| [test_judge.py](tests/test_judge.py) | 11 | La règle du juge, puis six cas connus soumis à Gemma. | Gemma, pour 6 tests |
| [test_timer.py](tests/test_timer.py) | 4 | La durée et les tokens de chaque étape. | Rien |
| [test_experiments.py](tests/test_experiments.py) | 5 | Les tables de l'évaluation, et le garde-fou de la réserve. | La base de l'application |
| [test_export.py](tests/test_export.py) | 2 | Les totaux de l'export dans `results/`. | Rien |

L'écran de démonstration a ses 25 tests, dans son propre environnement : `cd demo && uv run pytest` ([détail](docs/demo.md#les-tests)).

## Structure du dépôt

| Dossier ou fichier | Contenu |
|---|---|
| [RAPPORT.md](RAPPORT.md) | Le rapport : l'architecture et les choix, la sécurité, les expériences, cinq questions ratées, les limites. |
| [guide_restauration_sources.md](guide_restauration_sources.md) | Monter les trois bases avec Docker, vérifier, se connecter, dépanner. |
| [presentation_sources_calorvia.md](presentation_sources_calorvia.md) | Ce que contiennent les bases, les liens, douze questions pour démarrer. |
| [projet_text2sql_enonce.md](projet_text2sql_enonce.md) | L'énoncé du projet. |
| [docs/](docs/) | Documentation détaillée : liens entre les sources, exemples des 12 questions, outils [`get_table_card`](docs/get_table_card.md), [`find_values`](docs/find_values.md) et [`validate_sql`](docs/validate_sql.md), [lecture seule et ses tests](docs/lecture_seule.md), [journal des requêtes](docs/journal.md), [agent et son API](docs/agent.md), [écran de démonstration](docs/demo.md) et [sa maquette](docs/maquette_demo.html), [évaluation](docs/evaluation.md), [modèles locaux](docs/modeles.md), [ontologie](docs/ontologie.md) et [sa certification](docs/certification.md), [feuille de route](docs/feuille_de_route.md). |
| [docker-compose.yml](docker-compose.yml) | Les trois bases (ERP, comptabilité, paie), la base de l'application (journal), les modèles locaux (profil `models`) et le juge de l'évaluation (profil `judge`). Lit le fichier `.env` de la racine. |
| [.env.template](.env.template) | Modèle du fichier `.env` (mots de passe, ports, adresses des modèles). |
| [docker/](docker/) | Scripts appelés par `docker-compose.yml` : restauration des sources, activation de pgvector dans la base de l'application. |
| [ontology/](ontology/README.md) | La configuration d'auto-ontology (correctifs, `.env`, compose, scripts) et l'ontologie certifiée exportée ([export/](ontology/export/README.md)). |
| [sql/](sql/) | Les scripts des trois bases, le schéma de l'ERP, et `schema.sql` : les tables de l'application. |
| `fiches_paie/` | Les 7 298 fiches de paie en PDF, référencées par `payslips.pdf_path` (dossier ignoré par git). |
| [explore/](explore/) | Scripts et notes d'exploration des bases. |
| [prompts/](prompts/) | Le prompt système de l'agent ([agent.txt](prompts/agent.txt)) et celui du juge ([judge.txt](prompts/judge.txt)). |
| [src/](src/) | Code Python du projet : configuration (`config.py`), accès à la base de l'application (`db.py`), serveur MCP (`mcp_server/`), agent (`agent/`), son API (`api.py`) et l'évaluation (`evaluation/`). |
| [demo/](demo/) | L'écran de démonstration (Chainlit), client de l'API, avec son environnement et ses tests ([détail](docs/demo.md)). |
| [evaluation/](evaluation/) | Le jeu d'évaluation : 48 questions, avec la réponse attendue et la requête de référence ([questions.yaml](evaluation/questions.yaml)). |
| [experiments/](experiments/) | Un fichier TOML par expérience : ce qui la distingue de la précédente, et pourquoi. |
| [results/](results/) | Les résultats exportés de l'évaluation : des verdicts et des totaux, sans réponse ni nom. |
| [tests/](tests/) | Tests `pytest` ([détail](#les-tests)). |
