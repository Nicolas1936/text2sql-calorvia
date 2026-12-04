"""Tests de la lecture seule : la base refuse toute écriture, même si la validation
sqlglot est contournée. Ces tests ont besoin des trois bases (docker compose up -d)."""
import pytest
from calorvia_t2sql.mcp_server import server

from functools import cache

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


@cache
def _reachable(source: str) -> bool:
    """La base répond-elle ? Testé une seule fois par source grâce à @cache."""
    try:
        with server.engines[source].connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except DBAPIError:
        return False


def _skip_if_down(source: str) -> None:
    if not _reachable(source):
        pytest.skip(f"Base '{source}' injoignable : lancer docker compose up -d")



@pytest.fixture
def no_validation(monkeypatch):
    """Contourne la validation : execute_sql reçoit la requête telle quelle."""
    monkeypatch.setattr(server, "validate", lambda sql, *args: sql)
    
@pytest.mark.parametrize("source", ["erp", "compta", "paie"])
def test_select_still_works(no_validation, source):
    _skip_if_down(source)
    assert server.execute_sql(source, "SELECT 1 AS x")["rows"] == [[1]]
    
@pytest.mark.parametrize(
    "source, sql, refusal",
    [
        # PostgreSQL : la transaction en lecture seule refuse en premier.
        ("compta", "DELETE FROM budget WHERE 1 = 0", "read-only transaction"),
        ("compta", "UPDATE budget SET version = version WHERE 1 = 0", "read-only transaction"),
        ("compta", "CREATE TABLE essai_ro (id int)", "read-only transaction"),
        ("paie", "DELETE FROM payslips WHERE 1 = 0", "read-only transaction"),
        # SQL Server : pas de lecture seule, ce sont les droits d'agent_ro.
        ("erp", "DELETE FROM PAR_CODE WHERE 1 = 0", "DELETE permission was denied"),
        ("erp", "UPDATE PAR_CODE SET COD_LIB = COD_LIB WHERE 1 = 0", "UPDATE permission was denied"),
        ("erp", "CREATE TABLE essai_ro (id int)", "CREATE TABLE permission denied"),
        ("erp", "SELECT * INTO essai_ro FROM PAR_CODE WHERE 1 = 0", "CREATE TABLE permission denied"),
        ("erp", "EXEC xp_cmdshell 'dir'", "EXECUTE permission was denied"),
    ],
)
def test_write_is_refused_by_the_database(no_validation, source, sql, refusal):
    _skip_if_down(source)
    with pytest.raises(ValueError, match=f"Database error.*{refusal}"):
        server.execute_sql(source, sql)
        
@pytest.mark.parametrize(
    "source, sql, refusal",
    [
        ("compta", "SET TRANSACTION READ WRITE; DELETE FROM budget WHERE 1 = 0",
         "permission denied for table budget"),
        ("compta", "SET TRANSACTION READ WRITE; CREATE TABLE essai_ro (id int)",
         "permission denied for schema public"),
        ("paie", "SET TRANSACTION READ WRITE; DELETE FROM payslips WHERE 1 = 0",
         "permission denied for table payslips"),
    ],
)
def test_postgres_rights_hold_without_read_only_transaction(no_validation, source, sql, refusal):
    _skip_if_down(source)
    with pytest.raises(ValueError, match=f"Database error.*{refusal}"):
        server.execute_sql(source, sql)