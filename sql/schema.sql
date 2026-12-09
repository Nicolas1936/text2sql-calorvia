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
