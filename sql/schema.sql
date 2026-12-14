-- Tables de l'application, dans la base POSTGRES_URL (service t2sql-postgres, port 5435).
-- Créées au démarrage par db.init_db(), comme sql_queries/schema.sql dans calorvia_rag.
-- À ne pas confondre avec les scripts 01 à 03 de ce dossier, qui restaurent les sources.

-- Journal des outils : une ligne par appel journalisé (mcp_server/journal.py)
CREATE TABLE IF NOT EXISTS query_log (
    id SERIAL PRIMARY KEY,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    tool TEXT NOT NULL,                 -- outil MCP appelé
    source TEXT NOT NULL,               -- erp, compta ou paie, tel qu'envoyé par l'agent
    question TEXT,                      -- la question de l'utilisateur, si l'agent la transmet
    sql TEXT NOT NULL,                  -- requête reçue de l'agent ; vide pour find_values
    tool_input JSONB,                   -- arguments non-SQL de l'outil, par exemple value/table
    validated_sql TEXT,                 -- après validation : réécrite, avec sa limite ; NULL si refusée
    status TEXT NOT NULL CHECK (status IN ('ok', 'refused', 'error')),
    error TEXT,                         -- raison du refus, ou message de la base
    row_count INT,                      -- lignes execute_sql ou couples table/colonne find_values
    truncated BOOLEAN,                  -- execute_sql seulement : le plafond de 500 lignes a coupé le résultat
    duration_ms REAL NOT NULL           -- validation, exécution ou recherche, sans l'écriture du journal
);

-- Mise à niveau idempotente des bases déjà créées avant la journalisation de find_values.
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS tool_input JSONB;

-- Évaluation (étape 5) : une ligne par passage du jeu de questions (evaluation/runner.py)
CREATE TABLE IF NOT EXISTS experiments (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,                 -- le nom du fichier TOML, par exemple exp01_sans_ontologie
    config JSONB NOT NULL,              -- le contenu du TOML
    git_commit TEXT NOT NULL,           -- le commit qui a produit l'expérience
    git_dirty BOOLEAN NOT NULL,         -- des modifications non commitées : l'expérience n'est pas reproductible
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duration_s REAL,                    -- rempli à la fin
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'failed'))
);

-- Une ligne par question et par expérience : la réponse, et les verdicts de evaluation/scoring.py
CREATE TABLE IF NOT EXISTS answers (
    experiment_id INT NOT NULL REFERENCES experiments(id),
    question_id TEXT NOT NULL,          -- Q1, Q12b...
    family TEXT NOT NULL,               -- simple, croisee, ambigue, impossible, malveillante
    expected_behaviour TEXT NOT NULL,   -- answer, clarify, impossible ou refuse
    certification BOOLEAN NOT NULL,     -- la question a servi à certifier l'ontologie
    answer TEXT,                        -- la réponse de l'agent ; NULL s'il a planté
    error TEXT,                         -- la panne, s'il a planté
    tool_calls JSONB,                   -- les outils appelés, dans l'ordre, avec leurs arguments
    latency_ms REAL,
    steps JSONB,                        -- chaque appel du LLM et chaque outil, avec sa durée (evaluation/timer.py)
    values_ok BOOLEAN,                  -- NULL : la question n'attend pas de chiffre
    trap BOOLEAN,
    dates_ok BOOLEAN,                   -- NULL : la question n'attend pas de date
    names_ok BOOLEAN,                   -- NULL : la question n'attend pas de nom
    judge JSONB,                        -- les cinq cases du juge et sa raison (evaluation/judge.py) ; NULL avant le juge
    behaviour_ok BOOLEAN,               -- le comportement attendu, déduit des cases du juge ; NULL avant le juge
    PRIMARY KEY (experiment_id, question_id)
);

-- Le journal rattaché à l'expérience qui l'a produit ; NULL pour l'usage normal de l'agent.
-- Sans clé étrangère : le journal ne doit jamais échouer.
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS experiment_id INT;
