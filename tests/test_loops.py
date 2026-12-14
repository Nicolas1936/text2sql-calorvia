"""Le coupe-boucle (agent/loops.py) : au 3e appel identique, le tour suivant du modèle se fait sans outils,
avec la consigne de répondre. Sans LLM : le modèle est remplacé par une fonction qui note sa requête."""
import asyncio

from langchain.agents.middleware import ModelRequest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from calorvia_t2sql.agent.loops import ANSWER_NOW, LoopBreaker, in_a_loop

QUESTION = HumanMessage(content="Combien les clients doivent-ils encore ?")
SQL = "SELECT SUM(debit - credit) FROM ligne_ecriture WHERE numero_compte = '400000'"


def turn(i: int, sql: str) -> list:
    """Un tour de l'agent : son appel à execute_sql, puis le résultat de l'outil."""
    call = {"id": f"c{i}", "name": "execute_sql", "args": {"source": "compta", "sql": sql}}
    return [AIMessage(content="", tool_calls=[call]), ToolMessage(content="[]", tool_call_id=f"c{i}")]


def model_request(messages: list) -> dict:
    """Passe la requête par le coupe-boucle et renvoie ce que le modèle reçoit."""
    seen = {}

    async def model(request):
        seen.update(tools=request.tools, messages=request.messages)
        return AIMessage(content="réponse")

    request = ModelRequest(model=None, messages=messages, tools=["execute_sql"])
    asyncio.run(LoopBreaker().awrap_model_call(request, model))
    return seen


def test_two_identical_calls_are_allowed():
    messages = [QUESTION, *turn(1, SQL), *turn(2, SQL)]
    assert not in_a_loop(messages)
    assert model_request(messages)["tools"] == ["execute_sql"]


def test_third_identical_call_removes_the_tools():
    """Un SQL réindenté reste le même appel. Seule la requête de ce tour change, pas l'historique."""
    messages = [QUESTION, *turn(1, SQL), *turn(2, "  " + SQL.replace(" FROM", "\nFROM")), *turn(3, SQL)]
    seen = model_request(messages)
    assert seen["tools"] == []
    assert seen["messages"][-1].content == ANSWER_NOW
    assert len(messages) == 7


def test_another_call_after_the_loop_is_allowed():
    messages = [QUESTION, *turn(1, SQL), *turn(2, SQL), *turn(3, SQL), *turn(4, "SELECT 1")]
    assert not in_a_loop(messages)


def test_question_alone_is_not_a_loop():
    assert not in_a_loop([QUESTION])
