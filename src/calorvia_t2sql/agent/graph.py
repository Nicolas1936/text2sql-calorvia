"""L'agent : la boucle de LangChain (create_agent), avec le LLM local, les outils MCP et le prompt."""
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, AIMessageChunk
from langgraph.errors import GraphRecursionError
from openai import APIStatusError

from calorvia_t2sql.agent.llm import get_llm
from calorvia_t2sql.agent.loops import LoopBreaker
from calorvia_t2sql.agent.prompt import system_prompt
from calorvia_t2sql.agent.steps import StepTracker

# Un appel du modèle et un passage par les outils comptent chacun pour une étape :
# 40 étapes laissent une vingtaine d'appels d'outils. Au-delà, l'agent tourne en rond.
RECURSION_LIMIT = 40

TOO_MANY_STEPS = (
    f"Je n'ai pas trouvé de réponse en {RECURSION_LIMIT} étapes. "
    "La question est peut-être ambiguë, ou les données ne permettent pas d'y répondre : pouvez-vous la préciser ?"
)

CONTEXT_FULL = (
    "Je n'ai pas pu terminer : mes recherches ont dépassé la quantité de texte que je peux lire d'un coup. "
    "Pouvez-vous poser une question plus précise (une période, un site, un client) ?"
)

# Les réponses de secours : l'agent n'a pas trouvé. L'évaluation les compte comme des échecs, sans les faire juger.
FALLBACKS = (TOO_MANY_STEPS, CONTEXT_FULL)


def context_full(error: APIStatusError) -> bool:
    """Le LLM refuse la conversation, trop longue pour son contexte. llama.cpp le dit de deux façons :
    400 « exceeds the available context size » (une conversation seule), 500 « Context size has been
    exceeded » (plusieurs conversations qui se partagent le contexte). LangChain ne reconnaît ni l'une ni l'autre."""
    return 'context size' in str(error).lower()


def build_agent(tools):
    """Le graphe : le modèle appelle des outils, lit leurs résultats, et recommence jusqu'à répondre sans outil.
    S'il relance trois fois le même appel, le tour suivant se fait sans outils (LoopBreaker)."""
    return create_agent(model=get_llm(), tools=tools, system_prompt=system_prompt(),
                        middleware=[LoopBreaker()])


async def ask(agent, messages: list) -> list:
    """Fait tourner l'agent sur la conversation `messages`. Renvoie les messages produits, la réponse en dernier."""
    try:
        result = await agent.ainvoke({'messages': messages}, {'recursion_limit': RECURSION_LIMIT})
    except GraphRecursionError:
        return [AIMessage(content=TOO_MANY_STEPS)]
    except APIStatusError as e:
        if not context_full(e):
            raise
        return [AIMessage(content=CONTEXT_FULL)]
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
    except APIStatusError as e:
        if not context_full(e):
            raise
        yield CONTEXT_FULL


async def stream_with_steps(agent, messages: list):
    """Comme stream_answer, mais donne aussi les étapes, pour l'écran de démonstration.
    Des couples (genre, valeur) : ('text', un morceau de la réponse) ou ('step', une étape de StepTracker)."""
    tracker = StepTracker()
    try:
        async for event in agent.astream_events(
            {'messages': messages}, {'recursion_limit': RECURSION_LIMIT}, version='v2'
        ):
            if event['event'] == 'on_chat_model_stream' and event['data']['chunk'].content:
                # Le texte écrit par le modèle, comme stream_answer
                yield 'text', event['data']['chunk'].content
            if (step := tracker.step(event)) is not None:
                # Les étapes, dont l'annonce d'un outil que le modèle est en train de demander
                yield 'step', step
    except GraphRecursionError:
        yield 'text', TOO_MANY_STEPS
    except APIStatusError as e:
        if not context_full(e):
            raise
        yield 'text', CONTEXT_FULL
