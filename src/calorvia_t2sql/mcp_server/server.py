"""Serveur MCP en lecture seule pour les trois sources Calorvia."""
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine, text

from calorvia_t2sql.config import settings

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import DBAPIError

from calorvia_t2sql.mcp_server.validation import validate

mcp = MCPServer("calorvia-sources")

def _make_engine(src: dict):
    # pymssql sait limiter la durée d'une requête ; PostgreSQL le fera dans la transaction.
    connect_args = {"timeout": settings.query_timeout_s} if src["dialect"] == "tsql" else {}
    return create_engine(src["url"], pool_pre_ping=True, connect_args=connect_args)


engines = {name: _make_engine(src) for name, src in settings.sources.items()}

@mcp.tool()
def list_sources() -> list[dict]:
    """Liste les sources de données disponibles et leur dialecte SQL."""
    return [
        {"source": name, "dialect": src["dialect"]}
        for name, src in settings.sources.items()
    ]

def _check_source(source: str) -> None:
    if source not in engines:
        raise ValueError(f"Unknown source '{source}'. Available: {list(engines)}")

@mcp.tool()
def list_tables(source: str) -> list[dict]:
    """Liste les tables d'une source ('erp', 'compta' ou 'paie')."""
    _check_source(source)
    sql = """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_type = 'BASE TABLE'
          AND table_schema NOT IN ('pg_catalog', 'information_schema', 'sys')
        ORDER BY table_schema, table_name
    """
    with engines[source].connect() as conn:
        rows = conn.execute(text(sql)).fetchall()
    return [{"schema": schema, "table": table} for schema, table in rows]


def _jsonable(value):
    """Rend une valeur SQL sérialisable en JSON, sans perdre de précision sur les montants."""
    if isinstance(value, Decimal):
        return str(value)                 # "13599646.63", pas un float approximatif
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


@mcp.tool()
def execute_sql(source: str, sql: str) -> dict:
    """Exécute un SELECT sur une source ('erp', 'compta' ou 'paie').

    Un seul SELECT est autorisé. Utilise la syntaxe du dialecte de la source
    (voir list_sources) : TOP pour tsql, LIMIT pour postgres.
    """
    _check_source(source)
    dialect = settings.sources[source]["dialect"]
    safe_sql = validate(sql, dialect, settings.max_rows + 1)   # lève InvalidSQL si refusé

    try:
        # Sortie du `with` sans commit : SQLAlchemy fait un rollback, rien n'est jamais écrit.
        with engines[source].connect() as conn:
            if dialect == "postgres":
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text(f"SET LOCAL statement_timeout = {int(settings.query_timeout_s) * 1000}"))
            result = conn.execute(text(safe_sql))
            columns = list(result.keys())
            rows = result.fetchmany(settings.max_rows + 1)
    except DBAPIError as e:
        # On renvoie le message de la base : l'agent s'en sert pour corriger sa requête.
        raise ValueError(f"Database error: {e.orig}") from e

    truncated = len(rows) > settings.max_rows
    rows = rows[: settings.max_rows]
    return {
        "columns": columns,
        "rows": [[_jsonable(v) for v in row] for row in rows],
        "row_count": len(rows),
        "truncated": truncated,
    }

if __name__ == "__main__":
    mcp.run()