"""Le suivi des étapes : ce que l'écran de démonstration reçoit pour chaque événement de LangGraph."""
from langchain_core.messages import ToolMessage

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


def test_model_call_is_thinking():
    """Chaque appel du modèle relance la réflexion à l'écran."""
    assert _tracker().step({'event': 'on_chat_model_start', 'name': 'ChatOpenAI', 'data': {}}) == {'type': 'thinking'}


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
