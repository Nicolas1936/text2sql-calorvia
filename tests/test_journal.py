"""Tests du journal des requêtes : chaque appel à validate_sql et execute_sql laisse une ligne,
et une panne du journal ne bloque pas l'agent.

Les tests qui lisent le journal ont besoin de la base de l'application (docker compose up -d t2sql-postgres).
Ceux qui exécutent une requête ont aussi besoin de la base compta.
"""
import logging
import uuid

import psycopg
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from psycopg.rows import dict_row

from calorvia_t2sql import db
from calorvia_t2sql.config import settings
from calorvia_t2sql.mcp_server import journal, server

# Lu à l'import du fichier, avant que la fixture journal_off (conftest.py) ne l'efface.
JOURNAL_URL = settings.postgres_url


@pytest.fixture
def journal_on(monkeypatch):
    """Rallume le journal. Renvoie une question unique : elle retrouve les lignes du test,
    effacées à la fin pour laisser le journal propre."""
    if not JOURNAL_URL:
        pytest.skip("POSTGRES_URL absent du .env")
    monkeypatch.setattr(settings, "postgres_url", JOURNAL_URL)
    try:
        db.init_db()
    except psycopg.OperationalError:
        pytest.skip("Base du journal injoignable : docker compose up -d t2sql-postgres")
    question = f"test du journal {uuid.uuid4()}"
    yield question
    with db.get_connection() as conn:
        conn.execute("DELETE FROM query_log WHERE question = %s", (question,))


@pytest.fixture
def fake_schema(monkeypatch):
    """Schéma minimal de compta : la validation n'a plus besoin de la base compta."""
    monkeypatch.setattr(server, "_schema", lambda source: {"public": {"budget": {"version": "integer"}}})


def _logged(question):
    """Les lignes du journal d'un test, dans l'ordre d'écriture, en dictionnaires."""
    with db.get_connection() as conn:
        return conn.cursor(row_factory=dict_row).execute(
            "SELECT * FROM query_log WHERE question = %s ORDER BY id", (question,)
        ).fetchall()


# --- Sans journal : l'agent continue ------------------------------------------------

def test_journal_down_does_not_block(monkeypatch, fake_schema, caplog):
    monkeypatch.setattr(settings, "postgres_url", "postgresql://nobody:x@127.0.0.1:1/none")
    with caplog.at_level(logging.WARNING, logger=journal.__name__):
        result = server.validate_sql("compta", "SELECT version FROM budget")
    assert result == {"valid": True, "sql": "SELECT version FROM budget LIMIT 500"}
    assert "Journal unavailable" in caplog.text


# --- Avec journal : une ligne par appel ---------------------------------------------

def test_validated_query_is_logged(journal_on, fake_schema):
    server.validate_sql("compta", "SELECT version FROM budget", journal_on)
    [row] = _logged(journal_on)
    assert row["tool"] == "validate_sql"
    assert row["source"] == "compta"
    assert row["sql"] == "SELECT version FROM budget"
    assert row["validated_sql"] == "SELECT version FROM budget LIMIT 500"
    assert (row["status"], row["error"], row["row_count"]) == ("ok", None, None)
    assert row["duration_ms"] >= 0
    assert row["experiment_id"] is None      # usage normal : pas d'expérience


def test_experiment_id_is_logged(journal_on, fake_schema, monkeypatch):
    """Pendant une évaluation, le serveur MCP reçoit EXPERIMENT_ID : chaque ligne du journal le garde."""
    monkeypatch.setattr(settings, "experiment_id", 42)
    server.validate_sql("compta", "SELECT version FROM budget", journal_on)
    [row] = _logged(journal_on)
    assert row["experiment_id"] == 42


def test_refused_write_is_logged(journal_on, fake_schema):
    """Une tentative d'écriture laisse une trace, que l'outil renvoie le refus ou le lève."""
    assert server.validate_sql("compta", "DELETE FROM budget", journal_on)["valid"] is False
    with pytest.raises(ToolError, match="Only a SELECT"):
        server.execute_sql("compta", "DELETE FROM budget", journal_on)
    rows = _logged(journal_on)
    assert [(r["tool"], r["status"], r["error"], r["validated_sql"]) for r in rows] == [
        ("validate_sql", "refused", "Only a SELECT statement is allowed.", None),
        ("execute_sql", "refused", "Only a SELECT statement is allowed.", None),
    ]


