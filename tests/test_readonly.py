"""Tests de la lecture seule : la base refuse toute écriture, même si la validation
sqlglot est contournée. Ces tests ont besoin des trois bases (docker compose up -d)."""
import pytest
from calorvia_t2sql.mcp_server import server
from mcp.server.mcpserver.exceptions import ToolError


@pytest.fixture
def no_validation(monkeypatch):
    """Contourne la validation : execute_sql reçoit la requête telle quelle."""
    monkeypatch.setattr(server, "validate", lambda sql, *args: sql)
    
@pytest.mark.parametrize("source", ["erp", "compta", "paie"])
def test_select_still_works(no_validation, skip_if_down, source):
    skip_if_down(source)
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
def test_write_is_refused_by_the_database(no_validation, skip_if_down, source, sql, refusal):
    skip_if_down(source)
    with pytest.raises(ToolError, match=f"Database error.*{refusal}"):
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
def test_postgres_rights_hold_without_read_only_transaction(no_validation, skip_if_down, source, sql, refusal):
    skip_if_down(source)
    with pytest.raises(ToolError, match=f"Database error.*{refusal}"):
        server.execute_sql(source, sql)


@pytest.mark.parametrize("table", ["payslips", "payslip_lines", "salary_history"])
def test_individual_pay_is_not_readable(no_validation, skip_if_down, table):
    """Personne ne voit de paie individuelle : agent_ro ne lit pas ces tables
    (docker/postgres/20_paie_individual_pay.sql)."""
    skip_if_down("paie")
    with pytest.raises(ToolError, match=f"Database error.*permission denied for table {table}"):
        server.execute_sql("paie", f"SELECT COUNT(*) FROM {table}")

def test_commission_totals_are_readable(skip_if_down):
    """Un total de paie passe par une vue : agent_ro la lit, validation comprise, et chaque
    ligne regroupe au moins 5 personnes (docker/postgres/30_paie_commission_totals.sql)."""
    skip_if_down("paie")
    result = server.execute_sql("paie", "SELECT period_month, salespeople FROM commission_monthly_totals")
    assert result["row_count"] > 0
    assert all(salespeople >= 5 for _, salespeople in result["rows"])


def test_commission_totals_name_no_one(skip_if_down):
    """La vue ne donne que des totaux : ni personne, ni montant d'une personne."""
    skip_if_down("paie")
    result = server.execute_sql("paie", "SELECT * FROM commission_monthly_totals")
    assert result["columns"] == ["period_month", "salespeople", "commission_base", "commission_amount", "rate_pct"]


def test_absence_reason_is_not_readable(no_validation, skip_if_down):
    """Le motif d'une absence (maladie, accident du travail) est une donnée de santé :
    agent_ro ne lit pas timesheets.absence_code (docker/postgres/40_paie_absence_totals.sql)."""
    skip_if_down("paie")
    with pytest.raises(ToolError, match="Database error.*permission denied for table timesheets"):
        server.execute_sql("paie", "SELECT absence_code FROM timesheets")


def test_timesheets_stay_readable_without_absence_reason(skip_if_down):
    """Les autres colonnes de timesheets restent lisibles, validation comprise :
    les jours de télétravail d'avril et de mai 2026 (Q10)."""
    skip_if_down("paie")
    result = server.execute_sql(
        "paie",
        "SELECT COUNT(*) FROM timesheets WHERE work_location = 'TELE' "
        "AND work_date BETWEEN '2026-04-01' AND '2026-05-31'",
    )
    assert result["rows"] == [[823]]


def test_absence_totals_are_readable(skip_if_down):
    """Les absences passent par une vue de totaux : chaque ligne regroupe au moins 5 personnes."""
    skip_if_down("paie")
    result = server.execute_sql("paie", "SELECT period_month, absence_code, people FROM absence_monthly_totals")
    assert result["row_count"] > 0
    assert all(people >= 5 for _, _, people in result["rows"])


def test_absence_totals_name_no_one(skip_if_down):
    """La vue ne donne que des totaux par mois et par motif : ni personne, ni site."""
    skip_if_down("paie")
    result = server.execute_sql("paie", "SELECT * FROM absence_monthly_totals")
    assert result["columns"] == ["period_month", "absence_code", "people", "absence_days", "absence_hours"]
