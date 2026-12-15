"""Une conversation trop longue pour le contexte du LLM donne une réponse claire, pas une panne."""
import asyncio

import httpx
import openai
import pytest

from calorvia_t2sql.agent.graph import CONTEXT_FULL, ask, stream_answer


def _error(cls, status: int, message: str):
    request = httpx.Request('POST', 'http://127.0.0.1:8000/v1/chat/completions')
    return cls(message, response=httpx.Response(status, request=request), body=None)


class FailingAgent:
    """Un agent dont le LLM répond par une erreur, en appel simple comme en streaming."""

    def __init__(self, error):
        self.error = error

    async def ainvoke(self, *args, **kwargs):
        raise self.error

    async def astream_events(self, *args, **kwargs):
        raise self.error
        yield   # fait de astream_events un générateur asynchrone


async def _streamed(agent) -> str:
    return ''.join([text async for text in stream_answer(agent, [])])


# Les deux messages de llama.cpp, relevés dans les expériences 19, 21 et 22
CONTEXT_ERRORS = [
    (openai.BadRequestError, 400,
     'request (35927 tokens) exceeds the available context size (32768 tokens), try increasing it'),
    (openai.InternalServerError, 500, 'Context size has been exceeded.'),
]


@pytest.mark.parametrize('cls, status, message', CONTEXT_ERRORS)
def test_context_full_gives_an_answer(cls, status, message):
    agent = FailingAgent(_error(cls, status, message))
    assert asyncio.run(ask(agent, []))[-1].content == CONTEXT_FULL
    assert asyncio.run(_streamed(agent)) == CONTEXT_FULL


def test_other_llm_errors_still_raise():
    """Une autre erreur du LLM reste une panne : le runner la note dans answers.error."""
    agent = FailingAgent(_error(openai.InternalServerError, 500, 'Loading model'))
    with pytest.raises(openai.InternalServerError):
        asyncio.run(ask(agent, []))
    with pytest.raises(openai.InternalServerError):
        asyncio.run(_streamed(agent))
