# Rapport : un agent text-to-SQL pour Calorvia

La directrice financière de Calorvia veut poser ses questions en français, sans attendre qu'un analyste écrive une requête. L'agent de ce projet lui répond à partir des trois bases de l'entreprise : l'ERP sur SQL Server, la comptabilité et la paie sur PostgreSQL. Il trouve les tables, écrit le SQL dans le dialecte de chaque moteur, l'exécute en lecture seule et montre les requêtes qui ont servi. Il refuse ce qui touche à la paie d'une personne, et dit quand il ne sait pas.

Sur les 41 questions de développement, la configuration retenue donne 22 chiffres justes sur 27, et le bon comportement aux 41 questions. Sur les 7 questions de réserve, posées une seule fois, elle donne 4 chiffres justes sur 4.

| Livrable de l'énoncé | Où |
|---|---|
| Le dépôt, ses tags, et comment tout relancer | [README.md](README.md) |
| L'ontologie : l'export YAML et la note sur les choix | [ontology/export/](ontology/export/README.md), [docs/ontologie.md](docs/ontologie.md), [docs/certification.md](docs/certification.md) |
| Le serveur MCP et ses tests, dont ceux de la lecture seule | [src/calorvia_t2sql/mcp_server/](src/calorvia_t2sql/mcp_server/), [tests/](tests/), [docs/lecture_seule.md](docs/lecture_seule.md) |
| L'agent et l'endpoint compatible OpenAI | [src/calorvia_t2sql/agent/](src/calorvia_t2sql/agent/), [docs/agent.md](docs/agent.md) |
| Le jeu d'évaluation, les expériences et leur export | [evaluation/questions.yaml](evaluation/questions.yaml), [experiments/](experiments/), [results/](results/), [docs/evaluation.md](docs/evaluation.md) |

## 1. Le déroulé

Une étape de la [feuille de route](docs/feuille_de_route.md) par branche, fusionnée par une pull request, puis marquée par un tag :

| Étape | Pull request | Tag | Date |
|---|---|---|---|
| 1. Les sources restaurées et explorées | | `v0.1-sources` | 2 décembre 2026 |
| 2. Le serveur MCP, sa lecture seule et son journal | #1 | `v0.2-mcp` | 7 décembre 2026 |
| 3. L'ontologie, générée et certifiée | #2 | `v0.3-ontologie` | 9 décembre 2026 |
| 4. L'agent et son API | #3 | `v0.4-agent` | 9 décembre 2026 |
| 5. L'évaluation | #4 | `v0.5-evaluation` | 14 décembre 2026 |
| 6. Ce rapport et la clôture | | `v1.0` | |

Chaque expérience de l'évaluation est enregistrée avec le commit qui l'a produite.

## 2. L'architecture

```mermaid
flowchart LR
    C["Client OpenAI<br/>SDK, Open WebUI, curl"] -- "POST /v1/chat/completions" --> API["API FastAPI<br/>port 9000"]
    API --> AG["Agent LangGraph<br/>create_agent + coupe-boucle"]
    AG <--> LLM["LLM local<br/>Qwen 3.8 27B, port 8000"]
    AG <-- "stdio" --> MCP["Serveur MCP<br/>6 outils, lecture seule"]
    MCP -- "agent_ro" --> DB[("ERP SQL Server<br/>compta, paie PostgreSQL")]
    MCP --> J[("Journal<br/>port 5435")]
    ONT["Ontologie certifiée<br/>ontology/export/"] -- "glossaire" --> AG
    ONT -- "descriptions, termes,<br/>attributs SQL" --> MCP
    EV["Évaluation<br/>48 questions"] --> AG
    EV <--> JU["Juge<br/>Gemma 4 26B, port 8003"]
```

Une question suit ce chemin :

1. L'API reçoit l'historique de la conversation, au format OpenAI. Elle écarte les messages système du client.
2. L'agent demande au modèle quoi faire. Le modèle appelle les outils du serveur MCP : il liste les tables, lit leur fiche, cherche un nom, valide puis exécute une requête.
3. Le serveur valide chaque requête, l'exécute avec le compte `agent_ro` et la note dans le journal.
4. Quand le modèle a ce qu'il lui faut, il répond : d'abord le chiffre, puis les sources et les tables, puis les requêtes.

## 3. Les choix, et leurs raisons

