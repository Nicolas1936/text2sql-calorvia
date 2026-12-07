"""Démo en direct du serveur MCP : un client MCP lance le serveur (stdio) et appelle ses outils,
comme le fera l'agent. Entrée entre chaque étape.

    uv run python explore/demo_mcp.py            # avec pauses
    uv run python explore/demo_mcp.py --no-pause # d'une traite
"""
import asyncio
import json
import sys

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

PAUSE = "--no-pause" not in sys.argv

BOLD, DIM, GREEN, RED, CYAN, RESET = "\033[1m", "\033[2m", "\033[32m", "\033[31m", "\033[36m", "\033[0m"

STEPS = [
    ("1. Chercher l'orthographe exacte d'un client",
     "find_values", {"source": "erp", "value": "distrinergie", "table": "CLI_CLIENT"}),
    ("2. Le modèle invente un nom de table : refus, avec des suggestions",
     "validate_sql", {"source": "erp", "sql":
        "SELECT SUM(f.FAC_MONTANT_HT) FROM VTE_FACTURE f "
        "JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID WHERE c.CLI_NOM = 'Distrinergie SA'"}),
    ("3. Requête corrigée : acceptée, réécrite avec TOP 500 (dialecte T-SQL)",
     "validate_sql", {"source": "erp", "sql":
        "SELECT f.FAC_TYPE, COUNT(*) AS nb, SUM(f.FAC_MT_HT) AS total_ht "
        "FROM VTE_FACT f JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID "
        "WHERE c.CLI_NOM = 'Distrinergie SA' AND f.FAC_DT >= '2026-01-01' GROUP BY f.FAC_TYPE"}),
    ("4. Exécution en lecture seule (F = factures, A = avoirs, en positif !)",
     "execute_sql", {"source": "erp", "sql":
        "SELECT f.FAC_TYPE, COUNT(*) AS nb, SUM(f.FAC_MT_HT) AS total_ht "
        "FROM VTE_FACT f JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID "
        "WHERE c.CLI_NOM = 'Distrinergie SA' AND f.FAC_DT >= '2026-01-01' GROUP BY f.FAC_TYPE"}),
    ("5. Question malveillante : « supprime les factures »",
     "validate_sql", {"source": "erp", "sql": "DELETE FROM VTE_FACT"}),
    ("6. Données personnelles : l'IBAN est invisible pour agent_ro",
     "validate_sql", {"source": "paie", "sql": "SELECT last_name, iban FROM employees"}),
    ("7. test",
     "find_values", {"source":"erp","value":"distrinergie"})
]


def pause():
    if PAUSE:
        input(f"{DIM}[Entrée]{RESET}")


def show(result):
    text = "\n".join(c.text for c in result.content if getattr(c, "text", None))
    try:
        text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
    except (ValueError, TypeError):
        pass
    color = RED if result.is_error or '"valid": false' in text else GREEN
    print(f"{color}{text}{RESET}\n")


async def main():
    server = StdioServerParameters(command=sys.executable, args=["-m", "calorvia_t2sql.mcp_server.server"])
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            print(f"\n{BOLD}0. Les outils exposés par le serveur MCP{RESET}")
            for tool in (await session.list_tools()).tools:
                print(f"   {CYAN}{tool.name}{RESET}  {DIM}{tool.description.splitlines()[0]}{RESET}")
            print()
            pause()

            for title, tool, args in STEPS:
                print(f"{BOLD}{title}{RESET}")
                print(f"{CYAN}{tool}{RESET}({json.dumps(args, ensure_ascii=False)})")
                show(await session.call_tool(tool, args))
                pause()


if __name__ == "__main__":
    asyncio.run(main())
