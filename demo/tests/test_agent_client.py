"""Le client de l'API : la lecture du flux SSE et les erreurs, avec un transport simulé (ni API, ni LLM)."""
import asyncio
import json

import httpx
import pytest

from agent_client import AgentError, SSEParser, ask_agent

URL = 'http://api.test/v1/chat/completions'
STEP = {'type': 'tool_call', 'tool': 'execute_sql'}


def _chunk(delta: dict) -> str:
    return 'data: ' + json.dumps({'choices': [{'index': 0, 'delta': delta, 'finish_reason': None}]}) + '\n\n'


# Le flux de l'API avec trace : le rôle, une étape, du texte, la fin, puis [DONE]
STREAM = (_chunk({'role': 'assistant', 'content': ''})
          + f'event: step\ndata: {json.dumps(STEP)}\n\n'
          + _chunk({'content': '13 599 646,63 €'})
          + _chunk({})
          + 'data: [DONE]\n\n')


def _collect(handler) -> list:
    async def run():
        messages = [{'role': 'user', 'content': 'Le CA de mars 2026 ?'}]
        return [item async for item in ask_agent(URL, messages, transport=httpx.MockTransport(handler))]
    return asyncio.run(run())


def test_parser_reads_steps_text_and_end():
    parser = SSEParser()
    items = [item for line in STREAM.split('\n') if (item := parser.feed(line))]
    assert items == [('step', STEP), ('text', '13 599 646,63 €'), ('done', None)]


def test_question_goes_out_with_stream_and_trace():
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, text=STREAM, headers={'content-type': 'text/event-stream'})

    assert _collect(handler) == [('step', STEP), ('text', '13 599 646,63 €')]
    assert sent['stream'] is True and sent['trace'] is True
    assert sent['messages'][-1]['content'] == 'Le CA de mars 2026 ?'


def test_api_error_is_shown_with_its_reason():
    def handler(request):
        return httpx.Response(502, json={'detail': 'Le LLM est indisponible (APIConnectionError).'})

    with pytest.raises(AgentError, match='502 : Le LLM est indisponible'):
        _collect(handler)


def test_api_down_says_how_to_start_it():
    def handler(request):
        raise httpx.ConnectError('Connection refused', request=request)

    with pytest.raises(AgentError, match='uv run calorvia-t2sql-api'):
        _collect(handler)


def test_stream_cut_before_done_is_an_error():
    def handler(request):
        return httpx.Response(200, text=STREAM.replace('data: [DONE]\n\n', ''))

    with pytest.raises(AgentError, match=r'sans \[DONE\]'):
        _collect(handler)
