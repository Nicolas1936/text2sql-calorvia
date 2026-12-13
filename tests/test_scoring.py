"""Le score des réponses (evaluation/scoring.py) : sans LLM ni base."""
from calorvia_t2sql.evaluation.scoring import extract_numbers


def test_nombre_a_la_francaise():
    # Espaces insécables entre les milliers, virgule décimale : la réponse attendue de Q1
    text = '13\u00a0599\u00a0646,63 € HT : 645 factures'
    assert extract_numbers(text) == [13599646.63, 645]


def test_pourcentage_et_milliers():
    assert extract_numbers("soit 9,4 % du chiffre d'affaires, 1 230 unités") == [9.4, 1230]


def test_nombre_a_l_anglaise():
    assert extract_numbers('Total : 13599646.63') == [13599646.63]


def test_bloc_sql_ignore():
    text = "13 599 646,63 €\n```sql\nSELECT SUM(x) FROM VTE_FACT WHERE FAC_DT >= '2026-03-01' LIMIT 5\n```"
    assert extract_numbers(text) == [13599646.63]
