"""L'agent : la boucle de LangChain (create_agent), avec le LLM local, les outils MCP et le prompt."""
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, AIMessageChunk
from langgraph.errors import GraphRecursionError

from calorvia_t2sql.agent.llm import get_llm
from calorvia_t2sql.agent.prompt import system_prompt
from calorvia_t2sql.agent.repeats import RepeatedCallGuard

# Un appel du modèle et un passage par les outils comptent chacun pour une étape :
# 40 étapes laissent une vingtaine d'appels d'outils. Au-delà, l'agent tourne en rond.
RECURSION_LIMIT = 40

TOO_MANY_STEPS = (
    f"Je n'ai pas trouvé de réponse en {RECURSION_LIMIT} étapes. "
    "La question est peut-être ambiguë, ou les données ne permettent pas d'y répondre : pouvez-vous la préciser ?"
)


def build_agent(tools):
    """Le graphe : le modèle appelle des outils, lit leurs résultats, et recommence jusqu'à répondre sans outil.
    Un appel identique à un appel déjà fait n'est pas refait (RepeatedCallGuard)."""
    return create_agent(model=get_llm(), tools=tools, system_prompt=system_prompt(),
                        middleware=[RepeatedCallGuard()])


async def ask(agent, messages: list) -> list:
    """Fait tourner l'agent sur la conversation `messages`. Renvoie les messages produits, la réponse en dernier."""
    try:
        result = await agent.ainvoke({'messages': messages}, {'recursion_limit': RECURSION_LIMIT})
    except GraphRecursionError:
        return [AIMessage(content=TOO_MANY_STEPS)]
    return result['messages'][len(messages):]


async def stream_answer(agent, messages: list):
    """Comme ask, mais donne le texte de la réponse au fur et à mesure que le modèle l'écrit."""
    try:
        async for chunk, metadata in agent.astream(
            {'messages': messages}, {'recursion_limit': RECURSION_LIMIT}, stream_mode='messages'
        ):
            # Seulement le texte écrit par le modèle : ni les résultats des outils, ni ses demandes d'outils.
            if metadata.get('langgraph_node') == 'model' and isinstance(chunk, AIMessageChunk) and chunk.content:
                yield chunk.content
    except GraphRecursionError:
        yield TOO_MANY_STEPS