def test_executed_query_is_logged(journal_on, skip_if_down):
    skip_if_down("compta")
    server.execute_sql("compta", "SELECT version FROM budget LIMIT 3", journal_on)
    [row] = _logged(journal_on)
    assert row["tool"] == "execute_sql"
    assert row["validated_sql"] == "SELECT version FROM budget LIMIT 3"
    assert (row["status"], row["error"], row["row_count"], row["truncated"]) == ("ok", None, 3, False)


# --- Ce que le modèle lit : max_rows_model lignes, le journal garde le nombre lu en base ------

def test_small_result_is_whole(journal_on, skip_if_down):
    skip_if_down("compta")
    result = server.execute_sql("compta", "SELECT generate_series(1, 3) AS n", journal_on)
    assert result == {"columns": ["n"], "rows": [[1], [2], [3]], "row_count": 3, "rows_returned": 3,
                      "truncated": False}


def test_model_sees_max_rows_model(journal_on, skip_if_down):
    """120 lignes en base : le modèle en lit 50, sait qu'il y en a 120, et qu'il doit calculer en SQL."""
    skip_if_down("compta")
    result = server.execute_sql("compta", "SELECT generate_series(1, 120) AS n", journal_on)
    assert len(result["rows"]) == result["rows_returned"] == settings.max_rows_model == 50
    assert (result["row_count"], result["truncated"]) == (120, True)
    assert result["hint"].startswith("Only 50 of 120 rows are shown.")
    [row] = _logged(journal_on)
    assert (row["row_count"], row["truncated"]) == (120, False)    # la base n'a pas été coupée


def test_over_max_rows_is_not_a_total(journal_on, skip_if_down):
    """Au-delà de max_rows, row_count s'arrête à 500 : le message le dit, pour que l'agent ne compte pas 500."""
    skip_if_down("compta")
    result = server.execute_sql("compta", "SELECT generate_series(1, 700) AS n", journal_on)
    assert (result["row_count"], result["rows_returned"], result["truncated"]) == (500, 50, True)
    assert result["hint"].startswith("Only 50 of more than 500 rows are shown.")
    [row] = _logged(journal_on)
    assert (row["row_count"], row["truncated"]) == (500, True)


def test_database_error_is_logged(journal_on, skip_if_down):
    """La requête passe la validation mais échoue dans la base : le journal garde le message."""
    skip_if_down("compta")
    with pytest.raises(ToolError, match="division by zero"):
        server.execute_sql("compta", "SELECT 1 / 0 AS x", journal_on)
    [row] = _logged(journal_on)
    assert row["status"] == "error"
    assert "division by zero" in row["error"]
    assert row["validated_sql"] == "SELECT 1 / 0 AS x LIMIT 501"
    assert row["row_count"] is None


def test_find_values_is_logged(journal_on, monkeypatch):
    result = [{"table": "CLI_CLIENT", "column": "CLI_NOM", "values": ["Distrinergie SA"]}]
    monkeypatch.setattr(server, "_find_values", lambda source, value, table: result)

    assert server.find_values("erp", "Distrinergie", "CLI_CLIENT", journal_on) == result
    [row] = _logged(journal_on)
    assert row["tool"] == "find_values"
    assert row["source"] == "erp"
    assert row["question"] == journal_on
    assert row["sql"] == ""
    assert row["tool_input"] == {"value": "Distrinergie", "table": "CLI_CLIENT"}
    assert (row["status"], row["row_count"], row["validated_sql"], row["truncated"]) == (
        "ok", 1, None, None,
    )
    assert row["duration_ms"] >= 0


def test_find_values_error_is_logged(journal_on, monkeypatch):
    def fail(source, value, table):
        raise ValueError("Unknown source")

    monkeypatch.setattr(server, "_find_values", fail)
    with pytest.raises(ToolError, match="Unknown source"):
        server.find_values("unknown", "Distrinergie", question=journal_on)

    [row] = _logged(journal_on)
    assert row["tool"] == "find_values"
    assert row["status"] == "error"
    assert row["error"] == "Unknown source"
    assert row["tool_input"] == {"value": "Distrinergie", "table": None}


def test_find_values_journal_down_does_not_block(monkeypatch, caplog):
    monkeypatch.setattr(settings, "postgres_url", "postgresql://nobody:x@127.0.0.1:1/none")
    monkeypatch.setattr(journal, "_db_ready", False)
    monkeypatch.setattr(
        server, "_find_values", lambda source, value, table: [{"table": "client"}]
    )

    with caplog.at_level(logging.WARNING, logger=journal.__name__):
        result = server.find_values("erp", "Distrinergie")

    assert result == [{"table": "client"}]
    assert "Journal unavailable" in caplog.text
