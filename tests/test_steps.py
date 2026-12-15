"""Le suivi des étapes : ce que l'écran de démonstration reçoit pour chaque événement de LangGraph."""
import asyncio

from langchain_core.messages import AIMessageChunk, ToolMessage
from langgraph.errors import GraphRecursionError

from calorvia_t2sql.agent.graph import TOO_MANY_STEPS, stream_with_steps
from calorvia_t2sql.agent.steps import MAX_OUTPUT, StepTracker


def _tracker(*times: float) -> StepTracker:
    """Un suivi dont l'horloge donne ces instants, un par appel : les durées sont connues d'avance."""
    clock = iter(times)
    return StepTracker(clock=lambda: next(clock))


def _tool_start(name: str, run_id: str, tool_input: dict) -> dict:
    return {'event': 'on_tool_start', 'name': name, 'run_id': run_id, 'data': {'input': tool_input}}


def _tool_end(name: str, run_id: str, content: str, status: str = 'success') -> dict:
    output = ToolMessage(content=content, tool_call_id='call-1', status=status)
    return {'event': 'on_tool_end', 'name': name, 'run_id': run_id, 'data': {'output': output}}


def _chunk_with_tool(name: str | None) -> dict:
    """Un morceau du flux du modèle qui porte une demande d'outil : le nom d'abord, puis les arguments seuls."""
    chunk = AIMessageChunk(content='', tool_call_chunks=[{'name': name, 'args': '{"sql": "SEL', 'id': 'c1', 'index': 0}])
    return {'event': 'on_chat_model_stream', 'name': 'ChatOpenAI', 'data': {'chunk': chunk}}


def test_model_call_is_thinking():
    """Chaque appel du modèle relance la réflexion à l'écran."""
    assert _tracker().step({'event': 'on_chat_model_start', 'name': 'ChatOpenAI', 'data': {}}) == {'type': 'thinking'}


def test_tool_is_announced_as_soon_as_its_name_streams():
    """Le nom d'execute_sql arrive des secondes avant l'outil : on l'annonce ; les morceaux d'arguments ne disent rien."""
    tracker = _tracker()
    assert tracker.step(_chunk_with_tool('execute_sql')) == {'type': 'tool_call', 'tool': 'execute_sql'}
    assert tracker.step(_chunk_with_tool(None)) is None


def test_tool_call_gives_its_input_then_its_answer_and_duration():
    """La fiche de VTE_FACT : l'entrée au début, puis la réponse, le statut et la durée à la fin."""
    tracker = _tracker(10.0, 10.042)

    start = tracker.step(_tool_start('get_table_card', 'run-1', {'source': 'erp', 'table': 'VTE_FACT'}))
    end = tracker.step(_tool_end('get_table_card', 'run-1', '{"table": "VTE_FACT", "row_count": 10185}'))

    assert start == {'type': 'tool_start', 'tool': 'get_table_card', 'input': {'source': 'erp', 'table': 'VTE_FACT'}}
    assert end == {'type': 'tool_end', 'tool': 'get_table_card', 'status': 'success',
                   'output': '{"table": "VTE_FACT", "row_count": 10185}', 'truncated': False, 'duration_s': 0.042}


def test_refused_query_keeps_its_reason():
    """Une requête refusée par la validation : l'écran montre le refus et sa raison."""
    tracker = _tracker(1.0, 1.003)
    reason = 'Unknown column: fac_date. Tables in the query: VTE_FACT. Use get_table_card to see their columns.'

    tracker.step(_tool_start('execute_sql', 'run-2', {'source': 'erp', 'sql': 'SELECT fac_date FROM dbo.VTE_FACT'}))
    end = tracker.step(_tool_end('execute_sql', 'run-2', reason, status='error'))

    assert (end['status'], end['output']) == ('error', reason)


def test_long_answer_is_cut_for_display():
    """Un gros résultat d'execute_sql est coupé, et l'écran sait qu'il l'est."""
    tracker = _tracker(0.0, 0.5)

    tracker.step(_tool_start('execute_sql', 'run-3', {}))
    end = tracker.step(_tool_end('execute_sql', 'run-3', 'x' * (MAX_OUTPUT + 1)))

    assert (len(end['output']), end['truncated']) == (MAX_OUTPUT, True)


def test_other_events_are_not_steps():
    """Le texte de la réponse et la fin d'un appel du modèle ne sont pas des étapes."""
    tracker = _tracker()

    assert tracker.step({'event': 'on_chat_model_stream', 'name': 'ChatOpenAI', 'data': {}}) is None
    assert tracker.step({'event': 'on_chat_model_end', 'name': 'ChatOpenAI', 'data': {}}) is None


class ScriptedAgent:
    """Un agent qui rejoue des événements écrits d'avance, ou lève une erreur."""

    def __init__(self, events=(), error=None):
        self.events, self.error = events, error

    async def astream_events(self, *args, **kwargs):
        if self.error:
            raise self.error
        for event in self.events:
            yield event


def _collect(agent) -> list:
    async def run():
        return [item async for item in stream_with_steps(agent, [])]
    return asyncio.run(run())


def test_stream_gives_steps_then_text():
    """Une question courte : la réflexion, l'annonce de l'outil, l'outil (début et fin), puis la réponse mot à mot."""
    events = [
        {'event': 'on_chat_model_start', 'name': 'ChatOpenAI', 'data': {}},
        _chunk_with_tool('list_tables'),
        _tool_start('list_tables', 'run-1', {'source': 'erp'}),
        _tool_end('list_tables', 'run-1', '[{"table": "VTE_FACT"}]'),
        {'event': 'on_chat_model_stream', 'name': 'ChatOpenAI', 'data': {'chunk': AIMessageChunk(content='')}},
        {'event': 'on_chat_model_stream', 'name': 'ChatOpenAI', 'data': {'chunk': AIMessageChunk(content='23 tables')}},
        {'event': 'on_chat_model_end', 'name': 'ChatOpenAI', 'data': {}},
    ]
    items = _collect(ScriptedAgent(events))
    assert [kind for kind, _ in items] == ['step', 'step', 'step', 'step', 'text']
    assert [value['type'] for kind, value in items if kind == 'step'] == ['thinking', 'tool_call', 'tool_start', 'tool_end']
    assert items[-1] == ('text', '23 tables')


def test_stream_too_many_steps_gives_the_fallback():
    assert _collect(ScriptedAgent(error=GraphRecursionError())) == [('text', TOO_MANY_STEPS)]