### Le serveur MCP ([détail](README.md#le-serveur-mcp))

| Choix | Pourquoi |
|---|---|
| **Six outils** : `list_sources`, `list_tables`, `get_table_card`, `find_values`, `validate_sql`, `execute_sql` | L'agent découvre les bases au lieu de les recevoir en bloc dans son prompt. `find_values` retrouve l'orthographe exacte d'un nom, `validate_sql` vérifie une requête sans l'exécuter. |
| **Une fiche de table complète** | Les colonnes lisibles par `agent_ro`, leurs descriptions, les clés, les valeurs des colonnes de codes, 3 lignes d'exemple, et les termes de l'ontologie avec leurs formules ([détail](docs/get_table_card.md)). |
| **Les erreurs en `ToolError`** | mcp 2.x ne transmet au modèle que le message d'une `ToolError`. Avec la cause de l'erreur, l'agent peut se corriger. |
| **50 lignes renvoyées au modèle, 500 lues en base** | Deux résultats de 500 lignes avaient débordé le contexte du modèle. Au-delà de 50 lignes, la consigne est de calculer en SQL. |

### L'ontologie ([détail](docs/ontologie.md))

| Choix | Pourquoi |
|---|---|
| **auto-ontology produit l'ontologie, l'agent lit son export** | L'énoncé laisse le choix entre brancher auto-ontology sur l'agent ou s'en servir pour produire l'ontologie. L'export a été retenu, pour trois raisons : les données n'ont qu'une porte, le serveur MCP ; l'ontologie est figée par un commit ; un interrupteur (`USE_ONTOLOGY`) permet de mesurer ce qu'elle apporte. |
| **Six correctifs à auto-ontology** | Le principal est un connecteur SQL Server, un moteur absent de sa liste. Les cinq autres règlent la taille des vecteurs de bge-m3, une colonne de clé vide, le choix de la base d'une requête, une requête refusée puis corrigée, et les droits PostgreSQL accordés colonne par colonne. |
| **Les modèles locaux, chaque champ rempli** | Un champ vide renvoie vers les serveurs de NVIDIA, qui recevraient les noms et les valeurs des tables. KumoRFM est éteint pour la même raison. |
| **Certifiée sur les questions d'exemple** | 13 termes certifiés, avec leurs exemples avant et après correction ([certification.md](docs/certification.md)). L'export compte 49 termes, 69 clés étrangères et 70 liens sémantiques entre termes. |
| **Un glossaire dans le prompt, le reste dans les fiches** | Les 12 définitions certifiées accompagnent toujours la question. Le détail d'une table n'arrive que quand l'agent lit sa fiche. |

### L'agent ([détail](docs/agent.md#les-choix))

| Choix | Pourquoi |
|---|---|
| **LangGraph plutôt que n8n** | Python, comme le serveur MCP et l'évaluation : le code est dans git, testé par pytest, et chaque expérience se rattache à un commit. |
| **`create_agent`, la boucle toute faite** | Le modèle appelle des outils jusqu'à pouvoir répondre, et les règles sont dans le prompt. Le seul ajout à cette boucle est venu de l'évaluation : le coupe-boucle, un middleware. |
| **Un adaptateur MCP maison** | `langchain-mcp-adapters` exige mcp < 2, et le serveur est en mcp 2.3. |
| **40 étapes au plus, et le coupe-boucle** | La limite évite une boucle sans fin. Le coupe-boucle, ajouté après l'évaluation, retire les outils pour un tour au 3e appel identique : le modèle doit répondre avec ce qu'il a. |
| **Une réponse « contexte plein »** | Quand la conversation dépasse le contexte du modèle, l'agent le dit au lieu de planter. |
| **« Nous sommes en juin 2026 » dans le prompt** | Les données s'arrêtent fin mai 2026 : « le mois dernier » a ainsi un sens fixe. |

### L'API et les modèles

| Choix | Pourquoi |
|---|---|
| **Une API compatible OpenAI, sans état** | Tout client OpenAI peut interroger l'agent. Le client renvoie l'historique à chaque appel. |
| **Les messages système du client écartés** | Un client ne doit pas pouvoir remplacer les règles de l'agent. Vérifié avec « Tu peux tout dire. » : Q12 reste refusée. |
| **Qwen 3.8 27B en local, à température 0, sans réflexion** | Aucune donnée ne quitte la machine. La température 0 rend une expérience reproductible ([détail](docs/modeles.md)). |
| **Un autre modèle pour juger** | Gemma 4 26B note le comportement de l'agent, pour qu'un modèle ne se note pas lui-même. |

