"""Validation du SQL envoyé par l'agent : un seul SELECT, avec une limite de lignes.

C'est la première barrière de sécurité du serveur MCP. Les autres sont le compte
agent_ro (droits SELECT seulement) et la transaction en lecture seule.
"""
import sqlglot
from sqlglot import exp

# Dialectes acceptés : les noms sont ceux de sqlglot et de settings.sources.
SUPPORTED_DIALECTS = ("tsql", "postgres")


class InvalidSQL(ValueError):
    """Le SQL est refusé : le message explique pourquoi, pour que l'agent se corrige."""


def validate(sql: str, dialect: str, max_rows: int) -> str:
    """Retourne le SQL à exécuter (avec limite), ou lève InvalidSQL."""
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

    # Limite de lignes : on la pose si elle manque, on la réduit si elle dépasse max_rows.
    # sqlglot range TOP (tsql) et LIMIT (postgres) au même endroit : args["limit"].
    limit = tree.args.get("limit")
    current = int(limit.expression.name) if limit and limit.expression.is_int else None
    if current is None or current > max_rows:
        tree = tree.limit(max_rows)

    # On renvoie le SQL réécrit par sqlglot (et non l'original) : ce qui est exécuté
    # est exactement ce qui a été validé.
    return tree.sql(dialect=dialect)
    
    