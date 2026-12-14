"""Le coupe-boucle : quand l'agent relance pour la 3e fois exactement le même appel d'outil, il n'a plus
d'outils au tour suivant. Il doit écrire sa réponse avec les résultats qu'il a déjà.

Mesuré dans les expériences 22 à 52 (13 et 14 décembre 2026) : sur les 14 réponses arrêtées à la limite des
40 étapes, 7 répètent un même appel de 4 à 14 fois (Q18, Q21, Q29, Q39). Le résultat est déjà dans
l'historique : le relancer n'apporte rien. Refuser l'appel (expérience 46) ne suffisait pas : le modèle le
redemandait jusqu'à la limite. Sans outils, il ne peut plus que répondre.
"""
import json

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, HumanMessage

LOOP_LIMIT = 3   # au 3e appel identique, le tour suivant se fait sans outils

ANSWER_NOW = ("Tu as relancé plusieurs fois exactement le même appel : son résultat est plus haut. "
              "Réponds maintenant avec les résultats que tu as, sans nouvel appel d'outil. "
              "Si tu n'es pas sûr, dis ce qui manque.")


def _key(call: dict) -> str:
    """L'outil et ses arguments, sans tenir compte des espaces : un SQL réindenté reste le même appel."""
    args = {k: ' '.join(v.split()) if isinstance(v, str) else v for k, v in call['args'].items()}
    return json.dumps([call['name'], args], sort_keys=True, ensure_ascii=False)


def in_a_loop(messages: list) -> bool:
    """Vrai si le dernier appel de l'agent est la LOOP_LIMIT-ième fois au moins qu'il fait cet appel."""
    calls = [c for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
    last = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    if last is None or not last.tool_calls:
        return False
    keys = [_key(c) for c in calls]
    return any(keys.count(_key(c)) >= LOOP_LIMIT for c in last.tool_calls)


class LoopBreaker(AgentMiddleware):
    """Avant chaque appel du modèle : s'il tourne en rond, cet appel se fait sans outils, avec la consigne de
    répondre. Seule la requête de ce tour change : l'historique de la conversation n'est pas modifié."""

    def _break(self, request):
        if not in_a_loop(request.messages):
            return request
        return request.override(tools=[], messages=[*request.messages, HumanMessage(content=ANSWER_NOW)])

    def wrap_model_call(self, request, handler):
        return handler(self._break(request))

    async def awrap_model_call(self, request, handler):
        return await handler(self._break(request))
