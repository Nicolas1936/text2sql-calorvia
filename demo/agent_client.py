"""Le client de l'API de l'agent : la question part avec stream et trace, la réponse revient en Server-Sent Events.

Le flux mêle deux sortes d'événements : les morceaux de texte au format OpenAI (« data: {...} »)
et les étapes de l'agent (« event: step », puis « data: {...} »). Il se termine par « data: [DONE] ».
"""
import json
from collections.abc import AsyncIterator
from contextlib import aclosing

import httpx

# Le modèle peut réfléchir longtemps entre deux événements ; la connexion, elle, doit répondre vite.
TIMEOUT = httpx.Timeout(10.0, read=300.0)


class AgentError(Exception):
    """L'API ne répond pas, refuse la requête ou coupe le flux. Le message s'affiche tel quel."""


class SSEParser:
    """Lit le flux ligne par ligne. Un événement : une ligne « event: » facultative, des lignes « data: »,
    puis une ligne vide qui le termine."""

    def __init__(self):
        self.event, self.data = None, []

    def feed(self, line: str) -> tuple[str, object] | None:
        """L'événement que cette ligne termine : ('text', morceau), ('step', étape) ou ('done', None).
        None tant que l'événement n'est pas complet, ou s'il ne porte rien à afficher."""
        if line == '':
            event, data = self.event, '\n'.join(self.data)
            self.event, self.data = None, []
            return self._parse(event, data) if data else None
        if line.startswith(':'):                      # un commentaire SSE
            return None
        field, _, value = line.partition(':')
        value = value.removeprefix(' ')
        if field == 'event':
            self.event = value
        elif field == 'data':
            self.data.append(value)
        return None

    @staticmethod
    def _parse(event: str | None, data: str):
        if event == 'step':
            return 'step', json.loads(data)
        if data == '[DONE]':
            return 'done', None
        content = json.loads(data)['choices'][0]['delta'].get('content')
        return ('text', content) if content else None


def _refusal(response: httpx.Response) -> str:
    try:
        detail = response.json().get('detail')
    except ValueError:
        detail = response.text[:200]
    return f"L'API a répondu {response.status_code} : {detail}"


async def ask_agent(url: str, messages: list[dict], transport=None) -> AsyncIterator[tuple[str, object]]:
    """Pose la question (le dernier message de l'historique) et donne au fil de l'eau
    ('text', morceau de réponse) et ('step', étape de l'agent). `transport` sert aux tests."""
    body = {'model': 'calorvia-agent', 'messages': messages, 'stream': True, 'trace': True}
    parser, done = SSEParser(), False
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, transport=transport) as client:
            async with client.stream('POST', url, json=body) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise AgentError(_refusal(response))
                # Le flux est lu jusqu'au bout, même après [DONE] (l'API le ferme juste après) : sortir de la boucle
                # laisserait les lecteurs de httpx ouverts, fermés plus tard dans une autre tâche, ce qu'anyio refuse.
                # aclosing ferme le lecteur ici même si la question est arrêtée.
                async with aclosing(response.aiter_lines()) as lines:
                    async for line in lines:
                        item = parser.feed(line)
                        if item is None:
                            continue
                        if item[0] == 'done':
                            done = True
                        else:
                            yield item
    except httpx.ConnectError:
        raise AgentError(f"L'API de l'agent ne répond pas sur {url}. "
                         "Lancez-la dans un autre terminal : uv run calorvia-t2sql-api") from None
    except httpx.TimeoutException:
        raise AgentError("L'API n'a rien envoyé depuis 5 minutes : la question est abandonnée.") from None
    except httpx.TransportError as e:
        raise AgentError(f"L'API a coupé le flux avant la fin de la réponse ({type(e).__name__}).") from None
    if not done:
        raise AgentError("Le flux s'est arrêté sans [DONE] : la réponse est peut-être incomplète.")
