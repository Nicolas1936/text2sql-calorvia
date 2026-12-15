"""Le garde-fou des requêtes : une réponse qui montre du SQL doit avoir exécuté une requête.

Vu le 15 décembre 2026, dans une conversation : après « Le chiffre d'affaires de mars », la question « Et pour
avril ? » a reçu un chiffre inventé (celui de mars, plus 400 000 €) et une requête jamais exécutée, sans aucun
appel d'outil. Le modèle imitait sa réponse précédente. Le prompt interdit d'inventer un chiffre, mais un prompt
n'est pas une garantie : ici, c'est le code qui vérifie.

Sur les 253 réponses des expériences 21 à 64, aucune ne montre du SQL sans en avoir exécuté : le garde-fou n'y
aurait jamais agi, et leurs résultats restent valables.
"""
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

RUN_IT = ("Ta réponse montre une requête SQL que tu n'as pas exécutée : son chiffre n'est pas vérifié, ne le donne pas. "
          "Exécute la requête avec execute_sql, puis réponds avec son résultat.")

NOT_EXECUTED = (
    "Je n'ai pas pu vérifier ma réponse : aucune requête n'a été exécutée, et je ne donne pas un chiffre non vérifié. "
    "Pouvez-vous reposer la question en entier (ce que vous cherchez, et la période) ?"
)


def shows_sql(text: str) -> bool:
    """La réponse contient un bloc ```sql. C'est le seul signe retenu : un refus peut citer un montant sans requête."""
    return '```sql' in text.lower()


def executed(messages: list) -> bool:
    """Vrai si execute_sql a réussi depuis la dernière question de l'utilisateur."""
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return False
        if isinstance(message, ToolMessage) and message.name == 'execute_sql' and message.status != 'error':
            return True
    return False


def _invented(messages: list, response) -> bool:
    answer = response.result[-1]
    return not answer.tool_calls and shows_sql(answer.text) and not executed(messages)


class QueryGuard(AgentMiddleware):
    """Après chaque appel du modèle : si la réponse montre du SQL jamais exécuté, elle est écartée, et le modèle est
    rappelé une fois avec la consigne d'exécuter sa requête. S'il recommence, la réponse devient NOT_EXECUTED.
    Tout se passe dans le tour du modèle : pas d'étape de plus, la limite des 40 étapes ne change pas."""

    def wrap_model_call(self, request, handler):
        response = handler(request)
        if _invented(request.messages, response):
            response = handler(self._again(request, response))
        return self._checked(request, response)

    async def awrap_model_call(self, request, handler):
        response = await handler(request)
        if _invented(request.messages, response):
            response = await handler(self._again(request, response))
        return self._checked(request, response)

    def _again(self, request, response):
        return request.override(messages=[*request.messages, *response.result, HumanMessage(content=RUN_IT)])

    def _checked(self, request, response):
        return AIMessage(content=NOT_EXECUTED) if _invented(request.messages, response) else response
