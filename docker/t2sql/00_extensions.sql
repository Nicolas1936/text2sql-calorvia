-- Enables pgvector in the calorvia_t2sql database (docker-entrypoint-initdb.d, first start only).
-- The pgvector/pgvector image ships the extension, but each database that uses it must enable it.
CREATE EXTENSION IF NOT EXISTS vector;