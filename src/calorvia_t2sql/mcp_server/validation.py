"""Validation du SQL envoyé par l'agent : un seul SELECT, des tables et colonnes qui existent,
avec une limite de lignes.

C'est la première barrière de sécurité du serveur MCP. Les autres sont le compte
agent_ro (droits SELECT seulement) et la transaction en lecture seule.
"""
from difflib import get_close_matches

import sqlglot
from sqlglot import exp
from sqlglot.errors import OptimizeError
from sqlglot.optimizer.qualify import qualify

# Dialectes acceptés : les noms sont ceux de sqlglot et de settings.sources.
SUPPORTED_DIALECTS = ("tsql", "postgres")

# Schéma d'une source : {schéma: {table: {colonne: type}}}, par exemple
# {"dbo": {"VTE_FACT": {"FAC_ID": "int", "FAC_NUM": "nvarchar", ...}, ...}}.
Schema = dict[str, dict[str, dict[str, str]]]


class InvalidSQL(ValueError):
    """Le SQL est refusé : le message explique pourquoi, pour que l'agent se corrige."""


def _check_tables(tree: exp.Expression, schema: Schema) -> list[str]:
    """Vérifie que chaque table citée existe. Renvoie les noms exacts des tables citées."""
    known = {t.lower(): t for tables in schema.values() for t in tables}
    ctes = {cte.alias.lower() for cte in tree.find_all(exp.CTE)}   # tables temporaires du WITH
    used = []
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if name in ctes:
            continue
        if name not in known:
            hint = get_close_matches(name, known, n=3)
            suggestion = f" Did you mean: {', '.join(known[h] for h in hint)}?" if hint else ""
            raise InvalidSQL(f"Unknown table '{table.name}'.{suggestion} Use list_tables to see the tables.")
        used.append(known[name])
    return used


def _check_columns(tree: exp.Expression, dialect: str, schema: Schema, tables: list[str]) -> None:
    """Vérifie que chaque colonne citée existe, avec qualify de sqlglot (alias, CTE, sous-requêtes)."""
    try:
        # On travaille sur une copie : qualify réécrit l'arbre, on ne veut que son verdict.
        qualify(tree.copy(), schema=schema, dialect=dialect, db=next(iter(schema)),
                validate_qualify_columns=True)
    except OptimizeError as e:
        raise InvalidSQL(
            f"{e}. Tables in the query: {', '.join(sorted(set(tables)))}. "
            "Use get_table_card to see their columns."
        ) from e


def validate(sql: str, dialect: str, max_rows: int, schema: Schema | None = None) -> str:
    """Retourne le SQL à exécuter (avec limite), ou lève InvalidSQL.

    Avec `schema`, vérifie aussi que les tables et les colonnes existent.
    """
    if dialect not in SUPPORTED_DIALECTS:
        raise InvalidSQL(f"Unknown dialect '{dialect}'.")

    # sqlglot lit le SQL comme un arbre : plus fiable qu'une recherche de mots-clés
    # (insensible à la casse, aux commentaires et aux espaces).
    try:
        statements = sqlglot.parse(sql, dialect=dialect)
    except sqlglot.errors.ParseError as e:
        raise InvalidSQL(f"SQL syntax error: {e}") from e

    # parse() renvoie une liste (une entrée par instruction séparée par ';').
    # Un ';' final ou un texte vide donne des None : on les écarte.
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise InvalidSQL("Exactly one statement is allowed.")

    # Liste blanche : seul un SELECT passe. Tout le reste (INSERT, UPDATE, DELETE,
    # DROP, EXEC...) est refusé sans avoir à les énumérer.
    tree = statements[0]
    if not isinstance(tree, exp.Select):
        raise InvalidSQL("Only a SELECT statement is allowed.")

    # SELECT ... INTO est un SELECT en apparence, mais il crée une table en SQL Server.
    if tree.find(exp.Into):
        raise InvalidSQL("SELECT ... INTO is not allowed.")

    # Les noms : d'abord les tables (qualify ne les vérifie pas), puis les colonnes.
    if schema is not None:
        tables = _check_tables(tree, schema)
        _check_columns(tree, dialect, schema, tables)

    # Limite de lignes : on la pose si elle manque, on la réduit si elle dépasse max_rows.
    # sqlglot range TOP (tsql) et LIMIT (postgres) au même endroit : args["limit"].
    limit = tree.args.get("limit")
    current = int(limit.expression.name) if limit and limit.expression.is_int else None
    if current is None or current > max_rows:
        tree = tree.limit(max_rows)

    # On renvoie le SQL réécrit par sqlglot (et non l'original) : ce qui est exécuté
    # est exactement ce qui a été validé.
    return tree.sql(dialect=dialect)