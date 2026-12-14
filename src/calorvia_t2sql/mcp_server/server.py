"""Serveur MCP en lecture seule pour les trois sources Calorvia."""
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from sqlalchemy import create_engine, text

from calorvia_t2sql.config import settings

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import DBAPIError

from calorvia_t2sql.mcp_server.validation import InvalidSQL, validate
from calorvia_t2sql.mcp_server import journal, ontology

from functools import cache, wraps
from typing import Any

mcp = MCPServer("calorvia-sources")

def tool(fn):
    """Déclare un outil MCP dont les erreurs prévues atteignent l'agent.

    mcp 2.x ne transmet au modèle que le message d'une ToolError : pour toute autre
    exception, il n'envoie que « Error executing tool <nom> ». Une ValueError (dont
    InvalidSQL et « Database error ») devient donc une ToolError, avec le même message.
    Le journal l'a notée avant la conversion : son statut reste 'refused' ou 'error'.
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as e:
            raise ToolError(str(e)) from e
    return mcp.tool()(wrapper)

def _make_engine(src: dict):
    # pymssql sait limiter la durée d'une requête ; PostgreSQL le fera dans la transaction.
    connect_args = {"timeout": settings.query_timeout_s} if src["dialect"] == "tsql" else {}
    return create_engine(src["url"], pool_pre_ping=True, connect_args=connect_args)


engines = {name: _make_engine(src) for name, src in settings.sources.items()}

@tool
def list_sources() -> list[dict]:
    """Liste les sources de données disponibles et leur dialecte SQL."""
    return [
        {"source": name, "dialect": src["dialect"]}
        for name, src in settings.sources.items()
    ]

def _check_source(source: str) -> None:
    if source not in engines:
        raise ValueError(f"Unknown source '{source}'. Available: {list(engines)}")

@cache
def _schema(source: str) -> dict:
    """Schéma d'une source, {schéma: {table: {colonne: type}}}, lu une seule fois.

    information_schema ne montre que les colonnes lisibles par agent_ro : une colonne
    interdite (iban...) est donc refusée comme inconnue par la validation. Les vues
    comptent comme des tables : agent_ro lit par elles des totaux de paie, jamais la
    paie d'une personne (docker/postgres/30_paie_commission_totals.sql).
    """
    with engines[source].connect() as conn:
        rows = conn.execute(text(
            "SELECT c.table_schema, c.table_name, c.column_name, c.data_type "
            "FROM information_schema.columns c "
            "JOIN information_schema.tables t "
            "  ON t.table_schema = c.table_schema AND t.table_name = c.table_name "
            "WHERE t.table_type IN ('BASE TABLE', 'VIEW') "
            "  AND c.table_schema NOT IN ('pg_catalog', 'information_schema', 'sys')"
        )).fetchall()
    schema = {}
    for sch, table, column, data_type in rows:
        schema.setdefault(sch, {}).setdefault(table, {})[column] = data_type
    return schema

@cache
def _row_counts(source: str) -> dict[tuple[str, str], int]:
    """Nombre de lignes de chaque table, {(schéma, table): n}, compté une seule fois.

    COUNT(*) est exact et le même dans les deux moteurs ; les bases ne changent pas
    pendant le projet, donc @cache suffit (redémarrer le serveur si elles changent).
    """
    quote = engines[source].dialect.identifier_preparer.quote
    counts = {}
    with engines[source].connect() as conn:
        for schema, tables in _schema(source).items():
            for name in tables:
                sql = f"SELECT COUNT(*) FROM {quote(schema)}.{quote(name)}"
                counts[(schema, name)] = conn.execute(text(sql)).scalar()
    return counts

@tool
def list_tables(source: str) -> list[dict]:
    """Liste les tables et les vues d'une source ('erp', 'compta' ou 'paie'), avec leur nombre de lignes."""
    _check_source(source)
    sql = """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_type IN ('BASE TABLE', 'VIEW')
          AND table_schema NOT IN ('pg_catalog', 'information_schema', 'sys')
        ORDER BY table_schema, table_name
    """
    with engines[source].connect() as conn:
        rows = conn.execute(text(sql)).fetchall()
    counts = _row_counts(source)
    return [
        {"schema": schema, "table": table, "row_count": counts.get((schema, table))}
        for schema, table in rows
    ]


def _jsonable(value):
    """Rend une valeur SQL sérialisable en JSON, sans perdre de précision sur les montants."""
    if isinstance(value, Decimal):
        return str(value)                 # "13599646.63", pas un float approximatif
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value

