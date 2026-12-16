# L'écran de démonstration

Une question, et l'agent au travail. L'écran est un client [Chainlit](https://docs.chainlit.io) de l'API de l'agent. Il affiche la réponse au fil de l'eau. Le panneau **Détails** montre en direct les étapes de l'agent : l'outil en cours, la réponse de chaque outil, la requête SQL envoyée et ce que le journal en garde. Il suit la [maquette](maquette_demo.html) validée avant le code.

| Fichier | Rôle |
|---|---|
| [agent/steps.py](../src/calorvia_t2sql/agent/steps.py) | `StepTracker` : les étapes de l'agent, tirées des événements de LangGraph. |
| [agent/graph.py](../src/calorvia_t2sql/agent/graph.py) | `stream_with_steps` : le texte de la réponse et les étapes, dans un seul flux. |
| [api.py](../src/calorvia_t2sql/api.py) | Le champ `trace` : avec `stream`, les étapes s'intercalent dans le flux SSE. |
| [demo/app.py](../demo/app.py) | L'application Chainlit : la question part à l'API, le statut et le panneau suivent les étapes. |
| [demo/agent_client.py](../demo/agent_client.py) | Le client de l'API : la lecture du flux SSE, et les erreurs dites en clair. |
| [demo/details.py](../demo/details.py) | `Turn` : des étapes à ce que l'écran affiche (statut, résumés des outils, SQL mis en forme, journal). Sans Chainlit. |
| [demo/public/elements/](../demo/public/elements/) | Les deux éléments React : `Statut` sous la réponse, `Details` dans le panneau. |
| [demo/public/style.css](../demo/public/style.css) et [theme.json](../demo/public/theme.json) | Les couleurs et les mesures de la maquette, et le panneau en tiroir. |
| [demo/.chainlit/config.toml](../demo/.chainlit/config.toml) | Chainlit en français, thème clair, sans envoi de fichiers ni modification d'une question envoyée. |

## Lancer l'écran

Il faut l'API de l'agent, donc les trois sources et le LLM ([démarrage rapide](../README.md#démarrage-rapide)).

```bash
uv run calorvia-t2sql-api                                      # terminal 1, à la racine : l'API, port 9000
cd demo && VIRTUAL_ENV= uv run chainlit run app.py --port 8500 # terminal 2 : l'écran
```

Puis http://localhost:8500, dans Chrome. Le port 8000 de Chainlit par défaut est pris par llama.cpp. La première fois, `uv` installe l'environnement de `demo/`, qui est à part (voir [les choix](#les-choix)). `VIRTUAL_ENV=` évite un avertissement de `uv` quand VS Code a activé le `.venv` de la racine dans le terminal : l'écran tourne de toute façon dans celui de `demo/`. Si l'API tourne ailleurs : `CALORVIA_API_URL=http://.../v1/chat/completions`.

## Avant la démonstration

Compter 20 minutes : le LLM met quelques minutes à se charger.

**La veille**, le code et les deux environnements à jour, pour que rien ne s'installe le jour même :

```bash
git switch main && git pull
uv sync
cd demo && VIRTUAL_ENV= uv sync && cd ..
```

**Le jour même, dans l'ordre :**

1. **La carte graphique libre.** Ni les modèles de calorvia_rag, ni le juge Gemma : les piles de modèles ne tiennent pas ensemble sur la carte ([détail](modeles.md#jamais-en-même-temps-que-les-modèles-du-rag)). Les bases de calorvia_rag (`postgres`, `qdrant`) peuvent rester.
   ```bash
   docker ps --format '{{.Names}}' | grep -E '^(vllm-|llama-|t2sql-judge)'   # rien ne doit s'afficher
   ```
2. **Les bases.** `compta-postgres`, `erp-sqlserver`, `paie-postgres` et `t2sql-postgres` doivent être `healthy`.
   ```bash
   docker compose up -d
   docker compose ps
   ```
3. **Le LLM**, quelques minutes. Il doit répondre `qwen3.8-27b`. Ensuite, `nvidia-smi` montre environ 22 900 MiB occupés sur 24 467 : le LLM, avec l'embedder et le reranker, qui démarrent avant lui.
   ```bash
   docker compose --profile models up -d --wait t2sql-llm
   curl -s http://127.0.0.1:8000/v1/models
   ```
4. **L'API**, dans le terminal 1, à la racine. D'un autre terminal, `curl -s http://127.0.0.1:9000/v1/models` doit répondre `calorvia-agent`. Le journal reste allumé : la démonstration est un vrai usage de l'agent.
   ```bash
   uv run calorvia-t2sql-api
   ```
5. **L'écran**, dans le terminal 2. Chainlit écrit `Your app is available at http://localhost:8500`.
   ```bash
   cd demo && VIRTUAL_ENV= uv run chainlit run app.py --port 8500
   ```
6. **Chrome**, sur http://localhost:8500 :
   - toute fenêtre à partir d'environ 900 px de large convient : la conversation se range à côté du panneau. Si la page est trop serrée, zoomer en arrière (Ctrl + −) ;
   - Ctrl+Maj+R après une mise à jour de l'écran : Chrome garde sinon l'ancienne mise en page ;
   - « Nouvelle discussion », pour repartir de l'accueil et de ses quatre questions.

**Pendant**, rien d'autre sur le LLM : ni évaluation, ni autre client. Ils ralentiraient l'agent. Une question prend une trentaine de secondes, une question croisée jusqu'à quelques minutes : « Arrêter » la coupe.

**Après**, Ctrl+C dans les deux terminaux, puis libérer la carte. Les bases peuvent rester.

```bash
docker compose --profile models stop t2sql-llm t2sql-reranker t2sql-embedder
```

## Ce que montre l'écran

- **Au départ**, quatre questions proposées : le chiffre d'affaires de mars 2026, et trois questions de la directrice financière dans l'énoncé.
- **Sous la réponse, pendant le calcul**, le statut nomme ce que fait l'agent : « Recherche des tables de l'ERP… », « Lecture de la fiche de VTE_FACT… », « Vérification de la requête… », « Recherche de la réponse dans l'ERP… », puis « Rédaction de la réponse… ». En dessous, le nombre d'étapes et le temps écoulé, et le bouton « Voir le détail » ou « Masquer le détail ».
- **À la fin**, le bilan : « ✓ 4 étapes · 32,3 s · ERP ».
- **Si la réponse montre une requête qui n'a pas été exécutée**, un avertissement remplace la coche : « Aucune requête exécutée pour cette réponse : chiffre non vérifié. » C'est une seconde sécurité : l'agent écarte déjà ces réponses ([agent.md](agent.md#les-choix)). Un refus n'affiche pas de requête, donc pas d'avertissement.
- **La réponse n'affiche pas le SQL** : il est dans le panneau, onglet SQL. L'agent l'écrit toujours, et l'API l'envoie ; l'écran retire le bloc et son titre (`without_sql`). Une exception : avec l'avertissement ci-dessus, la requête reste dans la réponse, car l'onglet ne l'a pas.
- **Le panneau Détails** fait 380 px, la conversation 680 px. À partir de 1440 px de large, le panneau s'ouvre à côté de la conversation, qui ne bouge pas. En dessous, elle se centre dans la place qui reste. Sous 768 px, Chainlit ouvre le panneau en volet, par-dessus. Il a trois onglets :
  - **Étapes.** Chaque appel d'outil a son statut (✓, ou « ! » pour un refus), ce qu'il a fait (« Lire la fiche de VTE_FACT ») et sa durée. Une étape ouverte montre un résumé de la réponse de l'outil : le nombre de tables, la règle de l'ontologie que la requête reprend, les colonnes utiles, le résultat en tableau. La réponse brute est disponible à la demande. Pendant le calcul, la dernière ligne annonce l'outil en cours, en noir, et son statut, en bleu. Les étapes restent fermées : on ouvre celle qu'on veut.
  - **SQL.** Toutes les requêtes exécutées, dans l'ordre (une question croisée en a plusieurs), en couleurs, avec leur base, leur moteur et leur état (acceptée, refusée, erreur de la base). Les longues lignes défilent dans la boîte, à la souris ou avec les flèches du clavier. « Agrandir » élargit le panneau à 880 px, « Copier » copie la requête. Les requêtes refusées sont dessous, avec la raison du refus.
  - **Journal.** Ce que le serveur MCP inscrit dans `query_log` pour la question : l'heure, l'outil, le statut, le nombre de lignes et la durée. Ni résultats ni noms.
- **Le panneau s'ouvre à chaque question**, sauf si l'utilisateur l'a fermé : il reste alors fermé pour les questions suivantes, et « Voir le détail » le rouvre, sur la question choisie.
- **Arrêter** coupe la question en cours : la requête HTTP est fermée, et l'API arrête l'agent avec elle. Le statut dit « Arrêtée à 7,0 s », et les étapes déjà faites restent dans le panneau.
- **Si l'API ne répond pas**, l'écran le dit, avec la commande pour la lancer.

## Le format de `trace`

`trace` est un champ de la requête, faux par défaut. Avec `"stream": true, "trace": true`, le flux garde ses morceaux de texte au format OpenAI. Les étapes s'y intercalent en événements SSE nommés `step` :

```
data: {"choices": [{"delta": {"role": "assistant", "content": ""}}], ...}

event: step
data: {"type": "tool_call", "tool": "execute_sql"}

event: step
data: {"type": "tool_end", "tool": "execute_sql", "status": "success", "output": "{\"columns\": ...}", "truncated": false, "duration_s": 0.01}

data: {"choices": [{"delta": {"content": "Le chiffre"}}], ...}

data: [DONE]
```

| `type` | Quand | Champs |
|---|---|---|
| `thinking` | Le modèle commence un tour. | — |
| `tool_call` | Le nom d'un outil arrive dans le flux du modèle, avant ses arguments. | `tool` |
| `tool_start` | Les arguments sont complets, l'outil part. | `tool`, `input` |
| `tool_end` | L'outil a répondu. | `tool`, `status` (`success` ou `error`), `output` (20 000 caractères au plus), `truncated`, `duration_s` |

Un refus de `validate_sql` est une réponse normale (`success`, avec `"valid": false`). Un refus d'`execute_sql`, ou une erreur de la base, arrive en `error`, avec son message. Sans `trace`, le flux est exactement celui d'avant. Open WebUI et le SDK `openai` ne demandent pas les étapes et ne les reçoivent pas. Si on fait demander `trace` au SDK (`extra_body`), il ne les écarte pas : chaque étape devient un morceau dont `choices` vaut `None`, et la boucle habituelle `chunk.choices[0]` s'arrête sur une erreur (essayé avec openai 3.66). Il faut lire le flux soi-même, comme [demo/agent_client.py](../demo/agent_client.py).

Pour voir le flux :

```bash
curl -sN http://127.0.0.1:9000/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"stream": true, "trace": true, "messages": [{"role": "user", "content": "Quel est le chiffre d'\''affaires net facturé (HT) de mars 2026 ?"}]}'
```

## Les choix

| Choix | Pourquoi |
|---|---|
| **Chainlit, client de l'API** | L'API reste la seule entrée de l'agent : même prompt, mêmes règles, même journal que pour un client OpenAI. L'écran ne fait qu'afficher. |
| **`trace` optionnel** | Le flux OpenAI ne change pas pour les autres clients. Les étapes sont des événements SSE nommés, à part des morceaux de texte : un client qui les demande les lit sans toucher au reste. |
| **Un environnement à part, `demo/`** | Chainlit 2.12 exige `mcp<2`, et le serveur MCP est en mcp 2.3 (la même raison que pour l'[adaptateur MCP maison](agent.md#les-choix)). Comme l'écran ne parle qu'à l'API, il n'importe rien du projet. Il a son `pyproject.toml`, son `uv.lock` et ses tests. Il bloque aussi `opentelemetry-sdk<1.46` : `literalai`, une dépendance de Chainlit, charge `traceloop`, qui importe `LogExporter`, retiré d'OpenTelemetry 1.46. |
| **L'outil annoncé avant ses arguments** | Le nom de l'outil arrive dans le flux du modèle 0,4 à 1,7 s après le début de son tour. Ses arguments (le SQL) prennent ensuite environ 6,5 s. L'écran annonce donc l'outil pendant presque tout le tour. Pour `execute_sql`, la base est celle de la requête que `validate_sql` vient d'accepter. |
| **La durée d'une étape compte la réflexion du modèle** | De la fin de l'étape précédente à la réponse de l'outil, comme dans la maquette. Les outils répondent en moins de 0,1 s : le bilan du panneau le dit (« Les outils ont répondu en 36 ms au total : le reste du temps, le modèle réfléchit et écrit. »). |
| **Le journal reconstitué à partir des étapes** | L'écran ne lit pas `query_log` : il n'a accès qu'à l'API. L'onglet montre les appels que le serveur MCP journalise (`validate_sql`, `execute_sql`, `find_values`), avec les durées mesurées par l'API, aller-retour vers le serveur MCP compris. |
| **Pas de télémétrie** | Chainlit 2.12 n'en a plus. Le navigateur charge seulement des polices et KaTeX depuis des CDN publics. Aucune donnée ne part. |

Quelques particularités de Chainlit 2.12 et du flux ont demandé un contournement :

- **Chainlit ouvre lui-même le panneau** sur tout élément `side` qu'il connaît, avec le nom de l'élément pour titre. Le titre « Détails » est donc écrit en CSS. Le détail de la question précédente est retiré avant d'en montrer un autre, pour qu'ils ne s'empilent pas.
- **Un élément personnalisé est réévalué et remonté** à chaque mise à jour de ses props. L'onglet choisi et les étapes ouvertes sont donc gardés hors du composant (`window.__calorviaDetails`). Une fermeture du panneau par l'utilisateur se reconnaît à un composant qui ne revient pas, alors que sa question est toujours à l'écran.
- **À l'arrêt, Chainlit écrit « Task manually stopped. »**, en anglais et en dur. `on_stop` retire ce message : le statut dit déjà « Arrêtée à … ».
- **Un texte écrit avant un appel d'outil** (« Je les exécute. ») arrive dans le flux, collé au début de la réponse. L'écran le retire dès que l'outil est annoncé.
- **Le flux est lu jusqu'au bout**, même après `[DONE]`. En sortir laisserait les lecteurs de httpx ouverts, et ils seraient fermés plus tard dans une autre tâche, ce qu'anyio refuse.

## Les vérifications

Le 14 décembre 2026, avec le vrai LLM et le journal coupé : `query_log` est resté à 984 lignes.

- **L'API, par curl**, avec la question de mars. Les 17 étapes arrivent dans l'ordre, puis 342 morceaux de texte, puis `[DONE]` ; la réponse donne 13 599 646,63 €. Sans `trace`, aucune étape. Côté client, `list_tables` est annoncé à 0,5 s et `execute_sql` à 11,6 s. Le premier mot arrive à 18,3 s, la fin à 30,9 s.
- **L'écran, dans Chrome, piloté par Playwright** :
  - la question de mars, avec les trois onglets ;
  - le panneau fermé puis une question de suivi : il reste fermé, et « Voir le détail » rouvre la bonne question ;
  - un arrêt en cours de question ;
  - une question avec l'API éteinte.

  Aucune erreur dans la console ni dans les logs.
- **Arrêter coupe vraiment l'agent** : un client coupé en pleine question libère le slot de llama.cpp en moins de 0,5 s.
- **« Nouvelle discussion »** provoquait une erreur « Session not found » dans le log de Chainlit. `Details.jsx` signalait la fermeture du panneau avec la session qui venait de disparaître. Corrigé, puis vérifié avec une fausse API qui rejoue un flux enregistré, sans LLM.

Le 15 décembre 2026, la mise en page et l'onglet SQL, avec une fausse API qui rejoue deux réponses enregistrées :

- à 600, 900, 1120 et 1440 px de large, rien ne se chevauche, sauf le volet à 600 px ; à 1440 px, la conversation est à la même place qu'avant ;
- dans l'onglet SQL : le défilement à la souris et au clavier, « Copier », « Agrandir » puis « Réduire » ;
- `without_sql`, sur les 274 réponses gardées par l'évaluation : aucun bloc SQL ne reste.

## Les tests

| Fichier | Tests | Ce qu'il vérifie |
|---|---|---|
| [tests/test_steps.py](../tests/test_steps.py) | 8 | Les étapes tirées des événements de LangGraph, l'outil annoncé dès son nom, un refus et sa raison, une réponse longue coupée, le flux texte et étapes, le message de repli quand l'agent tourne en rond. |
| [tests/test_api.py](../tests/test_api.py) | 3 de plus | Le format d'un événement `step` ; les étapes avant le texte avec `trace` ; aucune étape sans lui. |
| [demo/tests/test_details.py](../demo/tests/test_details.py) | 31 | La question de mars avec ses temps réels : les libellés, les durées, les résumés (règle de l'ontologie, colonnes utiles, résultat en français), le SQL mis en forme, le journal, le bilan, un refus corrigé, un arrêt, l'avertissement d'une requête jamais exécutée, les requêtes d'une question croisée, les couleurs du SQL, la réponse affichée sans son SQL. |
| [demo/tests/test_agent_client.py](../demo/tests/test_agent_client.py) | 5 | La lecture du flux SSE, la question envoyée avec `stream` et `trace`, une erreur de l'API, l'API éteinte, un flux coupé avant `[DONE]`. |

Aucun ne demande le LLM. Les tests de `demo/` se lancent dans son environnement : `cd demo && uv run pytest`.

## Ce qui reste à faire

- **La phrase « En clair »** au-dessus du SQL, prévue par la maquette. L'argument `question` d'`execute_sql` recopie la question de l'utilisateur et ne décrit pas la requête. Il faudrait que l'agent l'écrive, par un nouvel argument de l'outil, ou un appel de plus au modèle.
- **Le CSS dépend du front de Chainlit 2.12** : ses classes, `#side-view-title`, `[data-panel]`. `uv.lock` fixe la version. Une mise à jour de Chainlit demande de revérifier le panneau.
- **Le thème clair seulement**, et un écran d'ordinateur : sous 768 px, Chainlit remplace le panneau par un volet. Il s'affiche bien à 600 px, sans le bouton « Agrandir », mais n'a pas été essayé sur un vrai téléphone.
