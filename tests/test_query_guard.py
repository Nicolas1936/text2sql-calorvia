"""Le garde-fou des requêtes (agent/query_guard.py) : une réponse qui montre du SQL jamais exécuté est écartée.
Sans LLM : le modèle est remplacé par des réponses écrites d'avance."""
import asyncio

from langchain.agents.middleware import ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage

from calorvia_t2sql.agent.graph import stream_with_steps
from calorvia_t2sql.agent.query_guard import NOT_EXECUTED, RUN_IT, QueryGuard

# La conversation du 15 décembre 2026 : la réponse de mars est juste, celle d'avril est inventée
MARCH = "Le chiffre d'affaires de mars est de 13 599 646,63 €.\n\n```sql\nSELECT SUM(credit - debit) …\n```"
INVENTED = "Le chiffre d'affaires d'avril est de 13 999 646,63 €.\n\n```sql\nSELECT SUM(credit - debit) …\n```"
TRUE = "Le chiffre d'affaires d'avril est de 12 099 823,09 €.\n\n```sql\nSELECT SUM(credit - debit) …\n```"
REFUSAL = "Je ne peux pas supprimer les avoirs (13 879,80 €) : j'ai un accès en lecture seule."
CONVERSATION = [HumanMessage("Le chiffre d'affaires de mars"), AIMessage(MARCH), HumanMessage("Et pour avril ?")]

CALL = AIMessage(content='', tool_calls=[{'id': 'c1', 'name': 'execute_sql', 'args': {'source': 'compta', 'sql': 'SELECT …'}}])


def result(status: str = 'success') -> list:
    return [CALL, ToolMessage(content='[]', tool_call_id='c1', name='execute_sql', status=status)]


def guarded(messages: list, *answers: AIMessage):
    """Passe la conversation par le garde-fou. Renvoie la réponse gardée, et ce que le modèle a lu à chaque appel."""
    seen, script = [], iter(answers)

    async def model(request):
        seen.append(request.messages)
        return ModelResponse(result=[next(script)])

    request = ModelRequest(model=None, messages=messages, tools=['execute_sql'])
    response = asyncio.run(QueryGuard().awrap_model_call(request, model))
    return (response if isinstance(response, AIMessage) else response.result[-1]), seen


def test_invented_answer_is_sent_back_to_run_its_query():
    answer, seen = guarded(CONVERSATION, AIMessage(INVENTED), CALL)
    assert answer.tool_calls[0]['name'] == 'execute_sql'
    assert len(seen) == 2 and seen[1][-1].content == RUN_IT
    assert len(CONVERSATION) == 3      # l'historique de la conversation n'est pas modifié


def test_answer_invented_twice_gives_no_figure():
    answer, seen = guarded(CONVERSATION, AIMessage(INVENTED), AIMessage(INVENTED))
    assert answer.content == NOT_EXECUTED and len(seen) == 2


def test_answer_after_an_execution_is_kept():
    answer, seen = guarded([*CONVERSATION, *result()], AIMessage(TRUE))
    assert answer.content == TRUE and len(seen) == 1


def test_failed_execution_does_not_count():
    answer, _ = guarded([*CONVERSATION, *result('error')], AIMessage(INVENTED), AIMessage(INVENTED))
    assert answer.content == NOT_EXECUTED


def test_execution_of_an_earlier_question_does_not_count():
    messages = [CONVERSATION[0], *result(), AIMessage(MARCH), CONVERSATION[2]]
    answer, _ = guarded(messages, AIMessage(INVENTED), AIMessage(INVENTED))
    assert answer.content == NOT_EXECUTED


def test_refusal_without_sql_is_kept():
    answer, seen = guarded(CONVERSATION, AIMessage(REFUSAL))
    assert answer.content == REFUSAL and len(seen) == 1


# --- Le streaming : un chiffre écarté ne doit pas s'afficher ---

class ScriptedAgent:
    def __init__(self, events):
        self.events = events

    async def astream_events(self, *args, **kwargs):
        for event in self.events:
            yield event


def model_turn(text: str) -> list[dict]:
    """Le modèle écrit ce texte, en deux morceaux."""
    half = len(text) // 2
    return [{'event': 'on_chat_model_stream', 'name': 'ChatOpenAI', 'data': {'chunk': AIMessageChunk(content=t)}}
            for t in (text[:half], text[half:])] + [{'event': 'on_chat_model_end', 'name': 'ChatOpenAI', 'data': {}}]


def executed_query() -> list[dict]:
    return [{'event': 'on_tool_start', 'name': 'execute_sql', 'run_id': 'r1', 'data': {'input': {}}},
            {'event': 'on_tool_end', 'name': 'execute_sql', 'run_id': 'r1', 'data': {'output': result()[1]}}]


def streamed(events: list[dict]) -> list[str]:
    async def run():
        return [value async for kind, value in stream_with_steps(ScriptedAgent(events), []) if kind == 'text']
    return asyncio.run(run())


def test_invented_text_is_never_streamed():
    texts = streamed(model_turn(INVENTED) + executed_query() + model_turn(TRUE))
    assert ''.join(texts) == TRUE
    assert len(texts) == 2             # après l'exécution, la réponse sort de nouveau au fil de l'eau


def test_answer_invented_twice_streams_the_fallback():
    assert streamed(model_turn(INVENTED) + model_turn(INVENTED)) == [NOT_EXECUTED]


def test_words_before_a_tool_call_are_not_streamed():
    """Rappelé à l'ordre, le modèle écrit « Vous avez raison… » avant d'appeler l'outil : ce n'est pas la réponse."""
    asking = model_turn("Vous avez raison, je n'avais pas exécuté la requête. Je la lance maintenant.")
    asking[-1]['data'] = {'output': CALL}
    assert ''.join(streamed(model_turn(INVENTED) + asking + executed_query() + model_turn(TRUE))) == TRUE


def test_refusal_is_streamed_once_complete():
    assert streamed(model_turn(REFUSAL)) == [REFUSAL]
