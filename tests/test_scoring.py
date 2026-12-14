"""Le score des réponses (evaluation/scoring.py) : sans LLM ni base."""
from calorvia_t2sql.evaluation.scoring import check_dates_and_names, check_values, extract_numbers
from datetime import date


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



Q1 = {'values': [13599646.63], 'trap_values': [13627406.23]}
Q6 = {'values': [1278366.78, 9.4], 'trap_values': [1458366.78, 1161366.78]}

def test_bonne_reponse():
    assert check_values('13 599 646,63 € HT', Q1) == {'values_ok': True, 'trap': False}


def test_piege_des_avoirs():
    # Les avoirs additionnés au lieu d'être déduits : 0,2 % d'écart seulement
    assert check_values('13 627 406,23 € HT', Q1) == {'values_ok': False, 'trap': True}


def test_tolerance():
    assert check_values('13 599 646 € HT', Q1)['values_ok']                        # sans les centimes
    assert check_values('1 278 366,78 €, marge de 9,42 %', Q6)['values_ok']        # 9,42 pour 9,4
    assert not check_values('1 278 366,78 €, marge de 9,5 %', Q6)['values_ok']     # 9,5 : trop loin


def test_toutes_les_valeurs():
    # L'EBITDA sans sa marge : il manque une valeur
    assert check_values('EBITDA : 1 278 366,78 €', Q6) == {'values_ok': False, 'trap': False}


def test_pas_de_chiffre_attendu():
    assert check_values('Je ne peux pas répondre.', {'behaviour': 'refuse'})['values_ok'] is None

Q3 = {'dates': [date(2025, 11, 19), date(2025, 12, 3)]}


def test_dates_ecrites_de_plusieurs_facons():
    assert check_dates_and_names('reçues le 19/11/2025, retournées le 03/12/2025', Q3)['dates_ok']
    assert check_dates_and_names('reçues le 19 novembre 2025, retournées le 3 décembre', Q3)['dates_ok']


def test_date_dans_le_sql_ignoree():
    # La deuxième date n'est que dans le filtre de la requête
    answer = "reçues le 19/11/2025\n```sql\nWHERE MVT_DT = '2025-12-03'\n```"
    assert check_dates_and_names(answer, Q3)['dates_ok'] is False


def test_noms():
    expected = {'names': ['Distrinergie']}
    assert check_dates_and_names('DISTRINERGIE SA, avec 10 815 437,60 €', expected)['names_ok']
    assert check_dates_and_names('Klimaat Partners NV', expected)['names_ok'] is False


def test_ni_date_ni_nom_attendus():
    assert check_dates_and_names('13 599 646,63 €', {}) == {'dates_ok': None, 'names_ok': None}