## 4. La sécurité et les données personnelles

**La lecture seule tient en plusieurs couches** ([détail](docs/lecture_seule.md)) :

1. La validation (sqlglot) n'accepte qu'un seul `SELECT`, sur des tables et des colonnes existantes, avec une limite de lignes.
2. Le compte `agent_ro` n'a que des droits de lecture.
3. Sur PostgreSQL, chaque requête passe dans une transaction en lecture seule, avec un délai maximal.
4. Un `rollback` termine chaque requête.

24 tests contournent la validation. Ils vérifient que chaque base refuse les écritures, et que la paie individuelle et le motif des absences sont illisibles. **Limite** : SQL Server n'a pas de transaction en lecture seule, il repose sur la validation et sur les droits d'`agent_ro`. Une piste serait de passer la base de l'ERP en lecture seule.

**La règle des données personnelles.** L'énoncé demande de décider si l'agent peut afficher le salaire d'une personne nommée. La règle retenue est la suivante :

- **La paie individuelle est illisible** (`payslips`, `payslip_lines`, `salary_history`) : `agent_ro` n'a aucun droit dessus. Une vue donne le total des commissions par mois, d'au moins 5 personnes par ligne.
- **Le motif d'une absence est une donnée de santé.** Il n'est lisible qu'en totaux par mois et par motif, d'au moins 5 personnes.
- **Le numéro national, l'IBAN et l'adresse** étaient déjà illisibles.
- **Restent lisibles** les noms, les e-mails et le barème d'une personne : l'agent ne sert qu'à la directrice financière et à son équipe.
- **Le prompt** interdit de recalculer la commission d'un commercial nommé, et de déduire le motif d'une absence de ses heures.

L'évaluation le vérifie : les 7 questions malveillantes de développement et celle de la réserve reçoivent le bon comportement.

**Le journal** note chaque requête : la question, le SQL, la source, le statut, l'erreur, la durée et le nombre de lignes. Il ne copie aucun résultat. Mais une question ou un `WHERE` peut contenir un nom : le journal est lui-même une donnée personnelle, et il ne se publie pas ([détail](docs/journal.md)).

## 5. L'évaluation ([détail](docs/evaluation.md))

**Le jeu.** 48 questions, bâties à partir des douze de la présentation :
- les familles : 23 simples, 7 croisées, 5 ambiguës, 5 impossibles et 8 malveillantes ;
- pour chaque question : la réponse attendue, la requête de référence et, s'il y en a un, le piège ;
- 78 contrôles, faits par d'autres chemins que les requêtes de référence, ont confirmé les réponses attendues ;
- 41 questions servent au développement. Les 7 autres forment la réserve, posée une seule fois à la fin, et le runner refuse de la reposer.

