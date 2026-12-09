"""L'interrupteur USE_ONTOLOGY de l'évaluation : sans ontologie, ni glossaire dans le prompt,
ni descriptions, termes ou attributs SQL de l'ontologie dans la fiche des tables."""
import asyncio
import json

from calorvia_t2sql.agent.mcp_tools import mcp_tools
from calorvia_t2sql.agent.prompt import system_prompt
from calorvia_t2sql.config import settings
from calorvia_t2sql.mcp_server import server


def test_prompt_without_glossary(monkeypatch):
    assert "glossaire certifié" in system_prompt()
    monkeypatch.setattr(settings, "use_ontology", False)
    assert "glossaire certifié" not in system_prompt()


def test_card_without_ontology(skip_if_down, monkeypatch):
    """L'ERP n'a aucun commentaire en base : sans ontologie, aucune colonne n'est décrite."""
    skip_if_down("erp")
    monkeypatch.setattr(settings, "use_ontology", False)
    card = server.get_table_card("erp", "VTE_FACT")
    assert card["terms"] == [] and card["sql_attributes"] == []
    assert all(c["description"] is None for c in card["columns"])


def test_switch_reaches_the_mcp_server(skip_if_down):
    """Le serveur MCP tourne dans un sous-processus : l'interrupteur lui arrive par env, et
    l'emporte sur le .env. POSTGRES_URL vide coupe son journal."""
    skip_if_down("erp")

    async def card():
        async with mcp_tools({"USE_ONTOLOGY": "false", "POSTGRES_URL": ""}) as tools:
            tool = next(t for t in tools if t.name == "get_table_card")
            return json.loads(await tool.ainvoke({"source": "erp", "table": "VTE_FACT"}))

    assert asyncio.run(card())["terms"] == []
