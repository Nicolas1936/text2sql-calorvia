"""Les erreurs prévues d'un outil atteignent l'agent : mcp 2.x ne transmet que le message d'une ToolError."""
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from calorvia_t2sql.mcp_server import server


def test_unknown_source_reaches_the_agent():
    with pytest.raises(ToolError, match="Unknown source 'nope'"):
        server.list_tables("nope")


def test_refused_query_reaches_the_agent(skip_if_down):
    """execute_sql valide avant d'exécuter : le refus et sa suggestion arrivent à l'agent."""
    skip_if_down("erp")
    with pytest.raises(ToolError, match="fac_montant.*get_table_card"):
        server.execute_sql("erp", "SELECT FAC_MONTANT FROM VTE_FACT")