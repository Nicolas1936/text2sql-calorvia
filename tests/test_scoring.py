"""Le score des réponses (evaluation/scoring.py) : sans LLM ni base."""
from calorvia_t2sql.evaluation.scoring import check_values, extract_numbers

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
