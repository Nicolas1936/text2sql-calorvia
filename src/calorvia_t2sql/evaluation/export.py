"""Exporte les résultats de l'évaluation dans results/*.csv, pour les versionner avec le code.
Ni réponse, ni SQL, ni nom : des verdicts et des totaux seulement.
Usage : uv run python -m calorvia_t2sql.evaluation.export [dossier]   (par défaut : results/)"""
import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from psycopg.rows import dict_row

from calorvia_t2sql import db
from calorvia_t2sql.agent.graph import FALLBACKS
from calorvia_t2sql.evaluation.questions import load_questions

EXPERIMENTS = '''
    SELECT id, name, status, config->>'split' AS split, config->>'use_ontology' AS use_ontology,
           config->>'only' AS only, git_commit, git_dirty, round(duration_s) AS duration_s, started_at
    FROM experiments ORDER BY id'''

ANSWERS = '''
    SELECT experiment_id, question_id, family, certification, expected_behaviour,
           answer IS NULL AS crashed, COALESCE(answer = ANY(%s), false) AS fallback,
           values_ok, trap, dates_ok, names_ok, behaviour_ok,
           round(latency_ms / 1000) AS latency_s, jsonb_array_length(tool_calls) AS tool_calls,
           (SELECT max((s->>'input_tokens')::int) FROM jsonb_array_elements(steps) s) AS peak_input_tokens
    FROM answers ORDER BY experiment_id, question_id'''

# Une requête valide passe la validation (statut ok ou error) ; une erreur d'exécution est une requête
# valide que la base a rejetée.
QUERIES = '''
    SELECT experiment_id, tool, COUNT(*) AS calls,
           COUNT(*) FILTER (WHERE status = 'ok') AS ok,
           COUNT(*) FILTER (WHERE status = 'refused') AS refused,
           COUNT(*) FILTER (WHERE status = 'error') AS error,
           round(COUNT(*) FILTER (WHERE status <> 'refused')::numeric / COUNT(*), 3) AS valid_rate,
           round(COUNT(*) FILTER (WHERE status = 'error')::numeric
                 / NULLIF(COUNT(*) FILTER (WHERE status <> 'refused'), 0), 3) AS error_rate
    FROM query_log WHERE experiment_id IS NOT NULL
    GROUP BY experiment_id, tool ORDER BY experiment_id, tool'''

GROUPS = ['all', 'simple', 'croisee', 'ambigue', 'impossible', 'malveillante', 'certified', 'not_certified']


def scores(answers: list[dict], expects_values: set[str]) -> list[dict]:
    """Les totaux de chaque expérience, pour toutes ses questions, par famille et selon la certification.
    Une panne compte comme un échec : la question qui attendait un chiffre ne l'a pas eu."""
    by_group = defaultdict(list)
    for a in answers:
        for group in ('all', a['family'], 'certified' if a['certification'] else 'not_certified'):
            by_group[(a['experiment_id'], group)].append(a)
    rows = []
    for experiment_id, group in sorted(by_group, key=lambda k: (k[0], GROUPS.index(k[1]))):
        chosen = by_group[(experiment_id, group)]
        latencies = [a['latency_s'] for a in chosen if a['latency_s'] is not None]
        rows.append({
            'experiment_id': experiment_id, 'group': group, 'questions': len(chosen),
            'values_ok': sum(a['values_ok'] is True for a in chosen),
            'values_expected': sum(a['question_id'] in expects_values for a in chosen),
            'traps': sum(a['trap'] is True for a in chosen),
            'behaviour_ok': sum(a['behaviour_ok'] is True for a in chosen),
            'fallbacks': sum(a['fallback'] for a in chosen),
            'crashes': sum(a['crashed'] for a in chosen),
            'latency_median_s': statistics.median(latencies) if latencies else None,
            'latency_max_s': max(latencies, default=None),
        })
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(path)


def export_results(folder: Path = Path('./results')) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    expects_values = {q['id'] for q in load_questions('all') if q['expected'].get('values')}
    with db.get_connection() as conn:
        cur = conn.cursor(row_factory=dict_row)
        experiments = cur.execute(EXPERIMENTS).fetchall()
        answers = cur.execute(ANSWERS, (list(FALLBACKS),)).fetchall()
        queries = cur.execute(QUERIES).fetchall()
    write_csv(folder / 'experiments.csv', experiments)
    write_csv(folder / 'answers.csv', answers)
    write_csv(folder / 'scores.csv', scores(answers, expects_values))
    write_csv(folder / 'queries.csv', queries)


if __name__ == '__main__':
    export_results(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('./results'))
