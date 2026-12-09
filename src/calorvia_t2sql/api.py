"""API compatible OpenAI de l'agent : `uv run calorvia-t2sql-api`, documentation sur http://127.0.0.1:9000/docs.

N'importe quel client OpenAI (SDK openai, Open WebUI, curl) peut interroger l'agent,
avec base_url = http://127.0.0.1:9000/v1 et le modèle calorvia-agent.
"""
import asyncio
import time
import uuid
from contextlib import asynccontextmanager

import openai
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from calorvia_t2sql.agent.graph import ask, build_agent
from calorvia_t2sql.agent.mcp_tools import mcp_tools
from calorvia_t2sql.config import settings

MODEL = 'calorvia-agent'


# --- 1. Le format des requêtes : celui de l'API OpenAI ---

class Message(BaseModel):
    role: str
    content: str | list[dict] | None = None   # une chaîne, ou des parties [{"type": "text", "text": ...}]

class ChatRequest(BaseModel):
    model: str = MODEL
    messages: list[Message] = Field(min_length=1)
    stream: bool = False                       # ignoré jusqu'à 4g-2 ; les autres champs (temperature...) aussi


def to_agent_messages(messages: list[Message]) -> list[dict]:
    """L'historique du client, sans ses messages système : l'agent a son propre prompt, et ses règles
    ne doivent pas pouvoir être remplacées par le client."""
    result = []
    for m in messages:
        if m.role not in ('user', 'assistant'):
            continue
        content = m.content if isinstance(m.content, str) else ' '.join(
            part.get('text', '') for part in m.content or [] if part.get('type') == 'text')
        result.append({'role': m.role, 'content': content})
    return result


# --- 2. Le démarrage et l'arrêt ---

@asynccontextmanager
async def lifespan(app):
    """Le serveur MCP démarre une fois (0,9 s) ; ses outils servent à toutes les requêtes."""
    app.state.semaphore = asyncio.Semaphore(settings.llm_parallel_requests)
    async with mcp_tools() as tools:
        app.state.tools = tools
        yield

app = FastAPI(title='Calorvia text-to-SQL', version='0.4.0', lifespan=lifespan)


async def llm_error(request, exc):
    """Le LLM ne répond pas, ou répond par une erreur : 502, comme dans l'API de calorvia_rag."""
    return JSONResponse(status_code=502, content={'detail': f'Le LLM est indisponible ({type(exc).__name__}).'})

app.add_exception_handler(openai.APIError, llm_error)


# --- 3. Les routes ---

@app.get('/v1/models')
def models() -> dict:
    """Le seul modèle proposé : l'agent."""
    return {'object': 'list', 'data': [{'id': MODEL, 'object': 'model', 'created': 0, 'owned_by': 'calorvia'}]}


@app.post('/v1/chat/completions')
async def chat_completions(body: ChatRequest, request: Request) -> dict:
    """Répond au dernier message, avec tout l'historique envoyé par le client."""
    state = request.app.state
    async with state.semaphore:
        # Un agent neuf à chaque requête (3 ms) : il lit le prompt et le glossaire du moment.
        agent = build_agent(state.tools)
        new_messages = await ask(agent, to_agent_messages(body.messages))
    return {
        'id': f'chatcmpl-{uuid.uuid4().hex}',
        'object': 'chat.completion',
        'created': int(time.time()),
        'model': MODEL,
        'choices': [{
            'index': 0,
            'message': {'role': 'assistant', 'content': new_messages[-1].content},
            'finish_reason': 'stop',
        }],
    }


def main():
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)


if __name__ == '__main__':
    main()
