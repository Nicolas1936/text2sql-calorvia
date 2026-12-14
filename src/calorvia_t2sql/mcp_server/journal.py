"""Journal des requêtes de l'agent : une ligne par appel à validate_sql ou execute_sql,
dans la table query_log de la base de l'application (POSTGRES_URL).

Le journal ne bloque jamais l'agent : si sa base ne répond pas, la requête s'exécute
quand même, et un avertissement est écrit sur stderr.
"""
import logging
import time
from contextlib import contextmanager

from calorvia_t2sql import db
from calorvia_t2sql.config import settings
from calorvia_t2sql.mcp_server.validation import InvalidSQL

log = logging.getLogger(__name__)

_db_ready = False       # init_db() une seule fois par démarrage du serveur


def write(entry):
    """Écrit une ligne du journal. Ne lève jamais d'exception : une panne est signalée sur stderr."""
    global _db_ready
    if not settings.postgres_url:
        return
    try:
        if not _db_ready:
            db.init_db()
            _db_ready = True
        db.insert_query_log(entry)
    except Exception as e:
        log.warning("Journal unavailable, query not logged: %s", e)
        
@contextmanager
def logged(tool, source, sql, question, tool_input=None):
    """Journalise un appel d'outil : le bloc `with` remplit `entry`, le journal ajoute
    la durée, le statut et l'erreur, puis écrit la ligne, même si le bloc lève une exception.

    InvalidSQL donne le statut 'refused', toute autre exception 'error'. L'exception est
    relancée telle quelle : le journal observe, il ne change pas la réponse de l'outil.
    """
    entry = {"tool": tool, "source": source, "question": question, "sql": sql,
             "tool_input": tool_input,
             "experiment_id": settings.experiment_id,
             "validated_sql": None, "status": "ok", "error": None,
             "row_count": None, "truncated": None}
    start = time.perf_counter()
    try:
        yield entry
    except InvalidSQL as e:
        entry.update(status="refused", error=str(e))
        raise
    except Exception as e:
        entry.update(status="error", error=str(e))
        raise
    finally:
        entry["duration_ms"] = round((time.perf_counter() - start) * 1000, 1)
        write(entry)
