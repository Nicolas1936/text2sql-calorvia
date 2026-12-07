"""Réglages communs à tous les tests."""
import pytest

from calorvia_t2sql.config import settings


@pytest.fixture(autouse=True)
def journal_off(monkeypatch):
    """Les tests ne remplissent pas le journal de l'agent : sans POSTGRES_URL, journal.write
    ne fait rien. test_journal.py le rallume avec sa fixture `journal_on`."""
    monkeypatch.setattr(settings, "postgres_url", None)