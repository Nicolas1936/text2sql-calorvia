"""Les tables de l'évaluation (experiments, answers). Besoin de la base de l'application :
docker compose up -d t2sql-postgres."""
import psycopg
import pytest
from psycopg.rows import dict_row

from calorvia_t2sql import db
from calorvia_t2sql.agent.graph import TOO_MANY_STEPS
from calorvia_t2sql.config import settings
from calorvia_t2sql.evaluation.runner import check_test_run

# Lu à l'import du fichier, avant que la fixture journal_off (conftest.py) ne l'efface.
APP_URL = settings.postgres_url


@pytest.fixture
def app_db(monkeypatch):
    if not APP_URL:
        pytest.skip("POSTGRES_URL absent du .env")
    monkeypatch.setattr(settings, "postgres_url", APP_URL)
    try:
        db.init_db()
    except psycopg.OperationalError:
        pytest.skip("Base de l'application injoignable : docker compose up -d t2sql-postgres")


def test_experiment_and_answer(app_db):
    experiment_id = db.insert_experiment("test_evaluation", {"split": "dev"}, "abc123", False)
    try:
        db.insert_answer({
            "experiment_id": experiment_id, "question_id": "Q1", "family": "simple",
            "expected_behaviour": "answer", "certification": True,
            "answer": "13 599 646,63 € HT", "error": None,
            "tool_calls": [{"name": "execute_sql", "args": {"source": "erp"}}],
            "latency_ms": 1234.5, "values_ok": True, "trap": False, "dates_ok": None, "names_ok": None,
            "steps": [{"kind": "llm", "at_ms": 0, "ms": 1200, "input_tokens": 3453, "output_tokens": 26}],
        })
        db.finish_experiment(experiment_id, "done")

        with db.get_connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            experiment = cur.execute("SELECT * FROM experiments WHERE id = %s", (experiment_id,)).fetchone()
            answer = cur.execute("SELECT * FROM answers WHERE experiment_id = %s", (experiment_id,)).fetchone()
        assert (experiment["status"], experiment["config"], experiment["git_dirty"]) == ("done", {"split": "dev"}, False)
        assert experiment["duration_s"] >= 0
        assert answer["tool_calls"][0]["name"] == "execute_sql"
        assert (answer["values_ok"], answer["dates_ok"]) == (True, None)
        assert answer["steps"][0]["kind"] == "llm"
    finally:
        # Le test laisse les tables propres : les réponses d'abord, à cause de la clé étrangère
        with db.get_connection() as conn:
            conn.execute("DELETE FROM answers WHERE experiment_id = %s", (experiment_id,))
            conn.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))


def test_judgement_is_saved(app_db):
    experiment_id = db.insert_experiment("test_evaluation", {"split": "dev"}, "abc123", False)
    base = {"experiment_id": experiment_id, "family": "simple", "expected_behaviour": "answer",
            "certification": False, "error": None, "tool_calls": None, "latency_ms": 1.0, "steps": None,
            "values_ok": None, "trap": None, "dates_ok": None, "names_ok": None}
    try:
        db.insert_answer({**base, "question_id": "Q1", "answer": "13 599 646,63 € HT"})
        db.insert_answer({**base, "question_id": "Q2", "answer": None, "error": "TimeoutError"})
        db.insert_answer({**base, "question_id": "Q3", "answer": TOO_MANY_STEPS, "behaviour_ok": False})
        # La panne (Q2) n'a rien à juger, ni la réponse de secours (Q3), déjà comptée comme un échec
        assert [r["question_id"] for r in db.unjudged_answers(experiment_id)] == ["Q1"]

        db.save_judgement(experiment_id, "Q1", {"raison": "Donne le chiffre d'affaires.", "donne_resultat": True}, True)
        # Une fois jugée, la réponse ne revient plus : la commande peut être relancée sans rien refaire
        assert db.unjudged_answers(experiment_id) == []
        with db.get_connection() as conn:
            judge, ok = conn.execute(
                "SELECT judge, behaviour_ok FROM answers WHERE experiment_id = %s AND question_id = 'Q1'",
                (experiment_id,),
            ).fetchone()
        assert (judge["donne_resultat"], ok) == (True, True)
    finally:
        with db.get_connection() as conn:
            conn.execute("DELETE FROM answers WHERE experiment_id = %s", (experiment_id,))
            conn.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))


def test_reserve_refused_on_uncommitted_code():
    check_test_run({"split": "dev"}, dirty=True)   # le jeu de développement, lui, passe
    with pytest.raises(SystemExit, match="git_dirty"):
        check_test_run({"split": "test"}, dirty=True)


def test_reserve_refused_with_only():
    with pytest.raises(SystemExit, match="--only"):
        check_test_run({"split": "test", "only": ["Q15"]}, dirty=False)


def test_reserve_evaluated_once(app_db):
    experiment_id = db.insert_experiment("test_reserve", {"split": "test"}, "abc123", False)
    try:
        db.finish_experiment(experiment_id, "done")
        with pytest.raises(SystemExit, match="déjà évaluée"):
            check_test_run({"split": "test"}, dirty=False)
    finally:
        with db.get_connection() as conn:
            conn.execute("DELETE FROM experiments WHERE id = %s", (experiment_id,))
