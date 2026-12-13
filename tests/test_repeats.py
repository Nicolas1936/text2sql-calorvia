"""Un appel d'outil identique à un appel déjà fait dans la question n'est pas refait."""
import asyncio

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from calorvia_t2sql.agent import graph
from calorvia_t2sql.agent.repeats import ALREADY_DONE, is_repeat

SQL = "SELECT COUNT(*) FROM VTE_FACT WHERE FAC_DT >= '2026-04-01'"


def _call(call_id: str, sql: str = SQL, name: str = 'execute_sql') -> dict:
    return {'name': name, 'args': {'source': 'erp', 'sql': sql}, 'id': call_id, 'type': 'tool_call'}


# --- La règle ---------------------------------------------------------------------------------

def test_first_call_is_not_a_repeat():
    messages = [HumanMessage('q'), AIMessage('', tool_calls=[_call('a')])]
    assert not is_repeat(_call('a'), messages)


def test_same_call_later_is_a_repeat():
    messages = [HumanMessage('q'), AIMessage('', tool_calls=[_call('a')]), ToolMessage('42', tool_call_id='a'),
                AIMessage('', tool_calls=[_call('b')])]
    assert is_repeat(_call('b'), messages)


def test_spaces_do_not_count():
    """Le modèle réindente parfois son SQL : c'est le même appel."""
    messages = [AIMessage('', tool_calls=[_call('a')]), AIMessage('', tool_calls=[_call('b', SQL.replace(' ', '\n  '))])]
    assert is_repeat(messages[1].tool_calls[0], messages)


def test_other_sql_or_other_tool_is_not_a_repeat():
    messages = [AIMessage('', tool_calls=[_call('a')]),
                AIMessage('', tool_calls=[_call('b', SQL + " AND FAC_TYPE = 'F'"), _call('c', name='validate_sql')])]
    assert not is_repeat(messages[1].tool_calls[0], messages)
    assert not is_repeat(messages[1].tool_calls[1], messages)


def test_two_identical_calls_together():
    """Demandés dans le même message : le premier est fait, le second non."""
    messages = [AIMessage('', tool_calls=[_call('a'), _call('b')])]
    assert not is_repeat(_call('a'), messages)
    assert is_repeat(_call('b'), messages)


# --- Dans l'agent ------------------------------------------------------------------------------

class ScriptedModel(GenericFakeChatModel):
    """Un faux LLM qui rejoue des messages écrits d'avance, appels d'outils compris."""

    def bind_tools(self, tools, **kwargs):
        return self


def test_agent_does_not_redo_a_call(monkeypatch):
    """Le modèle demande deux fois la même requête : la base n'est interrogée qu'une fois, et le second
    appel reçoit l'invitation à répondre. Une nouvelle question au même agent repart de zéro."""
    executed = []

    @tool
    def execute_sql(source: str, sql: str) -> str:
        """Exécute un SELECT."""
        executed.append(sql)
        return '577'

    script = iter([
        AIMessage('', tool_calls=[_call('a')]), AIMessage('', tool_calls=[_call('b')]), AIMessage('577 factures.'),
        AIMessage('', tool_calls=[_call('c')]), AIMessage('577 factures.'),     # la question suivante
    ])
    monkeypatch.setattr(graph, 'get_llm', lambda: ScriptedModel(messages=script))
    agent = graph.build_agent([execute_sql])

    messages = asyncio.run(graph.ask(agent, [{'role': 'user', 'content': 'Combien de factures en avril 2026 ?'}]))
    results = [m for m in messages if isinstance(m, ToolMessage)]
    assert [(m.content, m.status) for m in results] == [('577', 'success'), (ALREADY_DONE, 'error')]
    assert executed == [SQL]
    assert messages[-1].content == '577 factures.'

    asyncio.run(graph.ask(agent, [{'role': 'user', 'content': 'Et encore une fois ?'}]))
    assert executed == [SQL, SQL]
