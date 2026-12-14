"""Les étapes de l'agent, à montrer en direct : tirées des événements que LangGraph émet pendant une question."""
import time

# Assez pour une fiche de table entière ; un gros résultat d'execute_sql est coupé pour l'affichage.
MAX_OUTPUT = 20_000


class StepTracker:
    """Lit les événements de agent.astream_events(..., version='v2') un par un et en tire les étapes :
    le modèle se met à réfléchir, un outil commence, un outil a fini (statut, durée, réponse).
    Un suivi par question : il garde l'heure de début de chaque appel d'outil en cours."""

    def __init__(self, clock=time.perf_counter):
        self.clock = clock      # remplaçable dans les tests, pour des durées connues
        self._started = {}      # run_id de l'appel d'outil -> heure de début

    def step(self, event: dict) -> dict | None:
        """L'étape que décrit cet événement, ou None s'il ne concerne pas les étapes (le texte, par exemple)."""
        kind = event['event']
        if kind == 'on_chat_model_stream':
            # Le nom de l'outil arrive tôt dans le flux du modèle, avant ses arguments (le SQL) : on l'annonce
            for chunk in getattr(event['data'].get('chunk'), 'tool_call_chunks', None) or []:
                if chunk.get('name'):
                    return {'type': 'tool_call', 'tool': chunk['name']}
            return None
        if kind == 'on_chat_model_start':
            return {'type': 'thinking'}
        if kind == 'on_tool_start':
            self._started[event['run_id']] = self.clock()
            return {'type': 'tool_start', 'tool': event['name'], 'input': event['data'].get('input') or {}}
        if kind == 'on_tool_end':
            start = self._started.pop(event['run_id'], None)
            output = event['data'].get('output')
            content = str(getattr(output, 'content', output))
            return {
                'type': 'tool_end',
                'tool': event['name'],
                # Un refus du serveur MCP revient comme un ToolMessage au statut 'error'
                'status': getattr(output, 'status', 'success'),
                'output': content[:MAX_OUTPUT],
                'truncated': len(content) > MAX_OUTPUT,
                'duration_s': None if start is None else round(self.clock() - start, 3),
            }
        return None
