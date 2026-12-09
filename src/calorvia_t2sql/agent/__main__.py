"""Poser une question à l'agent : uv run python -m calorvia_t2sql.agent "Quel est l'EBITDA de mars 2026 ?" """
import asyncio
import json
import sys

from calorvia_t2sql.agent.graph import ask, build_agent
from calorvia_t2sql.agent.mcp_tools import mcp_tools


async def main(question: str) -> None:
    async with mcp_tools() as tools:
        agent = build_agent(tools)
        new_messages = await ask(agent, [{'role': 'user', 'content': question}])
    # Le chemin suivi : chaque outil appelé, avec ses arguments (sans la question, recopiée partout)
    for message in new_messages[:-1]:
        for call in getattr(message, 'tool_calls', []):
            args = {k: v for k, v in call['args'].items() if k != 'question'}
            print('->', call['name'], json.dumps(args, ensure_ascii=False)[:150])
    print()
    print(new_messages[-1].content)


if __name__ == '__main__':
    asyncio.run(main(' '.join(sys.argv[1:])))