def _protect(conn, dialect: str) -> None:
    """PostgreSQL : transaction en lecture seule et durée maximale par requête."""
    if dialect == "postgres":
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout = {int(settings.query_timeout_s) * 1000}"))


def _execute(source: str, sql: str, entry: dict) -> dict:
    """Valide puis exécute un SELECT. Note dans `entry` ce qui part au journal."""

    _check_source(source)
    dialect = settings.sources[source]["dialect"]
    safe_sql = validate(sql, dialect, settings.max_rows + 1, _schema(source))   # lève InvalidSQL si refusé
    entry["validated_sql"] = safe_sql

    try:
        # Sortie du `with` sans commit : SQLAlchemy fait un rollback, rien n'est jamais écrit.
        with engines[source].connect() as conn:
            _protect(conn, dialect)
            result = conn.execute(text(safe_sql))
            columns = list(result.keys())
            rows = result.fetchmany(settings.max_rows + 1)
    except DBAPIError as e:
        # On renvoie le message de la base : l'agent s'en sert pour corriger sa requête.
        raise ValueError(f"Database error: {e.orig}") from e

    over_max = len(rows) > settings.max_rows
    rows = rows[: settings.max_rows]
    entry.update(row_count=len(rows), truncated=over_max)     # le journal garde le nombre lu en base

    # Le modèle ne lit que les premières lignes : 500 lignes, c'est jusqu'à 15 000 tokens de contexte.
    shown = rows[: settings.max_rows_model]
    result = {
        "columns": columns,
        "rows": [[_jsonable(v) for v in row] for row in shown],
        "row_count": len(rows),
        "rows_returned": len(shown),
        "truncated": over_max or len(shown) < len(rows),
    }
    if result["truncated"]:
        # Au-delà de max_rows, row_count n'est pas le total : le dire, pour que l'agent ne le prenne pas pour un compte
        total = f"more than {settings.max_rows}" if over_max else str(len(rows))
        result["hint"] = (f"Only {len(shown)} of {total} rows are shown. To count or add up, compute it "
                          "in SQL (COUNT, SUM, GROUP BY) instead of reading the rows.")
    return result

@tool
def execute_sql(source: str, sql: str, question: str | None = None) -> dict[str, Any]:
    """Exécute un SELECT sur une source ('erp', 'compta' ou 'paie').

    Un seul SELECT est autorisé. Utilise la syntaxe du dialecte de la source
    (voir list_sources) : TOP pour tsql, LIMIT pour postgres.
    Seules les premières lignes du résultat sont renvoyées (rows_returned) ; row_count
    donne leur nombre. Si truncated vaut true, il manque des lignes : calcule en SQL
    (COUNT, SUM, GROUP BY) au lieu de les lire.
    `question` : la question de l'utilisateur, recopiée telle quelle. Elle est notée
    dans le journal des requêtes avec le SQL.
    """
    with journal.logged("execute_sql", source, sql, question) as entry:
        return _execute(source, sql, entry)


# Types de colonnes texte, dans les deux moteurs (information_schema.columns.data_type).
TEXT_TYPES = {"character varying", "text", "character", "varchar", "nvarchar", "char", "nchar"}

# Au-delà, ce n'est plus une liste de codes que l'agent peut lire d'un coup d'œil.
CODE_MAX_VALUES = 20

@cache
def _code_values(source: str, schema: str, name: str) -> dict[str, list]:
    """Valeurs des colonnes de codes d'une table, {colonne: [valeurs]}, lues une seule fois.

    Colonne de codes : du texte, au plus CODE_MAX_VALUES valeurs différentes, chacune
    utilisée en moyenne au moins deux fois (statut, type, pays...). Cette dernière
    condition écarte les noms, adresses et e-mails des petites tables.
    """
    text_columns = [c for c, t in _schema(source)[schema][name].items() if t in TEXT_TYPES]
    if not text_columns:
        return {}
    quote = engines[source].dialect.identifier_preparer.quote
    table = f"{quote(schema)}.{quote(name)}"

    # Une seule requête compte les valeurs différentes de toutes les colonnes texte.
    counts_sql = "SELECT " + ", ".join(f"COUNT(DISTINCT {quote(c)})" for c in text_columns) + f" FROM {table}"
    counts = _execute(source, counts_sql, {})["rows"][0]
    row_count = _row_counts(source)[(schema, name)]

    values = {}
    for column, n in zip(text_columns, counts):
        if 1 <= n <= CODE_MAX_VALUES and 2 * n <= row_count:
            q = quote(column)
            sql = f"SELECT DISTINCT {q} FROM {table} WHERE {q} IS NOT NULL ORDER BY {q}"
            values[column] = [row[0] for row in _execute(source, sql, {})["rows"]]
    return values


