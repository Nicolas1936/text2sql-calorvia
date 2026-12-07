"""Réglages communs à tous les tests."""
from functools import cache

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from calorvia_t2sql.config import settings
from calorvia_t2sql.mcp_server import server


@pytest.fixture(autouse=True)
def journal_off(monkeypatch):
    """Les tests ne remplissent pas le journal de l'agent : sans POSTGRES_URL, journal.write
    ne fait rien. test_journal.py le rallume avec sa fixture `journal_on`."""
    monkeypatch.setattr(settings, "postgres_url", None)


@cache
def _reachable(source: str) -> bool:
    """La base répond-elle ? Testé une seule fois par source grâce à @cache."""
    try:
        with server.engines[source].connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except DBAPIError:
        return False


@pytest.fixture
def skip_if_down():
    """Saute le test si la base d'une source ne répond pas : skip_if_down("compta")."""
    def check(source: str) -> None:
        if not _reachable(source):
            pytest.skip(f"Base '{source}' injoignable : lancer docker compose up -d")
    return check
