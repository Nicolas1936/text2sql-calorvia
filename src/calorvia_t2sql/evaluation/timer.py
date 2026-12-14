"""Le chronomètre des étapes d'une question : chaque appel du LLM (durée, tokens) et chaque outil (durée, statut)."""
import re
import time

from langchain_core.callbacks import BaseCallbackHandler

# llama.cpp donne la taille d'une requête trop longue dans son refus :
# « request (35927 tokens) exceeds the available context size (32768 tokens) »
REFUSED_TOKENS = re.compile(r'request \((\d+) tokens\)')


class StepTimer(BaseCallbackHandler):
    """LangChain l'appelle au début et à la fin de chaque appel du modèle et de chaque outil.
    Un chronomètre par question : steps garde les étapes dans l'ordre où elles commencent."""
    run_inline = True   # appelé directement, pas dans un thread : les instants mesurés sont exacts

    def __init__(self):
        self.start = time.perf_counter()
        self.steps = []
        self._open = {}     # run_id -> l'étape en cours

    def _ms(self):
        return round((time.perf_counter() - self.start) * 1000)

    def _begin(self, run_id, step):
        step['at_ms'] = self._ms()          # quand l'étape commence, depuis le début de la question
        self._open[run_id] = step
        self.steps.append(step)

    def _end(self, run_id, **info):
        step = self._open.pop(run_id, None)
        if step is not None:
            step['ms'] = self._ms() - step['at_ms']
            step.update(info)

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self._begin(run_id, {'kind': 'llm'})

    def on_llm_end(self, response, *, run_id, **kwargs):
        usage = response.generations[0][0].message.usage_metadata or {}
        self._end(run_id, input_tokens=usage.get('input_tokens'), output_tokens=usage.get('output_tokens'))

    def on_llm_error(self, error, *, run_id, **kwargs):
        # Sans ce nombre, une question qui déborde afficherait le maximum de ses appels réussis
        refused = REFUSED_TOKENS.search(str(error))
        self._end(run_id, status='error', input_tokens=int(refused[1]) if refused else None)

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self._begin(run_id, {'kind': 'tool', 'name': serialized['name']})

    def on_tool_end(self, output, *, run_id, **kwargs):
        # Une ToolError du serveur revient comme un ToolMessage au statut 'error'
        self._end(run_id, status=getattr(output, 'status', 'success'))

    def on_tool_error(self, error, *, run_id, **kwargs):
        self._end(run_id, status='error')


def peak_tokens(steps: list[dict]) -> int | None:
    """Le plus gros prompt envoyé au LLM pendant la question, y compris celui qu'il a refusé faute de place.
    Chaque appel renvoie tout l'historique : c'est ce nombre qui s'approche des 32 768 tokens du contexte.
    None si aucun nombre n'est connu (panne avant le premier appel)."""
    return max((s['input_tokens'] for s in steps if s.get('input_tokens')), default=None)


def tool_count(steps: list[dict]) -> int:
    """Le nombre d'appels d'outils. Compté dans les étapes plutôt que dans les messages de l'agent :
    après 40 étapes, ask() ne renvoie que le message de secours, et les messages sont perdus."""
    return sum(1 for s in steps if s['kind'] == 'tool')