def _find_table(source: str, table: str) -> tuple[str, str]:
    """Retrouve (schéma, nom exact) d'une table, sans tenir compte de la casse."""
    for t in list_tables(source):
        if t["table"].lower() == table.lower():
            return t["schema"], t["table"]
    raise ValueError(f"Unknown table '{table}' in source '{source}'. Use list_tables to see the tables.")


@tool
def get_table_card(source: str, table: str) -> dict[str, Any]:
    """Fiche d'une table : description, nombre de lignes, colonnes (type, description), clés primaire
    et étrangères, valeurs des colonnes de codes, 3 lignes d'exemple, et les termes de l'ontologie
    certifiée qui représentent la table, avec leurs attributs SQL (définitions et formules métier)."""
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
        # Le catalogue, pas information_schema : PostgreSQL y cache les clés à agent_ro.
        pk_sql = """
            SELECT a.attname
            FROM pg_constraint c
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
            WHERE c.contype = 'p'
              AND c.conrelid = CAST(format('%I.%I', CAST(:schema AS text), CAST(:name AS text)) AS regclass)
            ORDER BY array_position(c.conkey, a.attnum)
        """
        # conkey : les colonnes d'ici ; confkey : les colonnes visées. unnest les déplie côte à côte.
        fk_sql = """
            SELECT a.attname, cf.relname, af.attname
            FROM pg_constraint c
            CROSS JOIN unnest(c.conkey, c.confkey) AS k(col, ref_col)
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.col
            JOIN pg_class cf ON cf.oid = c.confrelid
            JOIN pg_attribute af ON af.attrelid = c.confrelid AND af.attnum = k.ref_col
            WHERE c.contype = 'f'
              AND c.conrelid = CAST(format('%I.%I', CAST(:schema AS text), CAST(:name AS text)) AS regclass)
            ORDER BY a.attnum
        """
    else:
        # L'ERP n'a aucun commentaire dans la base : description à NULL.
        columns_sql = """
            SELECT column_name, data_type, is_nullable, NULL
            FROM information_schema.columns
            WHERE table_schema = :schema AND table_name = :name
            ORDER BY ordinal_position
        """

        table_comment_sql = None

        pk_sql = """
            SELECT kcu.COLUMN_NAME
            FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
            JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
              ON kcu.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA AND kcu.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
            WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY' AND tc.TABLE_SCHEMA = :schema AND tc.TABLE_NAME = :name
            ORDER BY kcu.ORDINAL_POSITION
        """
        # Le catalogue : INFORMATION_SCHEMA de SQL Server n'a pas POSITION_IN_UNIQUE_CONSTRAINT,
        # qui associe une colonne à la colonne visée. sys.foreign_key_columns le fait directement.
        fk_sql = """
            SELECT COL_NAME(fkc.parent_object_id, fkc.parent_column_id),
                   OBJECT_NAME(fkc.referenced_object_id),
                   COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id)
            FROM sys.foreign_key_columns fkc
            WHERE fkc.parent_object_id = OBJECT_ID(QUOTENAME(:schema) + '.' + QUOTENAME(:name))
            ORDER BY fkc.parent_column_id
        """

    params = {"schema": schema, "name": name}
    with engine.connect() as conn:
        columns = [
            {"name": n, "type": t, "nullable": nul == "YES", "description": d}
            for n, t, nul, d in conn.execute(text(columns_sql), params)
        ]
        description = conn.execute(text(table_comment_sql), params).scalar() if table_comment_sql else None
        primary_key = [column for (column,) in conn.execute(text(pk_sql), params)]
        foreign_keys = [
            {"column": column, "references": f"{ref_table}.{ref_column}"}
            for column, ref_table, ref_column in conn.execute(text(fk_sql), params)
        ]

    # Déjà compté par list_tables (appelée par _find_table) : aucune requête de plus, grâce à @cache.
    row_count = _row_counts(source).get((schema, name))

    # Statuts, types, pays... : l'agent écrit WHERE FAC_STATUT = 'EMISE' sans deviner la valeur.
    code_values = _code_values(source, schema, name)

    # Exemples : on liste les colonnes une à une (jamais SELECT *) et on passe par _execute,
    # donc par la validation et la transaction en lecture seule. Le journal ne garde que
    # le SQL écrit par l'agent : l'entrée {} est jetée.
    quote = engine.dialect.identifier_preparer.quote
    cols = ", ".join(quote(c["name"]) for c in columns)
    sample = _execute(source, f"SELECT {cols} FROM {quote(schema)}.{quote(name)} LIMIT 3", {})

    # L'ontologie certifiée : sa description d'une colonne passe avant le commentaire de la base
    # (l'ERP n'en a aucun) ; les termes de la table et leurs attributs SQL s'ajoutent à la fiche.
    onto = ontology.table_ontology(source, schema, name)
    for c in columns:
        c["description"] = onto["columns"].get(c["name"]) or c["description"]

    return {
        "source": source, "schema": schema, "table": name, "description": description,
        "row_count": row_count,
        "columns": columns, "primary_key": primary_key, "foreign_keys": foreign_keys,
        "code_values": code_values,
        "sample_rows": sample["rows"],
        "terms": onto["terms"],
        "sql_attributes": onto["sql_attributes"],
    }


