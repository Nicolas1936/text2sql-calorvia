"""Tests de get_table_card sur les vraies bases (docker compose up -d) : clés primaire et
étrangères, nombre de lignes et valeurs des colonnes de codes."""
import pytest

from calorvia_t2sql.mcp_server import server, ontology
from mcp.server.mcpserver.exceptions import ToolError


@pytest.mark.parametrize(
    "source, table, primary_key",
    [
        ("compta", "ecriture", ["id_ecriture"]),
        # Clés composées : toutes les colonnes, dans l'ordre de la clé.
        ("erp", "PAR_CODE", ["COD_TYPE", "COD_VAL"]),
        ("paie", "salary_scales", ["salary_class", "valid_from"]),
    ],
)
def test_primary_key(skip_if_down, source, table, primary_key):
    """Lues dans information_schema, PostgreSQL cachait les clés à agent_ro : on recevait []."""
    skip_if_down(source)
    assert server.get_table_card(source, table)["primary_key"] == primary_key


@pytest.mark.parametrize(
    "source, table, foreign_key",
    [
        ("compta", "ecriture", {"column": "code_journal", "references": "journal.code_journal"}),
        # Une table peut se viser elle-même : un avoir pointe vers la facture qu'il corrige.
        ("erp", "VTE_FACT", {"column": "FAC_ID_ORIG", "references": "VTE_FACT.FAC_ID"}),
        ("paie", "employees", {"column": "manager_id", "references": "employees.employee_id"}),
    ],
)
def test_foreign_key(skip_if_down, source, table, foreign_key):
    skip_if_down(source)
    assert foreign_key in server.get_table_card(source, table)["foreign_keys"]


@pytest.mark.parametrize("source, table", [("erp", "VTE_FACT"), ("compta", "ecriture"), ("paie", "employees")])
def test_row_count(skip_if_down, source, table):
    skip_if_down(source)
    count = server.execute_sql(source, f"SELECT COUNT(*) AS n FROM {table}")["rows"][0][0]
    assert server.get_table_card(source, table)["row_count"] == count


def test_code_values(skip_if_down):
    skip_if_down("erp")
    codes = server.get_table_card("erp", "VTE_FACT")["code_values"]
    assert codes["FAC_TYPE"] == ["A", "F"]
    assert codes["FAC_STATUT"] == ["COMPTA", "EMISE"]
    assert "FAC_NUM" not in codes          # un numéro par facture : pas un code


@pytest.mark.parametrize("source, table", [("erp", "VDR_VENDEUR"), ("paie", "work_sites")])
def test_one_value_per_row_is_not_a_code(skip_if_down, source, table):
    """Petites tables : moins de 20 noms, e-mails ou adresses, mais presque un par ligne."""
    skip_if_down(source)
    assert server.get_table_card(source, table)["code_values"] == {}


def test_table_name_ignores_case(skip_if_down):
    skip_if_down("erp")
    assert server.get_table_card("erp", "vte_fact")["table"] == "VTE_FACT"


def test_unknown_table(skip_if_down):
    skip_if_down("erp")
    with pytest.raises(ToolError, match="Unknown table 'VTE_FACTURE'"):
        server.get_table_card("erp", "VTE_FACTURE")

def test_erp_columns_get_ontology_descriptions(skip_if_down):
    """L'ERP n'a aucun commentaire en base : la description vient de l'ontologie certifiée."""
    skip_if_down("erp")
    columns = {c["name"]: c["description"] for c in server.get_table_card("erp", "VTE_FACT")["columns"]}
    assert "POSITIF" in columns["FAC_TYPE"]


def test_card_has_ontology_terms(skip_if_down):
    skip_if_down("erp")
    card = server.get_table_card("erp", "VTE_FACT")
    assert [t["name"] for t in card["terms"]] == ["Invoice"]
    assert "Total Net Revenue" in [a["name"] for a in card["sql_attributes"]]


def test_table_missing_from_ontology():
    assert ontology.table_ontology("erp", "dbo", "NOPE") == {"columns": {}, "terms": [], "sql_attributes": []}
