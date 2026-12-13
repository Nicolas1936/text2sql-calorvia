"""Un appel d'outil identique à un appel déjà fait n'est pas refait : l'agent est invité à répondre.

Mesuré dans l'expérience 22 (13 décembre 2026) : dans les boucles qui vont jusqu'à la limite des 40 étapes,
l'agent refait exactement les mêmes appels (Q18 : 13 sur 17, Q29 : 11 sur 18). Le résultat est déjà dans
l'historique : le refaire n'apporte rien, et chaque tour renvoie tout l'historique au modèle.
"""
import json

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, ToolMessage

ALREADY_DONE = ("You already made this exact call; its result is above. "
                "Answer with what you have, or ask the user to clarify.")


def _key(call: dict) -> str:
    """L'outil et ses arguments, sans tenir compte des espaces : un SQL réindenté reste le même appel."""
    args = {k: ' '.join(v.split()) if isinstance(v, str) else v for k, v in call['args'].items()}
    return json.dumps([call['name'], args], sort_keys=True, ensure_ascii=False)


def is_repeat(call: dict, messages: list) -> bool:
    """Vrai si un appel identique précède `call` dans la question. Seuls les appels d'avant comptent :
    deux appels identiques demandés ensemble, le premier est fait, le second ne l'est pas."""
    key = _key(call)
    for message in messages:
        for earlier in message.tool_calls if isinstance(message, AIMessage) else []:
            if earlier['id'] == call['id']:
                return False
            if _key(earlier) == key:
                return True
    return False


class RepeatedCallGuard(AgentMiddleware):
    """Lit l'historique de la question en cours (request.state) : rien n'est gardé d'une question à l'autre,
    car le runner pose toutes les questions d'une expérience au même agent."""

    def _refuse(self, request):
        if not is_repeat(request.tool_call, request.state['messages']):
            return None
        # Statut error : l'appel refusé se voit dans la trace (answers.tool_calls), sans ligne dans query_log
        return ToolMessage(content=ALREADY_DONE, tool_call_id=request.tool_call['id'],
                           name=request.tool_call['name'], status='error')

    def wrap_tool_call(self, request, handler):
        return self._refuse(request) or handler(request)

    async def awrap_tool_call(self, request, handler):
        return self._refuse(request) or await handler(request)
