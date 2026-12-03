"""Serveur MCP en lecture seule pour les trois sources Calorvia."""
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine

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


if __name__ == "__main__":
    mcp.run()