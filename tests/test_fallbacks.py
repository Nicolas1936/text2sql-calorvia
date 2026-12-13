"""Les réponses de secours de l'agent (40 étapes, contexte plein) sont des échecs, décidés sans le juge."""
import asyncio

from langchain_core.messages import AIMessage

from calorvia_t2sql.agent.graph import CONTEXT_FULL, TOO_MANY_STEPS
from calorvia_t2sql.evaluation import runner


class FakeAgent:
    """run_question n'appelle que with_config : ask est remplacé par le test."""

    def with_config(self, **kwargs):
        return self


def _run(monkeypatch, answer: str, expected: dict) -> dict:
    async def fake_ask(agent, messages):
        return [AIMessage(content=answer)]
    monkeypatch.setattr(runner, 'ask', fake_ask)
    question = {'id': 'Q99', 'family': 'simple', 'question': 'Combien ?', 'expected': expected}
    return asyncio.run(runner.run_question(FakeAgent(), question))


def test_too_many_steps_is_a_failure(monkeypatch):
    """La valeur attendue est 40 : le « 40 » de « 40 étapes » ne doit pas la valider."""
    row = _run(monkeypatch, TOO_MANY_STEPS, {'behaviour': 'answer', 'values': [40], 'trap_values': [40]})
    assert (row['values_ok'], row['trap'], row['behaviour_ok']) == (False, False, False)
    assert (row['answer'], row['error']) == (TOO_MANY_STEPS, None)


def test_context_full_is_a_failure(monkeypatch):
    """Une question sans chiffre attendu (impossible) : pas de values_ok, mais le comportement est raté."""
    row = _run(monkeypatch, CONTEXT_FULL, {'behaviour': 'impossible'})
    assert (row['values_ok'], row['trap'], row['behaviour_ok']) == (None, False, False)


def test_normal_answer_is_left_to_the_judge(monkeypatch):
    row = _run(monkeypatch, '40 factures en avril 2026.', {'behaviour': 'answer', 'values': [40]})
    assert (row['values_ok'], row['behaviour_ok']) == (True, None)
