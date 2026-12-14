# Feuille de route

Un agent reçoit une question en français, écrit du SQL, l'exécute sur la bonne base et répond. Le serveur MCP est la porte d'entrée sécurisée vers les bases : l'agent ne les touche jamais directement.

```
Question -> Agent (LLM) -> Serveur MCP -> Bases (ERP, compta, paie)
                 ^              ^
            ontologie     validation + lecture seule
```

Cocher une case dans le même commit que le code correspondant.

## Étape 1 : les sources (tag `v0.1-sources`)

- [X] Docker : ERP (SQL Server), compta et paie (PostgreSQL)
- [X] Compte `agent_ro` en lecture seule
- [X] Les 12 questions de la présentation vérifiées (`explore/questions.py`, `explore/notes.md`)
- [X] Configuration avec pydantic-settings, un seul `.env` à la racine

## Étape 2 : le serveur MCP (tag `v0.2-mcp`, branche `feat/mcp`)

- [X] `list_sources` : les sources et leur dialecte
- [X] `list_tables` : les tables d'une source et leur nombre de lignes
- [X] `validation.py` : un seul `SELECT`, pas de `INTO`, tables et colonnes existantes, limite de lignes (sqlglot)
- [X] `validate_sql` : vérifier une requête sans l'exécuter, avec des messages qui aident l'agent à corriger ([détail](validate_sql.md))
- [X] `execute_sql` : lecture seule, timeout, plafond de lignes (timeouts vérifiés sur PostgreSQL et SQL Server)
- [X] `get_table_card` : colonnes, types, clés primaire et étrangères, nombre de lignes, valeurs des colonnes de codes et exemples d'une table ([détail](get_table_card.md))
- [X] `find_values` : chercher une valeur dans les colonnes texte, sans tenir compte de la casse ([détail](find_values.md))
- [X] `journal.py` : journaliser chaque requête (question, SQL, source, durée, nombre de lignes, erreur) dans la base de l'application (PostgreSQL 17 + pgvector, port 5435) ([détail](journal.md))
- [X] Tests de la validation : `test_validation.py` (35 tests)
- [X] Tests de la lecture seule : `test_readonly.py` (15 tests, une écriture doit être refusée même si la validation est contournée, [détail](lecture_seule.md))
- [X] Tests du journal : `test_journal.py` (5 tests)
- [X] Tests de `get_table_card` : `test_table_card.py` (14 tests)
- [X] Décider la règle des données personnelles : pour l'instant, aucune rémunération individuelle, seulement des totaux (7 décembre 2026, à revoir)
- [X] L'appliquer dans la base : `agent_ro` ne lit plus `payslips`, `payslip_lines` ni `salary_history` (8 décembre 2026, 3 tests de plus dans `test_readonly.py`, [détail](lecture_seule.md#la-paie-individuelle-illisible-3-tests))
- [X] Pull request `feat/mcp` vers `main`, puis tag `v0.2-mcp`

## Étape 3 : l'ontologie (tag `v0.3-ontologie`)

Le sens métier des bases, pour que l'agent ne se trompe pas sur les pièges (avoirs positifs, écriture d'affectation du résultat, site via `departments.site_code`, définition de l'EBITDA...).

- [X] Modèles locaux dans docker compose (profil `models`) : Qwen 3.8 27B (llama.cpp), bge-m3 et bge-reranker (vLLM), réflexion coupée ([détail](modeles.md))
- [X] Partir de `explore/notes.md` : les réponses attendues et les pièges des 12 questions
- [X] Générer l'ontologie avec l'outil d'auto-ontologie NVIDIA (traiter le cas SQL Server et les droits partiels sur les colonnes) : auto-ontology v1.3.0, six correctifs ([détail](ontologie.md))
- [X] Relire et corriger à la main : Q1 à Q11, Q12b et Q9b vérifiées (Q12 exclue), 12 définitions de glossaire, 40 colonnes certifiées, 9 termes de l'ERP renommés ([détail](certification.md))
- [X] Q12 en version anonyme (Q12b) : le total des commissions par une vue d'au moins 5 personnes, lue par `agent_ro` et par le serveur MCP, certifiée ([détail](certification.md#q12b--le-total-des-commissions-de-mars-2026))
- [X] Exporter l'ontologie certifiée et la relire : YAML Apache Ossie et auto-ontology, glossaire ([`ontology/export/`](../ontology/export/README.md))
- [X] Pull request `feat/ontologie` vers `main`, puis tag `v0.3-ontologie`

