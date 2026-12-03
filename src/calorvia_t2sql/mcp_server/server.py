"""Serveur MCP en lecture seule pour les trois sources Calorvia."""
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine, text

from calorvia_t2sql.config import settings

mcp = MCPServer("calorvia-sources")

# Un moteur SQLAlchemy par source, créé une fois au démarrage.
engines = {
    name: create_engine(src["url"], pool_pre_ping=True)
    for name, src in settings.sources.items()
}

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

if __name__ == "__main__":
    mcp.run()