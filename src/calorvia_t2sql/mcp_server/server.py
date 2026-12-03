"""Serveur MCP en lecture seule pour les trois sources Calorvia."""
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine, text

from calorvia_t2sql.config import settings

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import DBAPIError

from calorvia_t2sql.mcp_server.validation import validate

mcp = MCPServer("calorvia-sources")

def _make_engine(src: dict):
    # pymssql sait limiter la durée d'une requête ; PostgreSQL le fera dans la transaction.
    connect_args = {"timeout": settings.query_timeout_s} if src["dialect"] == "tsql" else {}
    return create_engine(src["url"], pool_pre_ping=True, connect_args=connect_args)


engines = {name: _make_engine(src) for name, src in settings.sources.items()}

@mcp.tool()
def list_sources() -> list[dict]:
    """Liste les sources de données disponibles et leur dialecte SQL."""
    return [
        {"source": name, "dialect": src["dialect"]}
        for name, src in settings.sources.items()
    ]

def _check_source(source: str) -> None:
    if source not in engines:
        raise ValueError(f"Unknown source '{source}'. Available: {list(engines)}")

@mcp.tool()
def list_tables(source: str) -> list[dict]:
    """Liste les tables d'une source ('erp', 'compta' ou 'paie')."""
    _check_source(source)
    sql = """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_type = 'BASE TABLE'
          AND table_schema NOT IN ('pg_catalog', 'information_schema', 'sys')
        ORDER BY table_schema, table_name
    """
    with engines[source].connect() as conn:
        rows = conn.execute(text(sql)).fetchall()
    return [{"schema": schema, "table": table} for schema, table in rows]


def _jsonable(value):
    """Rend une valeur SQL sérialisable en JSON, sans perdre de précision sur les montants."""
    if isinstance(value, Decimal):
        return str(value)                 # "13599646.63", pas un float approximatif
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


@mcp.tool()
def execute_sql(source: str, sql: str) -> dict:
    """Exécute un SELECT sur une source ('erp', 'compta' ou 'paie').

    Un seul SELECT est autorisé. Utilise la syntaxe du dialecte de la source
    (voir list_sources) : TOP pour tsql, LIMIT pour postgres.
    """
    _check_source(source)
    dialect = settings.sources[source]["dialect"]
    safe_sql = validate(sql, dialect, settings.max_rows + 1)   # lève InvalidSQL si refusé

    try:
        # Sortie du `with` sans commit : SQLAlchemy fait un rollback, rien n'est jamais écrit.
        with engines[source].connect() as conn:
            if dialect == "postgres":
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text(f"SET LOCAL statement_timeout = {int(settings.query_timeout_s) * 1000}"))
            result = conn.execute(text(safe_sql))
            columns = list(result.keys())
            rows = result.fetchmany(settings.max_rows + 1)
    except DBAPIError as e:
        # On renvoie le message de la base : l'agent s'en sert pour corriger sa requête.
        raise ValueError(f"Database error: {e.orig}") from e

    truncated = len(rows) > settings.max_rows
    rows = rows[: settings.max_rows]
    return {
        "columns": columns,
        "rows": [[_jsonable(v) for v in row] for row in rows],
        "row_count": len(rows),
        "truncated": truncated,
    }
    
def _find_table(source: str, table: str) -> tuple[str, str]:
    """Retrouve (schéma, nom exact) d'une table, sans tenir compte de la casse."""
    for t in list_tables(source):
        if t["table"].lower() == table.lower():
            return t["schema"], t["table"]
    raise ValueError(f"Unknown table '{table}' in source '{source}'. Use list_tables to see the tables.")


@mcp.tool()
def get_table_card(source: str, table: str) -> dict:
    """Fiche d'une table : description, colonnes (type, commentaire) et 3 lignes d'exemple."""
    _check_source(source)
    schema, name = _find_table(source, table)
    engine = engines[source]
    dialect = settings.sources[source]["dialect"]

    if dialect == "postgres":
        # col_description / obj_description lisent les commentaires posés dans la base.
        columns_sql = """
            SELECT c.column_name, c.data_type, c.is_nullable,
                   col_description(format('%I.%I', c.table_schema, c.table_name)::regclass::oid, c.ordinal_position)
            FROM information_schema.columns c
            WHERE c.table_schema = :schema AND c.table_name = :name
            ORDER BY c.ordinal_position
        """
        table_comment_sql = (
            "SELECT obj_description("
            "CAST(format('%I.%I', CAST(:schema AS text), CAST(:name AS text)) AS regclass), 'pg_class')"
        )
    else:
        # L'ERP n'a aucun commentaire dans la base : description à NULL.
        columns_sql = """
            SELECT column_name, data_type, is_nullable, NULL
            FROM information_schema.columns
            WHERE table_schema = :schema AND table_name = :name
            ORDER BY ordinal_position
        """
        table_comment_sql = None

    params = {"schema": schema, "name": name}
    with engine.connect() as conn:
        columns = [
            {"name": n, "type": t, "nullable": nul == "YES", "description": d}
            for n, t, nul, d in conn.execute(text(columns_sql), params)
        ]
        description = conn.execute(text(table_comment_sql), params).scalar() if table_comment_sql else None

    # Exemples : on liste les colonnes une à une (jamais SELECT *) et on passe par execute_sql,
    # donc par la validation et la transaction en lecture seule.
    quote = engine.dialect.identifier_preparer.quote
    cols = ", ".join(quote(c["name"]) for c in columns)
    sample = execute_sql(source, f"SELECT {cols} FROM {quote(schema)}.{quote(name)} LIMIT 3")

    return {
        "source": source, "schema": schema, "table": name, "description": description,
        "columns": columns, "sample_rows": sample["rows"],
    }

if __name__ == "__main__":
    mcp.run()