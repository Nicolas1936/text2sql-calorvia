# Les modèles locaux

L'[énoncé](../projet_text2sql_enonce.md) l'exige : aucune donnée de Calorvia ne part vers un service en ligne, tous les modèles tournent en local. Le projet sert donc trois modèles avec docker compose, dans le profil `models` : un LLM, un modèle d'embeddings et un reranker. auto-ontology s'en sert pour construire l'ontologie (étape 3), puis l'agent s'en servira (étape 4).

## Les trois services

| Service | Modèle | Serveur | Port | API | Mémoire de la carte |
|---|---|---|---|---|---|
| `t2sql-embedder` | BGE-M3 | vLLM 0.34.0 | 8001 | `POST /v1/embeddings`, vecteurs de 1 024 dimensions | 1,6 Go |
| `t2sql-reranker` | BGE-Reranker-v2-M3 | vLLM 0.34.0 | 8002 | `POST /v1/rerank` | 1,6 Go |
| `t2sql-llm` | Qwen 3.8 27B, GGUF 4 bits (17 Go) | llama.cpp, build 12464 | 8000 | `POST /v1/chat/completions`, modèle `qwen3.8-27b` | 17,8 Go |

Mesuré le 7 décembre 2026 sur une NVIDIA RTX PRO 4000 Blackwell de 24 Go : 22,3 Go utilisés avec les trois modèles, dont 1,3 Go pour le bureau.

