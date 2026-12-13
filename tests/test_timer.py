"""Le chronomètre des étapes : les tokens de chaque appel au modèle, chaque outil, et ce qu'on en tire."""
from uuid import uuid4

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from calorvia_t2sql.evaluation.timer import StepTimer, peak_tokens, tool_count


def _answer(input_tokens: int) -> AIMessage:
    return AIMessage(content='ok', usage_metadata={
        'input_tokens': input_tokens, 'output_tokens': 10, 'total_tokens': input_tokens + 10})


@tool
def list_sources() -> str:
    """Un outil quelconque, pour que LangChain appelle le chronomètre."""
    return 'erp, compta, paie'


def test_timer_records_tokens_and_tools():
    """Deux appels au modèle, aux usages connus, avec un outil entre les deux : l'historique grossit."""
    timer = StepTimer()
    model = GenericFakeChatModel(messages=iter([_answer(2085), _answer(5920)]))
    config = {'callbacks': [timer]}

    model.invoke('question', config=config)
    list_sources.invoke({}, config=config)
    model.invoke('question et résultat', config=config)

    assert [s['kind'] for s in timer.steps] == ['llm', 'tool', 'llm']
    assert [s.get('input_tokens') for s in timer.steps] == [2085, None, 5920]
    assert (timer.steps[1]['name'], timer.steps[1]['status']) == ('list_sources', 'success')
    assert peak_tokens(timer.steps) == 5920
    assert tool_count(timer.steps) == 1


def test_refused_request_keeps_its_size():
    """Q26 de l'expérience 21 : le refus de llama.cpp donne la taille de la requête, c'est elle le maximum."""
    timer = StepTimer()
    run_id = uuid4()
    timer.on_chat_model_start({}, [], run_id=run_id)
    timer.on_llm_error(Exception("Error code: 400 - request (35927 tokens) exceeds the available context "
                                 "size (32768 tokens), try increasing it"), run_id=run_id)
    assert (timer.steps[0]['status'], timer.steps[0]['input_tokens']) == ('error', 35927)
    assert peak_tokens([{'kind': 'llm', 'input_tokens': 5920}] + timer.steps) == 35927


def test_other_llm_error_has_no_tokens():
    """Une autre panne (LLM injoignable) : pas de tokens, le maximum vient des appels aboutis."""
    timer = StepTimer()
    run_id = uuid4()
    timer.on_chat_model_start({}, [], run_id=run_id)
    timer.on_llm_error(Exception('Connection error.'), run_id=run_id)
    assert timer.steps[0]['input_tokens'] is None
    assert peak_tokens([{'kind': 'llm', 'input_tokens': 5920}] + timer.steps) == 5920


def test_no_llm_call():
    """Une panne avant le premier appel : pas de maximum, plutôt qu'un 0 trompeur."""
    assert peak_tokens([]) is None
    assert tool_count([]) == 0