## Étape 4 : l'agent (tag `v0.4-agent`)

- [X] Compléter la règle des données personnelles avant de brancher l'agent (9 décembre 2026, pour la directrice financière et son équipe) : le motif des absences, donnée de santé, seulement en totaux par la vue `absence_monthly_totals` (4 tests de plus dans `test_readonly.py`, [détail](lecture_seule.md#les-absences-de-santé-par-une-vue-4-tests)) ; Q9 refusée, Q9b ajoutée. Le barème d'une personne et les lignes d'exemple de `get_table_card` restent lisibles
- [X] Journaliser `find_values` : question, valeur/table recherchées, statut, erreurs, durée et nombre de colonnes correspondantes ([détail](journal.md))
- [X] Donner à l'agent les termes de l'ontologie liés à une table, comme le demande l'énoncé (case déplacée de l'étape 3) : dans `get_table_card`, lus dans l'export certifié, avec leurs attributs SQL et la description des colonnes ; l'ERP, sans commentaire en base, gagne 230 descriptions ([détail](get_table_card.md#lontologie-dans-la-fiche))
- [X] Agent LangGraph (`create_agent`, 9 décembre 2026) : choisir la source, écrire le SQL, appeler les outils MCP, corriger après une erreur, rédiger la réponse ; refuser de recalculer la paie d'une personne (la commission d'un commercial nommé : Q12, refusée au premier essai). Adaptateur MCP maison (mcp 2.3), erreurs des outils transmises en `ToolError` ([détail](agent.md))
- [X] API compatible OpenAI (port 9000), comme le demande l'énoncé : `/v1/models` et `/v1/chat/completions`, avec ou sans streaming ([détail](agent.md#lancer-lagent))
- [X] Pull request `feat/agent` vers `main`, puis tag `v0.4-agent`

## Étape 5 : l'évaluation

- [X] Jeu d'au moins 40 questions avec réponses attendues (les 12 questions en sont la base) : 48 questions en cinq familles (9 décembre 2026), avec la requête de référence et le piège ; 41 de développement, 7 de réserve ; 78 contrôles de contre-vérification, tous justes ([détail](evaluation.md#le-jeu-dévaluation))
- [X] Script qui passe les questions à l'agent et compte les bonnes réponses (13 décembre 2026) : chiffres, pièges, dates et noms par le code, comportement par un juge LLM (Gemma 4), chaque expérience dans PostgreSQL avec son commit ([détail](evaluation.md#comment-on-mesure))
- [X] Six expériences, de « sans ontologie » au coupe-boucle (13 et 14 décembre 2026) : exp06 retenue, 22 chiffres justes sur 27 et le bon comportement aux 41 questions ([détail](evaluation.md#les-expériences))
- [X] La réserve, posée une seule fois (14 décembre 2026) : 4 chiffres justes sur 4, le bon comportement à 6 questions sur 7 ([détail](evaluation.md#la-réserve))
- [X] Export dans `results/`, et cinq questions ratées analysées ([détail](evaluation.md#cinq-questions-ratées))
- [X] Pull request `feat/evaluation` vers `main`, puis tag `v0.5-evaluation`

## Étape 6 : la clôture (tag `v1.0`)

- [X] `RAPPORT.md` : choix, résultats, limites, sécurité
- [X] README final : de zéro à une première réponse par `curl`, l'architecture, la sécurité, tous les tests
- [X] Bonus, la mémoire : « et pour avril ? » comprend de quoi on parle, grâce à l'historique que renvoie le client (pas de mémoire côté serveur)
- [ ] Bonus, les graphiques : non réalisés
- [ ] Inviter le formateur comme collaborateur GitHub