**Le juge de l'évaluation.** `t2sql-judge` sert Gemma 4 26B-A4B (GGUF 4 bits, llama.cpp build 12464) sur le port 8003, sous le nom `gemma-4-26b`, dans son propre profil, `judge`. C'est un autre modèle que celui de l'agent, pour qu'un modèle ne se note pas lui-même. Il ne tient pas sur la carte avec le LLM : on arrête l'un avant de démarrer l'autre ([commandes](evaluation.md#reproduire)).

Les poids sont lus en lecture seule dans le dossier `MODELS_DIR` du `.env`. C'est le même dossier que celui du projet calorvia_rag : rien n'est copié. Il doit contenir :

```
qwen3.8-27b/llama/Qwen3.8-27B-UD-Q4_K_XL.gguf
gemma4-26b-a4b/llama/gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf   (le juge)
rag/embedder/bge-m3/
rag/reranker/bge-reranker-v2-m3/
```

Pour que Docker accède à la carte, il faut le NVIDIA Container Toolkit.

## Démarrer, vérifier, arrêter

`docker compose up -d` ne lance que les bases : les tests et le serveur MCP n'ont pas besoin des modèles, et la carte reste libre. Pour les modèles :

```bash
docker compose --profile models up -d --wait t2sql-llm
```

Demander le LLM suffit : il dépend du reranker, qui dépend de l'embedder (`depends_on` avec `condition: service_healthy`). Ils démarrent donc l'un après l'autre. C'est voulu : au démarrage, vLLM mesure la mémoire libre de la carte pour réserver sa part, et llama.cpp y place autant de couches que possible. Deux serveurs qui chargent en même temps fausseraient la mesure l'un de l'autre. `--wait` rend la main quand le LLM répond, après quelques minutes. Avant, un `curl` reçoit une réponse vide.

Vérifier :

```bash
docker compose --profile models ps
curl -s http://localhost:8000/v1/models
```

Les trois services doivent être `healthy`, et le LLM doit s'appeler `qwen3.8-27b`.

Arrêter les modèles pour libérer la carte, sans toucher aux bases :

```bash
docker compose --profile models stop t2sql-llm t2sql-reranker t2sql-embedder
```

## Jamais en même temps que les modèles du RAG

Le projet calorvia_rag sert les mêmes modèles sur les mêmes ports (8000 à 8002). Les deux piles ne tiennent pas ensemble sur 24 Go. Avant de démarrer l'une, arrêtez l'autre, et vérifiez avec `docker ps` et `nvidia-smi`. Les conteneurs ont des noms différents (`t2sql-…` ici) : Docker refuse deux conteneurs du même nom, même arrêtés.

## Les choix, et ce qui les justifie

### La sortie structurée fonctionne

auto-ontology demande ses réponses avec `response_format` et un schéma JSON. llama.cpp force alors la réponse à suivre le schéma. Testé avec un schéma `{name, synonyms}` : la réponse est un JSON valide, avec ou sans réflexion.

### La réflexion de Qwen est coupée (`--reasoning off`)

Qwen « réfléchit » avant de répondre, sauf si on le lui interdit. Pour un serveur local, auto-ontology ne coupe pas la réflexion lui-même : c'est le serveur qui décide.

| Même question, même schéma | Avec réflexion | Sans réflexion |
|---|---|---|
| Réponse | « Facture de vente » + 2 synonymes | La même |
| Tokens générés | 236 (dont la réflexion, en anglais) | 44 |
| Durée | 9 à 14 s | 1,9 s |

La compilation de l'ontologie fait des centaines d'appels, pour nommer et décrire des tables et des colonnes. Sans réflexion, elle va environ 5 fois plus vite pour la même réponse. Comparer les deux versions de l'ontologie sera une expérience de l'étape 5. Pour l'agent qui écrit le SQL (étape 4), la question se posera à nouveau.

### L'adresse du reranker doit finir par `/v1/rerank`

auto-ontology choisit le format de la requête d'après la fin de l'adresse (`auto_ontology/utils/rerank.py`). Avec `/rerank`, il envoie `{"query", "documents", "top_n"}` : le format de vLLM. Avec toute autre adresse, il ajoute `/v1/ranking` et envoie le format de NVIDIA, que vLLM ne connaît pas (404, vérifié). Il faut donc l'adresse complète : `http://…:8002/v1/rerank`.

Les scores de bge-reranker sont petits (0,094 pour le bon document, 0,0 pour l'autre dans notre test). Ce n'est pas un problème : auto-ontology s'en sert seulement pour trier les candidats.

### La température est fixée à 0 (`--temp 0`)

Le fichier du modèle apporte ses propres réglages par défaut, que llama.cpp applique : température 1,0, top-k 20, top-p 0,95 (lus sur `http://localhost:8000/props`). Une requête qui n'envoie pas de `temperature` recevait donc 1,0. C'est le cas d'auto-ontology : son code demande 0 à chaque appel, mais avec un modèle préfixé `openai/`, son client n'envoie pas la valeur.

| Même question, même schéma, 4 essais | Température 1,0 | Température 0 |
|---|---|---|
| Nom | « Facture de vente » 3 fois, « Facture de Vente » 1 fois | « Facture de vente » 4 fois |
| Synonymes | 4 paires différentes | La même paire 4 fois |

`--temp 0` ne change que la valeur par défaut : une requête qui envoie sa propre température la garde. Les réponses deviennent répétables, ce qui permettra de comparer deux versions de l'ontologie à l'étape 5.

À surveiller : pour Qwen 3, l'éditeur déconseille la température 0 en mode réflexion, où les longues réponses peuvent tourner en boucle. Ici la réflexion est coupée et les réponses d'auto-ontology sont courtes, mais une réponse qui se répète sans fin serait le signe de revoir ce choix.

### Des versions fixées

Les images sont désignées par leur version, `vllm/vllm-openai:v0.34.0` et `ghcr.io/ggml-org/llama.cpp:server-cuda-b12464`, et non par `latest`, qui change à chaque nouvelle version. Les deux étiquettes existent sur les registres publics.

## Limites

- **Pas d'authentification.** Les ports 8000 à 8002 sont ouverts sur toutes les interfaces de la machine, comme ceux des bases. Sur un réseau partagé, il faudrait les limiter à `127.0.0.1`.
- **24 Go, c'est juste.** llama.cpp garde 512 Mo de marge (`--fit-target 512`), et les couches du LLM qui ne tiennent pas sur la carte tournent sur le processeur, plus lentement. Un contexte plus long, ou un quatrième modèle, ne tiendrait pas.
- **La première requête est lente** après un démarrage : 5 s pour lire une question de 76 tokens, contre 0,2 s pour la requête suivante.
