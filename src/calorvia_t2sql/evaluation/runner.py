"""Le runner de l'évaluation : pose les questions à l'agent, note les réponses, enregistre l'expérience."""
import subprocess
import tomllib
from pathlib import Path

import time

from langchain_core.messages import AIMessage, ToolMessage

from calorvia_t2sql.agent.graph import ask
from calorvia_t2sql.evaluation.scoring import check_dates_and_names, check_values


def load_experiment(path: Path) -> dict:
    """La configuration d'une expérience (experiments/*.toml). Son nom est celui du fichier."""
    config = tomllib.loads(path.read_text(encoding='utf-8'))
    return {'name': path.stem, **config}


def git_state() -> tuple[str, bool]:
    """Le commit courant, et s'il y a des modifications non commitées (l'expérience ne serait pas reproductible)."""
    def git(*args):
        return subprocess.run(['git', *args], capture_output=True, text=True, check=True).stdout
    return git('rev-parse', 'HEAD').strip(), git('status', '--porcelain') != ''

def tool_trace(messages) -> list[dict]:
    """Les outils appelés, dans l'ordre : nom, arguments (sans la question, recopiée partout) et statut du résultat."""
    status = {m.tool_call_id: m.status for m in messages if isinstance(m, ToolMessage)}
    return [
        {'name': call['name'],
         'args': {k: v for k, v in call['args'].items() if k != 'question'},
         'status': status.get(call['id'])}
        for m in messages if isinstance(m, AIMessage) for call in m.tool_calls
    ]


async def run_question(agent, question: dict) -> dict:
    """Pose une question à l'agent et note sa réponse. Renvoie une ligne de answers, sans experiment_id."""
    expected = question['expected']
    row = {'question_id': question['id'], 'family': question['family'],
           'expected_behaviour': expected['behaviour'], 'certification': question.get('certification', False),
           'answer': None, 'error': None, 'tool_calls': None, 'latency_ms': None,
           'values_ok': None, 'trap': None, 'dates_ok': None, 'names_ok': None, 'behaviour': None}
    start = time.perf_counter()
    try:
        messages = await ask(agent, [{'role': 'user', 'content': question['question']}])
    except Exception as e:
        # LLM injoignable, délai dépassé... : la question est notée en panne, l'expérience continue
        row['error'] = f'{type(e).__name__}: {e}'
        return row
    finally:
        row['latency_ms'] = round((time.perf_counter() - start) * 1000)
    row['answer'] = messages[-1].content
    row['tool_calls'] = tool_trace(messages)
    row.update(check_values(row['answer'], expected))
    row.update(check_dates_and_names(row['answer'], expected))
    return row
