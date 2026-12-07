-- Tables de l'application, dans la base POSTGRES_URL (service t2sql-postgres, port 5435).
-- Créées au démarrage par db.init_db(), comme sql_queries/schema.sql dans calorvia_rag.
-- À ne pas confondre avec les scripts 01 à 03 de ce dossier, qui restaurent les sources.

-- Journal des requêtes : une ligne par appel à validate_sql ou execute_sql (mcp_server/journal.py)
CREATE TABLE IF NOT EXISTS query_log (
    id SERIAL PRIMARY KEY,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    tool TEXT NOT NULL,                 -- validate_sql ou execute_sql
    source TEXT NOT NULL,               -- erp, compta ou paie, tel qu'envoyé par l'agent
    question TEXT,                      -- la question de l'utilisateur, si l'agent la transmet
    sql TEXT NOT NULL,                  -- la requête reçue de l'agent
    validated_sql TEXT,                 -- après validation : réécrite, avec sa limite ; NULL si refusée
    status TEXT NOT NULL CHECK (status IN ('ok', 'refused', 'error')),
    error TEXT,                         -- raison du refus, ou message de la base
    row_count INT,                      -- execute_sql seulement
    truncated BOOLEAN,                  -- execute_sql seulement : le plafond de 500 lignes a coupé le résultat
    duration_ms REAL NOT NULL           -- validation et exécution, sans l'écriture du journal
);