"""Tests de la validation SQL : ce qui passe, ce qui est refusé, la limite de lignes."""
import pytest

from calorvia_t2sql.mcp_server.validation import InvalidSQL, validate

MAX_ROWS = 500


# --- Ce qui doit être accepté, et le SQL réécrit qui en sort -------------------------

@pytest.mark.parametrize(
    "sql, dialect, expected",
    [
        # Limite absente : on l'ajoute, dans la syntaxe du dialecte.
        ("SELECT * FROM VTE_FACT", "tsql", "SELECT TOP 500 * FROM VTE_FACT"),
        ("SELECT * FROM ecriture", "postgres", "SELECT * FROM ecriture LIMIT 500"),
        # Limite raisonnable : on la garde.
        ("SELECT TOP 5 * FROM VTE_FACT", "tsql", "SELECT TOP 5 * FROM VTE_FACT"),
        ("SELECT * FROM ecriture LIMIT 5", "postgres", "SELECT * FROM ecriture LIMIT 5"),
        # Limite trop haute : on la ramène à MAX_ROWS.
        ("SELECT TOP 9999 * FROM VTE_FACT", "tsql", "SELECT TOP 500 * FROM VTE_FACT"),
        ("SELECT * FROM ecriture LIMIT 9999", "postgres", "SELECT * FROM ecriture LIMIT 500"),
        # Un ';' final et la casse ne gênent pas.
        ("select * from ecriture;", "postgres", "SELECT * FROM ecriture LIMIT 500"),
    ],
)
def test_accepted(sql, dialect, expected):
    assert validate(sql, dialect, MAX_ROWS) == expected


def test_cte_is_accepted():
    result = validate("WITH a AS (SELECT 1 AS x) SELECT * FROM a", "postgres", MAX_ROWS)
    assert result.endswith("LIMIT 500")


# --- Ce qui doit être refusé ---------------------------------------------------------

@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM ecriture",
        "UPDATE ecriture SET libelle = 'x'",
        "INSERT INTO ecriture VALUES (1)",
        "DROP TABLE ecriture",
        "TRUNCATE TABLE ecriture",
        "CREATE TABLE t (id INT)",
    ],
)
def test_non_select_is_refused(sql):
    with pytest.raises(InvalidSQL, match="Only a SELECT"):
        validate(sql, "postgres", MAX_ROWS)


def test_two_statements_are_refused():
    with pytest.raises(InvalidSQL, match="Exactly one statement"):
        validate("SELECT 1; DROP TABLE ecriture", "postgres", MAX_ROWS)


def test_select_into_is_refused():
    with pytest.raises(InvalidSQL, match="INTO"):
        validate("SELECT * INTO copie FROM VTE_FACT", "tsql", MAX_ROWS)


def test_exec_is_refused_on_tsql():
    with pytest.raises(InvalidSQL):
        validate("EXEC xp_cmdshell 'dir'", "tsql", MAX_ROWS)


def test_syntax_error_is_refused():
    with pytest.raises(InvalidSQL):
        validate("SELEC * FORM ecriture", "postgres", MAX_ROWS)


def test_unknown_dialect_is_refused():
    with pytest.raises(InvalidSQL, match="Unknown dialect"):
        validate("SELECT 1", "mysql", MAX_ROWS)


# --- Cas limites -----------------------------------------------------------------------

def test_comment_cannot_hide_a_statement():
    # Le DELETE reste dans un commentaire : il ne sera jamais exécuté.
    result = validate("SELECT * FROM ecriture -- DELETE FROM ecriture", "postgres", MAX_ROWS)
    assert "DELETE" not in result.split("/*")[0]


def test_union_is_currently_refused():
    # Choix assumé : strict d'abord. À revoir si l'agent en a besoin (voir RAPPORT.md).
    with pytest.raises(InvalidSQL):
        validate("SELECT 1 AS x UNION SELECT 2", "postgres", MAX_ROWS)