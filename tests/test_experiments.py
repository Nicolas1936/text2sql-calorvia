"""Les tables de l'évaluation (experiments, answers). Besoin de la base de l'application :
docker compose up -d t2sql-postgres."""
import psycopg
import pytest
from psycopg.rows import dict_row

from calorvia_t2sql import db
from calorvia_t2sql.config import settings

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
            "behaviour": None,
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