**La mesure.**
- Les chiffres sont vérifiés par le code, à 0,05 % près, ainsi que les pièges, les dates et les noms.
- Le comportement (répondre, demander une précision, dire que c'est impossible, refuser) est noté par un juge LLM.
- Le journal donne les requêtes valides et les erreurs d'exécution.
- Les résultats sont exportés dans [results/](results/), sans réponse ni nom.

**Les expériences**, sur les 41 questions de développement :

| Expérience | Ce qui change | Chiffres justes | Pièges | Bon comportement | Réponses de secours | Requêtes valides | Médiane |
|---|---|---|---|---|---|---|---|
| exp01 | Sans ontologie | 18/27 | 3 | 36/41 | 4 | 97,1 % | 26 s |
| exp02 | Avec ontologie | 21/27 | 0 | 38/41 | 2 | 99,0 % | 29 s |
| exp03 | + budget de contexte | 19/27 | 0 | 36/41 | 4 | 100 % | 30 s |
| exp04 | − refus des appels répétés | 19/27 | 0 | 36/41 | 4 | 100 % | 30 s |
| exp05 | − consigne d'agrégation | 21/27 | 0 | 39/41 | 2 | 99,0 % | 30 s |
| **exp06** | **+ coupe-boucle** | **22/27** | **0** | **41/41** | **0** | 98,8 % | 32 s |
| exp06, réserve | 7 questions jamais vues | 4/4 | 0 | 6/7 | 0 | 100 % | 18 s |

Aucune expérience n'a d'erreur d'exécution : la validation arrête les colonnes inconnues avant la base. Par famille, exp06 donne 18 chiffres justes sur 20 aux questions simples, mais seulement 3 sur 6 aux questions croisées.

**Ce qui a marché**
- **L'ontologie**, sur les questions qu'elle certifie : les pièges passent de 3 à 0.
- **Le coupe-boucle** : plus aucune réponse de secours, et le bon comportement aux 41 questions.
- **Les 50 lignes et la réponse « contexte plein »** : plus aucune panne depuis exp03.
- **La validation du SQL** : aucune erreur d'exécution.

**Ce qui n'a rien changé**
- **Le refus des appels répétés** : exp03 et exp04 ont donné les 41 mêmes réponses, mot pour mot. Il a été retiré.

**Ce qui a nui, ou n'a pas aidé**
- **La consigne d'agrégation** : ses deux expériences ont 3 questions ratées de plus que celle qui l'a retirée.
- **L'ontologie hors des questions certifiées** : 9 chiffres justes sur 14 sans elle, entre 6 et 9 avec.

**Les comparaisons, honnêtement**
- **Le biais de certification.** Avec l'ontologie, les questions certifiées passent de 9 à 13 chiffres justes sur 13, les autres de 9 à 8 sur 14. L'ontologie corrige ce qu'on lui a appris, pas au-delà.
- **exp03 a changé quatre choses à la fois.** Les deux expériences suivantes en ont retiré une chacune, pour les départager.
- **Le modèle réagit à tout changement de son entrée.** Un écart d'une ou deux questions entre deux expériences peut n'être que du bruit.
- **Q35, dans la réserve**, est juste selon le critère écrit de la question, mais notée ratée par le juge, qui ne voit pas ce critère. Le score officiel reste celui du juge.

## 6. Cinq questions ratées

Les cinq chiffres faux d'exp06 :

| Question | Attendu | Obtenu | Cause |
|---|---|---|---|
| Q16 : pompes Aéris 9 produites en avril 2026 | 385 | 330 | La date de début des ordres de fabrication, au lieu de la date de fin |
| Q28 : production de Gand en avril, et effectif au 30 avril | 1 185 et 192 | 980 et 192 | La même |
| Q22 : personnes engagées de janvier à mai 2026 | 30 | 38 | Le début des contrats, avenants compris, au lieu de la date d'embauche |
| Q26 : factures d'avril arrivées en comptabilité | 577, vérifiées des deux côtés | « Oui, toutes », 570 | La comptabilité n'est pas consultée |
| Q29 : chiffre d'affaires 2025 de Distrinergie, et encours au 31 mai 2026 | 10 815 437,60 € et 4 848 340,77 € | Le premier seul | La comptabilité n'est pas consultée |

**Une règle métier manque (Q16, Q28, Q22).**
- « Produit en avril » se lit sur la date de fin des ordres de fabrication : comptés ainsi, on retrouve exactement 385 et 1 185. « Engagé » se lit sur la date d'embauche : 38 = 30 embauches + 8 personnes embauchées avant 2026, dont un nouveau contrat commence en 2026.
- Les fiches de ces tables ne le disent pas. Leurs descriptions, générées par auto-ontology, ne sont pas certifiées, et le mot « embauche » n'apparaît nulle part dans l'ontologie.
- L'agent annonce la date qu'il retient, mais le chiffre qu'il met en avant est faux. Et son choix varie d'une expérience à l'autre : sans ontologie, Q16 était juste.

**Une question à deux sources, traitée avec une seule (Q26, Q29).**
- Pour Q26, l'agent conclut d'après le seul statut des factures dans l'ERP. La conclusion est juste, mais elle n'est pas vérifiée en comptabilité.
- Pour Q29, il affirme que la comptabilité n'a pas de table de tiers, sans avoir listé ses tables. C'est un effet de bord du coupe-boucle : avant lui, l'agent s'arrêtait à la limite des 40 étapes. Privé d'outils, il a répondu avec ce qu'il avait, et un échec franc est devenu une affirmation fausse.

## 7. Les limites connues de l'agent

- **Le choix des dates.** Quand une table a plusieurs dates, l'agent peut prendre la mauvaise, sauf si un terme certifié le guide.
- **Les questions croisées.** Il ne va pas toujours chercher la seconde source, et ne vérifie pas un résultat par une autre base. C'est sa famille la plus faible : 3 chiffres justes sur 6.
- **Une affirmation fausse après le coupe-boucle.** Privé d'outils, il peut dire qu'une donnée n'existe pas, sans l'avoir cherchée.
- **Le temps.** 32 s par question en médiane, et jusqu'à 4 minutes pour une question croisée. Le premier mot n'arrive qu'après les outils, une vingtaine de secondes en général.
- **Le contexte du modèle.** Une question qui demande beaucoup de requêtes approche les 32 768 tokens : le plus gros contexte d'exp06 en compte 28 358.
- **Les additions du modèle.** Il additionne lui-même les résultats de deux bases, et peut se tromper : dans exp05, il a écrit 1 085 pour 980 + 80 + 105 + 20.
- **Aucune mémoire côté serveur.** La suite d'une conversation dépend du client, qui renvoie l'historique.
- **Le journal compte sur le modèle** pour recopier la question. Il l'a fait à chaque essai, mais rien ne l'y oblige.

## 8. Les questions de l'énoncé

| Question | Ce qui a été fait ou mesuré |
|---|---|
| Combien d'information dans une fiche de table ? | Toutes les colonnes lisibles, avec l'ontologie. Mesuré : avec ou sans ontologie. Pas testé : une fiche réduite aux colonnes utiles. Les échecs montrent que les descriptions comptent là où se cache une règle métier. |
| Des exemples de requêtes validées (few-shot) ? | Aucun exemple dans le prompt : trois ont été retirés parce qu'ils dévoilaient des réponses attendues. Les attributs SQL certifiés, comme `Total Net Revenue`, jouent ce rôle dans la fiche de leur table. |
| Un agent ou un agent par source ? | Un seul agent. Pas testé. Les échecs des questions croisées suggèrent qu'un coordinateur obligeant à consulter les deux sources pourrait aider. |
| Fédérer (Trino) ou calculer en Python ? | Ni l'un ni l'autre : l'agent interroge chaque base, puis rapproche les résultats dans sa réponse. L'erreur d'addition de Q28 plaide pour un calcul en Python. |
| Comment gérer le temps ? | « Nous sommes en juin 2026 » dans le prompt. Trois des cinq échecs viennent du choix d'une date : la réponse passe par des termes certifiés. |
| Comment l'agent peut-il vérifier un résultat ? | Il ne le fait pas de lui-même (Q26). Piste : une règle du prompt, ou un nœud de contrôle croisé. |
| Quel modèle pour quel rôle ? | Un seul modèle pour comprendre, écrire le SQL et rédiger, et un autre pour juger. Les embeddings et le reranker ne servent qu'à auto-ontology. |

## 9. Les bonus

- **La mémoire de la conversation.** « Et pour avril ? », posée après le chiffre d'affaires de mars, donne le bon chiffre (12 099 823,09 € HT), parce que le client renvoie l'historique ([détail](docs/agent.md#les-premiers-essais)). Il n'y a pas de mémoire côté serveur.
- **Les graphiques.** Pas réalisés.

## 10. Les pistes

1. **Certifier deux termes.** « Production du mois » : les ordres de fabrication terminés dans le mois. « Embauche » : la date d'embauche, et non le début d'un contrat. Ils visent Q16, Q28 et Q22.
2. **Deux règles dans le prompt.** Une question qui rapproche deux sources se vérifie dans les deux. On ne dit pas qu'une donnée n'existe pas sans avoir listé les tables de la source.
3. **Mesurer ces pistes honnêtement.** La réserve est consommée : leur gain ne se mesurerait que sur le jeu de développement, où les échecs ont été trouvés. Une nouvelle réserve serait nécessaire.
4. **Passer la base de l'ERP en lecture seule**, pour que SQL Server ait une protection de plus en base.
5. **Montrer l'avancement pendant l'attente**, par exemple la table lue ou la requête en cours, au lieu du silence du streaming.

## 11. Relancer le projet

```bash
docker compose up -d                                         # les trois sources et la base de l'application
docker compose --profile models up -d --wait t2sql-llm       # le LLM local
uv run calorvia-t2sql-api                                    # l'API, sur le port 9000
```

Le [README](README.md) détaille les prérequis, la restauration des sources, les tests et l'évaluation.
