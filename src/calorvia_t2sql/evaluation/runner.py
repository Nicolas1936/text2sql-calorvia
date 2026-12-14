"""Le runner de l'évaluation : pose les questions à l'agent, note les réponses, enregistre l'expérience."""
import asyncio
import json
import subprocess
import time
import tomllib
import urllib.request
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

from calorvia_t2sql import db
from calorvia_t2sql.agent.graph import FALLBACKS, ask, build_agent
from calorvia_t2sql.agent.mcp_tools import mcp_tools
from calorvia_t2sql.config import settings
from calorvia_t2sql.evaluation.questions import load_questions
from calorvia_t2sql.evaluation.scoring import check_dates_and_names, check_values
from calorvia_t2sql.evaluation.timer import StepTimer, peak_tokens, tool_count

# Les commandes d'échange : Qwen (l'agent) et Gemma (le juge) ne tiennent pas ensemble sur la carte
START_AGENT = 'docker compose stop t2sql-judge && docker compose --profile models up -d --wait t2sql-llm'
START_JUDGE = 'docker compose stop t2sql-llm && docker compose --profile judge up -d --wait t2sql-judge'


def require_model(url: str, model: str, start: str) -> None:
    """S'arrête tout de suite, avec la commande à lancer, si le modèle attendu ne répond pas sur url."""
    try:
        with urllib.request.urlopen(f'{url}/models', timeout=3) as response:
            served = [m['id'] for m in json.load(response)['data']]
    except OSError:
        served = []
    if model not in served:
        raise SystemExit(f'Le modèle {model} ne répond pas sur {url}.\nPour le démarrer : {start}')


def load_experiment(path: Path) -> dict:
    """La configuration d'une expérience (experiments/*.toml). Son nom est celui du fichier."""
    config = tomllib.loads(path.read_text(encoding='utf-8'))
    return {'name': path.stem, **config}


def git_state() -> tuple[str, bool]:
    """Le commit courant, et s'il y a des modifications non commitées (l'expérience ne serait pas reproductible)."""
    def git(*args):
        return subprocess.run(['git', *args], capture_output=True, text=True, check=True).stdout
    return git('rev-parse', 'HEAD').strip(), git('status', '--porcelain') != ''


def check_test_run(config: dict, dirty: bool) -> None:
    """La réserve ne s'évalue qu'une fois, en entier et sur du code commité. Sinon, rien ne commence."""
    if config['split'] != 'test':
        return
    if dirty:
        raise SystemExit('Réserve refusée : des modifications ne sont pas commitées (git_dirty).')
    if config.get('only'):
        raise SystemExit('Réserve refusée : elle se pose en entier, sans --only.')
    done = db.test_experiments()
    if done:
        raise SystemExit(f'Réserve refusée : déjà évaluée (expérience {done[0][0]}, {done[0][1]}).')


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
           'values_ok': None, 'trap': None, 'dates_ok': None, 'names_ok': None, 'behaviour_ok': None}

    timer = StepTimer()
    start = time.perf_counter()
    try:
        messages = await ask(agent.with_config(callbacks=[timer]), [{'role': 'user', 'content': question['question']}])
    except Exception as e:
        # LLM injoignable, délai dépassé... : la question est notée en panne, l'expérience continue
        row['error'] = f'{type(e).__name__}: {e}'
        return row
    finally:
        row['latency_ms'] = round((time.perf_counter() - start) * 1000)
        row['steps'] = timer.steps      # même en cas de panne : on voit où l'agent s'est arrêté
    row['answer'] = messages[-1].content
    row['tool_calls'] = tool_trace(messages)
    if row['answer'] in FALLBACKS:
        # L'agent n'a pas trouvé : un échec, décidé ici et pas par le juge, qui a compté juste l'abandon de Q39
        # (expérience 21). Les chiffres ne sont pas cherchés : le « 40 » de « 40 étapes » passerait pour une valeur.
        row.update(values_ok=False if expected.get('values') else None, trap=False, behaviour_ok=False)
    else:
        row.update(check_values(row['answer'], expected))
    row.update(check_dates_and_names(row['answer'], expected))
    return row


async def run_experiment(path: Path, only: list[str] | None = None) -> int:
    """Passe les questions de l'expérience à l'agent et enregistre tout. Renvoie l'id de l'expérience.
    only : seulement ces questions, pour un essai (gardé dans la configuration)."""
    require_model(settings.llm_url, settings.llm_model, START_AGENT)
    config = load_experiment(path)
    questions = load_questions(config['split'])
    if only:
        questions = [q for q in questions if q['id'] in only]
        config['only'] = only
    config['llm_model'] = settings.llm_model
    commit, dirty = git_state()
    check_test_run(config, dirty)
    experiment_id = db.insert_experiment(config['name'], config, commit, dirty)

    # L'ontologie se règle à deux endroits : le prompt (ce processus) et le serveur MCP (son environnement)
    settings.use_ontology = config['use_ontology']
    env = {'USE_ONTOLOGY': str(config['use_ontology']).lower(), 'EXPERIMENT_ID': str(experiment_id)}

    status = 'failed'
    try:
        async with mcp_tools(env=env) as tools:
            agent = build_agent(tools)
            slots = asyncio.Semaphore(config['parallel'])   # au plus `parallel` questions en même temps

            async def one(question):
                async with slots:
                    row = await run_question(agent, question)
                db.insert_answer({'experiment_id': experiment_id, **row})
                # Le maximum de tokens montre les questions qui s'approchent du contexte de 32 768
                print(f"{row['question_id']:5} {row['latency_ms'] / 1000:4.0f} s  "
                      f"{peak_tokens(row['steps']) or '-':>6} tokens  {tool_count(row['steps']):2} outils  "
                      f"values_ok={row['values_ok']}  error={row['error']}", flush=True)

            await asyncio.gather(*(one(q) for q in questions))
        status = 'done'
    finally:
        # Même après une panne ou un Ctrl+C : l'expérience est marquée failed, avec sa durée
        db.finish_experiment(experiment_id, status)
    return experiment_id
