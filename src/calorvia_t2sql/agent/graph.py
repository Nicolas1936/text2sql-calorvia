"""L'agent : la boucle de LangChain (create_agent), avec le LLM local, les outils MCP et le prompt."""
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError
from openai import APIStatusError

from calorvia_t2sql.agent.llm import get_llm
from calorvia_t2sql.agent.loops import LoopBreaker
from calorvia_t2sql.agent.prompt import system_prompt
from calorvia_t2sql.agent.query_guard import NOT_EXECUTED, QueryGuard, shows_sql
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
FALLBACKS = (TOO_MANY_STEPS, CONTEXT_FULL, NOT_EXECUTED)


def context_full(error: APIStatusError) -> bool:
    """Le LLM refuse la conversation, trop longue pour son contexte. llama.cpp le dit de deux façons :
    400 « exceeds the available context size » (une conversation seule), 500 « Context size has been
    exceeded » (plusieurs conversations qui se partagent le contexte). LangChain ne reconnaît ni l'une ni l'autre."""
    return 'context size' in str(error).lower()


def build_agent(tools):
    """Le graphe : le modèle appelle des outils, lit leurs résultats, et recommence jusqu'à répondre sans outil.
    S'il relance trois fois le même appel, le tour suivant se fait sans outils (LoopBreaker).
    S'il montre une requête qu'il n'a pas exécutée, il est rappelé pour l'exécuter (QueryGuard)."""
    return create_agent(model=get_llm(), tools=tools, system_prompt=system_prompt(),
                        middleware=[QueryGuard(), LoopBreaker()])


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
    async for kind, value in stream_with_steps(agent, messages):
        if kind == 'text':
            yield value


async def stream_with_steps(agent, messages: list):
    """Comme stream_answer, mais donne aussi les étapes, pour l'écran de démonstration.
    Des couples (genre, valeur) : ('text', un morceau de la réponse) ou ('step', une étape de StepTracker).

    Tant qu'aucune requête n'a été exécutée, le texte est retenu jusqu'à la fin du tour du modèle : s'il montre
    du SQL, QueryGuard l'a écarté, et il ne doit pas s'afficher. Après une exécution, il sort mot à mot."""
    tracker = StepTracker()
    held, answered, executed = '', False, False
    try:
        async for event in agent.astream_events(
            {'messages': messages}, {'recursion_limit': RECURSION_LIMIT}, version='v2'
        ):
            if event['event'] == 'on_chat_model_stream' and event['data']['chunk'].content:
                text = event['data']['chunk'].content
                if executed:
                    answered = True
                    yield 'text', text
                else:
                    held += text
            elif event['event'] == 'on_chat_model_end':
                # Un tour qui demande un outil n'est pas une réponse : sa phrase d'introduction (« Je la lance ») est écartée
                asks_tool = bool(getattr(event['data'].get('output'), 'tool_calls', None))
                if held and not asks_tool:
                    answered = not shows_sql(held)
                    if answered:
                        yield 'text', held
                held = ''
            if (step := tracker.step(event)) is not None:
                # Les étapes, dont l'annonce d'un outil que le modèle est en train de demander
                yield 'step', step
                if step['type'] == 'tool_end' and step['tool'] == 'execute_sql' and step['status'] != 'error':
                    executed = True
        if not answered and not executed:
            yield 'text', NOT_EXECUTED      # QueryGuard a écarté les deux essais du modèle
    except GraphRecursionError:
        yield 'text', TOO_MANY_STEPS
    except APIStatusError as e:
        if not context_full(e):
            raise
        yield 'text', CONTEXT_FULL