@tool
def find_values(
    source: str,
    value: str,
    table: str | None = None,
    question: str | None = None,
) -> list[dict]:
    """Cherche un texte (nom de client, de fournisseur, code, lot, libellé...) dans les colonnes
    texte d'une source, sans tenir compte de la casse. Renvoie les tables et colonnes où il
    apparaît, avec jusqu'à 5 valeurs exactes. À utiliser avant d'écrire un WHERE sur un nom,
    pour connaître la bonne colonne et l'orthographe exacte. `table` limite la recherche à une table.
    `question` est la question d'origine, si l'agent la transmet ; la valeur recherchée et la table
    sont conservées dans `tool_input` du journal.
    """
    with journal.logged(
        "find_values", source, "", question,
        tool_input={"value": value, "table": table},
    ) as entry:
        found = _find_values(source, value, table)
        entry.update(row_count=len(found))
        return found


def _find_values(source: str, value: str, table: str | None = None) -> list[dict]:
    _check_source(source)
    value = value.strip()
    if len(value) < 3:
        raise ValueError("The value must have at least 3 characters.")
    dialect = settings.sources[source]["dialect"]
    engine = engines[source]
    quote = engine.dialect.identifier_preparer.quote

    # Tables autorisées : une seule si demandée (vérifiée par _find_table), sinon toutes.
    if table:
        tables = {_find_table(source, table)}
    else:
        tables = {(t["schema"], t["table"]) for t in list_tables(source)}

    # % et _ sont des jokers de LIKE : on les neutralise pour chercher le texte tel quel.
    escaped = value.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    params = {"pattern": f"%{escaped}%"}

    found = []
    with engine.connect() as conn:
        _protect(conn, dialect)
        columns = conn.execute(text(
            "SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns "
            "ORDER BY table_schema, table_name, ordinal_position"
        )).fetchall()
        for schema, name, column, data_type in columns:
            if (schema, name) not in tables or data_type not in TEXT_TYPES:
                continue
            # Noms de table et de colonne : lus dans le catalogue, jamais fournis par l'agent.
            col, target = quote(column), f"{quote(schema)}.{quote(name)}"
            where = f"LOWER({col}) LIKE :pattern ESCAPE '\\'"
            if dialect == "tsql":
                sql = f"SELECT DISTINCT TOP 5 {col} FROM {target} WHERE {where}"
            else:
                sql = f"SELECT DISTINCT {col} FROM {target} WHERE {where} LIMIT 5"
            values = [v for (v,) in conn.execute(text(sql), params)]
            if values:
                found.append({"table": name, "column": column, "values": values})
    return found


@tool
def validate_sql(source: str, sql: str, question: str | None = None) -> dict[str, Any]:
    """Vérifie une requête SANS l'exécuter : un seul SELECT, tables et colonnes existantes,
    limite de lignes. À appeler avant execute_sql. Renvoie {"valid": true, "sql": ...}
    avec la requête telle qu'elle sera exécutée, ou {"valid": false, "error": ...}
    avec la raison du refus, pour corriger la requête.
    `question` : la question de l'utilisateur, recopiée telle quelle, pour le journal.
    """
    with journal.logged("validate_sql", source, sql, question) as entry:
        _check_source(source)
        dialect = settings.sources[source]["dialect"]
        try:
            safe_sql = validate(sql, dialect, settings.max_rows, _schema(source))
        except InvalidSQL as e:
            # Pour l'agent, un refus est une réponse normale ; le journal le note quand même 'refused'.
            entry.update(status="refused", error=str(e))
            return {"valid": False, "error": str(e)}
        entry["validated_sql"] = safe_sql
        return {"valid": True, "sql": safe_sql}


if __name__ == "__main__":
    mcp.run()
