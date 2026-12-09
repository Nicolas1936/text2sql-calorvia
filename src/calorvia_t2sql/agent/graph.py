"""L'agent : la boucle de LangChain (create_agent), avec le LLM local, les outils MCP et le prompt."""
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError

from calorvia_t2sql.agent.llm import get_llm
from calorvia_t2sql.agent.prompt import system_prompt

# Un appel du modèle et un passage par les outils comptent chacun pour une étape :
# 40 étapes laissent une vingtaine d'appels d'outils. Au-delà, l'agent tourne en rond.
RECURSION_LIMIT = 40

TOO_MANY_STEPS = (
    f"Je n'ai pas trouvé de réponse en {RECURSION_LIMIT} étapes. "
    "La question est peut-être ambiguë, ou les données ne permettent pas d'y répondre : pouvez-vous la préciser ?"
)


def build_agent(tools):
    """Le graphe : le modèle appelle des outils, lit leurs résultats, et recommence jusqu'à répondre sans outil."""
    return create_agent(model=get_llm(), tools=tools, system_prompt=system_prompt())


async def ask(agent, messages: list) -> list:
    """Fait tourner l'agent sur la conversation `messages`. Renvoie les messages produits, la réponse en dernier."""
    try:
        result = await agent.ainvoke({'messages': messages}, {'recursion_limit': RECURSION_LIMIT})
    except GraphRecursionError:
        return [AIMessage(content=TOO_MANY_STEPS)]
    return result['messages'][len(messages):]
