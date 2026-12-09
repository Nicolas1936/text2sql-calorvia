"""Les outils du serveur MCP, vus par LangChain.

langchain-mcp-adapters fait ce travail, mais exige mcp < 2 ; le serveur est en mcp 2.3.
Le serveur tourne dans un sous-processus : on lui parle par son entrée et sa sortie standard (stdio).
"""
import json
import sys
from contextlib import asynccontextmanager

from langchain_core.tools import StructuredTool, ToolException
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Le serveur MCP, lancé avec le Python du projet. Il lit le .env du dossier courant.
SERVER = StdioServerParameters(command=sys.executable, args=['-m', 'calorvia_t2sql.mcp_server.server'])


def to_langchain(session: ClientSession, tool) -> StructuredTool:
    """Un outil MCP devient un outil LangChain : même nom, même description, mêmes paramètres."""

    async def call(**arguments) -> str:
        result = await session.call_tool(tool.name, arguments)
        if result.is_error:
            # Le message de la ToolError du serveur : le modèle le lit pour corriger son appel.
            raise ToolException(result.content[0].text)
        # JSON compact : chaque caractère compte dans le contexte du modèle.
        return json.dumps(result.structured_content, ensure_ascii=False)

    return StructuredTool(
        name=tool.name,
        description=tool.description or '',
        args_schema=tool.input_schema,   # le schéma JSON des paramètres, construit par le serveur
        coroutine=call,
        handle_tool_error=True,          # une ToolException revient au modèle comme résultat, sans arrêter l'agent
    )


@asynccontextmanager
async def mcp_tools(env: dict[str, str] | None = None):
    """Démarre le serveur MCP et donne ses outils, tant que le bloc `async with` reste ouvert.

    env : des variables pour le serveur, qui l'emportent sur le .env. Par exemple
    {'USE_ONTOLOGY': 'false'} pour l'expérience « sans ontologie ».
    """
    async with stdio_client(SERVER.model_copy(update={'env': env})) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            yield [to_langchain(session, t) for t in listed.tools]
