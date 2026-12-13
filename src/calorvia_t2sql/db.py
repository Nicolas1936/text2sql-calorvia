"""Accès à la base de l'application (POSTGRES_URL) : le journal des requêtes, plus tard les expériences.
Même forme que calorvia_rag/db.py."""
import psycopg as pg
from psycopg.types.json import Jsonb

from calorvia_t2sql.config import settings


def get_connection(autocommit=True):
    # connect_timeout : si la base ne répond pas, on abandonne après 3 s au lieu d'attendre.
    return pg.connect(settings.postgres_url, autocommit=autocommit, connect_timeout=3)


def load_sql(name):
    return (settings.sql_statement_folder / name).read_text('utf-8')


def init_db():
    """Crée les tables qui manquent (sql/schema.sql). Sans effet sur celles qui existent."""
    with get_connection() as conn:
        conn.execute(load_sql('schema.sql'))


def insert_query_log(entry):
    """Une ligne du journal. `entry` est un dict avec une clé par colonne (sauf id et logged_at)."""
    values = dict(entry)
    if values.get("tool_input") is not None:
        values["tool_input"] = Jsonb(values["tool_input"])
    with get_connection() as conn:
        conn.execute(
            '''INSERT INTO query_log (tool, source, question, sql, tool_input, validated_sql, status, error,
                                      row_count, truncated, duration_ms, experiment_id)
               VALUES (%(tool)s, %(source)s, %(question)s, %(sql)s, %(tool_input)s, %(validated_sql)s, %(status)s, %(error)s,
                       %(row_count)s, %(truncated)s, %(duration_ms)s, %(experiment_id)s)''',
            values,
        )
