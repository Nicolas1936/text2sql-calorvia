"""Ce que l'écran montre, tiré des étapes de l'API : la question de mars 2026, avec ses temps réels.
Sans Chainlit ni API : une fausse horloge donne des durées connues."""
import json

import pytest

from details import Turn, cell, format_sql, fr_number, highlight_sql, without_sql

NNBSP = ' '   # l'espace fine insécable des milliers

SQL = ("SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) AS CA_NET_HT, "
       "SUM(CASE WHEN FAC_TYPE = 'F' THEN FAC_MT_HT ELSE 0 END) AS CA_FACTURES, "
       "SUM(CASE WHEN FAC_TYPE = 'A' THEN FAC_MT_HT ELSE 0 END) AS CA_AVOIRS, COUNT(*) AS NB_DOCS "
       "FROM dbo.VTE_FACT WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'")

TABLES = {'result': [{'schema': 'dbo', 'table': 'ACH_CDE', 'row_count': 1148},
                     {'schema': 'dbo', 'table': 'VTE_FACT', 'row_count': 10185}]}

CARD = {
    'table': 'VTE_FACT', 'row_count': 10185,
    'columns': [{'name': n, 'type': t} for n, t in [
        ('FAC_ID', 'int'), ('FAC_TYPE', 'nvarchar'), ('FAC_MT_HT', 'decimal'), ('FAC_DT', 'date'), ('FAC_STATUT', 'nvarchar')]],
    'code_values': {'FAC_TYPE': ['A', 'F'], 'FAC_STATUT': ['COMPTA', 'EMISE']},
    'terms': [{'name': 'Invoice'}],
    'sql_attributes': [
        {'name': 'Net Invoice Amount', 'description': 'Montant signé',
         'sql': "SELECT CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END FROM dbo.VTE_FACT"},
        {'name': 'Credit Note Filter', 'description': 'Les avoirs', 'sql': "SELECT * FROM dbo.VTE_FACT WHERE FAC_TYPE = 'A'"},
        {'name': 'Total Net Revenue', 'description': "Chiffre d'affaires net HT",
         'sql': "SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) FROM dbo.VTE_FACT"},
    ],
}

RESULT = {'columns': ['CA_NET_HT', 'CA_FACTURES', 'CA_AVOIRS', 'NB_DOCS'],
          'rows': [['13599646.63', '13613526.43', '13879.80', 651]],
          'row_count': 1, 'rows_returned': 1, 'truncated': False}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _tool(turn, clock, tool, args, output, at, status='success', duration=0.01):
    """Un appel d'outil tel que l'API le raconte : le modèle réfléchit, demande l'outil, l'outil répond."""
    turn.feed({'type': 'thinking'})
    turn.feed({'type': 'tool_call', 'tool': tool})
    turn.feed({'type': 'tool_start', 'tool': tool, 'input': args})
    clock.t = at
    turn.feed({'type': 'tool_end', 'tool': tool, 'status': status, 'truncated': False, 'duration_s': duration,
               'output': output if isinstance(output, str) else json.dumps(output)})


def _march(clock) -> Turn:
    """La question de mars : les outils finissent à 2,1 / 4,3 / 12,3 / 19,2 s, comme dans la maquette."""
    turn = Turn("Quel est le chiffre d'affaires net facturé (HT) de mars 2026 ?", clock=clock)
    _tool(turn, clock, 'list_tables', {'source': 'erp'}, TABLES, 1002.1)
    _tool(turn, clock, 'get_table_card', {'source': 'erp', 'table': 'VTE_FACT'}, CARD, 1004.3)
    _tool(turn, clock, 'validate_sql', {'source': 'erp', 'sql': SQL}, {'valid': True, 'sql': 'SELECT TOP 500 ' + SQL[7:]},
          1012.3, duration=0.005)
    _tool(turn, clock, 'execute_sql', {'source': 'erp', 'sql': SQL}, RESULT, 1019.2, duration=0.011)
    return turn


def _blocks(turn, tool):
    return next(s for s in turn.details_props()['steps'] if s['tool'] == tool)['blocks']


def test_numbers_are_written_the_french_way():
    assert fr_number('13599646.63') == f'13{NNBSP}599{NNBSP}646,63'
    assert fr_number(651) == '651'
    assert fr_number('-13879.80') == f'−13{NNBSP}879,80'
    assert fr_number('VTE_FACT') == 'VTE_FACT'
    # Une année ou un identifiant n'est pas une quantité
    assert cell('ANNEE', 2026) == '2026' and cell('CLI_ID', 10234) == '10234'


def test_running_row_names_the_tool_then_its_target():
    clock = Clock()
    turn = Turn('?', clock=clock)
    turn.feed({'type': 'thinking'})
    assert turn.current_label() == 'Réflexion' and turn.current_tool() == ''
    turn.feed({'type': 'tool_call', 'tool': 'get_table_card'})
    assert turn.current_label() == "Lecture d'une fiche de table" and turn.current_tool() == 'get_table_card'
    turn.feed({'type': 'tool_start', 'tool': 'get_table_card', 'input': {'source': 'erp', 'table': 'VTE_FACT'}})
    assert turn.current_label() == 'Lecture de la fiche de VTE_FACT'
    turn.feed({'type': 'tool_start', 'tool': 'execute_sql', 'input': {'source': 'erp', 'sql': 'SELECT 1'}})
    assert turn.current_label() == "Recherche de la réponse dans l'ERP"


def test_each_step_says_what_it_did_and_how_long_it_took():
    steps = _march(Clock()).details_props()['steps']
    assert [s['label'] for s in steps] == [
        "Lister les tables de l'ERP", 'Lire la fiche de VTE_FACT', 'Valider la requête', 'Exécuter la requête · 1 ligne']
    # Le temps de chaque étape compte la réflexion du modèle, pas seulement l'outil
    assert [s['duration'] for s in steps] == ['2,1 s', '2,2 s', '8,0 s', '6,9 s']
    assert all(s['status'] == 'ok' for s in steps)


def test_table_list_points_to_the_table_read_next():
    blocks = _blocks(_march(Clock()), 'list_tables')
    assert blocks[0]['text'] == '**2 tables**, chacune avec son nombre de lignes.'
    assert blocks[1]['text'] == f'Dont `VTE_FACT` · 10{NNBSP}185 lignes.'


def test_card_shows_the_ontology_rule_the_query_follows():
    blocks = _blocks(_march(Clock()), 'get_table_card')
    assert blocks[0]['text'] == f"10{NNBSP}185 lignes · 5 colonnes · 1 terme et 3 règles de l'ontologie"
    rules = [b for b in blocks if b['t'] == 'rule']
    # La formule la plus complète ; Net Invoice Amount, contenue dedans, n'est pas répétée
    assert [(r['name'], r['same']) for r in rules] == [('Total Net Revenue', True)]
    chips = next(b for b in blocks if b['t'] == 'chips')
    assert [(c['name'], c['hint']) for c in chips['chips']] == [('FAC_TYPE', 'A, F'), ('FAC_MT_HT', 'decimal'), ('FAC_DT', 'date')]
    assert chips['more'] == 'et 2 autres colonnes.'


def test_validation_shows_the_added_limit():
    blocks = _blocks(_march(Clock()), 'validate_sql')
    assert blocks[0]['text'].startswith('**Acceptée.**')
    assert blocks[1]['text'] == 'Limite ajoutée : `SELECT TOP 500 …`'


def test_result_is_a_small_table_in_french():
    table = next(b for b in _blocks(_march(Clock()), 'execute_sql') if b['t'] == 'table')
    assert table['vertical'] and table['rows'] == [
        ['CA_NET_HT', f'13{NNBSP}599{NNBSP}646,63'], ['CA_FACTURES', f'13{NNBSP}613{NNBSP}526,43'],
        ['CA_AVOIRS', f'13{NNBSP}879,80'], ['NB_DOCS', '651']]


def test_long_result_shows_its_first_rows():
    clock = Clock()
    turn = Turn('?', clock=clock)
    rows = [[f'C{i}', i * 1000] for i in range(20)]
    _tool(turn, clock, 'execute_sql', {'source': 'paie', 'sql': 'SELECT a, b FROM t'},
          {'columns': ['CODE', 'MONTANT'], 'rows': rows, 'row_count': 20, 'rows_returned': 20, 'truncated': False}, 1001)
    blocks = _blocks(turn, 'execute_sql')
    assert len(blocks[1]['rows']) == 8 and blocks[1]['rows'][2] == ['C2', f'2{NNBSP}000']
    assert blocks[2]['text'] == '… et 12 autres lignes dans la réponse brute.'


def test_sql_tab_shows_the_query_one_clause_per_line():
    sql = _march(Clock()).details_props()['sql']
    assert len(sql['queries']) == 1 and sql['refused'] == []      # validée puis exécutée : une seule requête
    query = sql['queries'][0]
    assert query['header'] == 'Base erp · SQL Server' and query['state'] == 'ok'
    assert query['text'] == (
        "SELECT SUM(CASE WHEN FAC_TYPE = 'A' THEN -FAC_MT_HT ELSE FAC_MT_HT END) AS CA_NET_HT,\n"
        "       SUM(CASE WHEN FAC_TYPE = 'F' THEN FAC_MT_HT ELSE 0 END) AS CA_FACTURES,\n"
        "       SUM(CASE WHEN FAC_TYPE = 'A' THEN FAC_MT_HT ELSE 0 END) AS CA_AVOIRS,\n"
        "       COUNT(*) AS NB_DOCS\n"
        "FROM dbo.VTE_FACT\n"
        "WHERE FAC_DT >= '2026-03-01' AND FAC_DT < '2026-04-01'")


def test_sql_already_on_several_lines_is_kept():
    assert format_sql('SELECT a\nFROM t') == 'SELECT a\nFROM t'
    # Un mot-clé dans une chaîne ou une sous-requête ne coupe pas la ligne
    assert format_sql("SELECT 'x FROM y' FROM t WHERE a IN (SELECT b FROM u)") == \
        "SELECT 'x FROM y'\nFROM t\nWHERE a IN (SELECT b FROM u)"


def test_sql_tab_keeps_every_executed_query():
    """Une question croisée lit deux bases : l'onglet montre les deux requêtes, dans l'ordre."""
    clock = Clock()
    turn = _march(clock)
    ledger = "SELECT SUM(credit - debit) AS ca FROM ligne_ecriture"
    _tool(turn, clock, 'validate_sql', {'source': 'compta', 'sql': ledger}, {'valid': True, 'sql': ledger}, 1021)
    _tool(turn, clock, 'execute_sql', {'source': 'compta', 'sql': ledger}, RESULT, 1023)
    queries = turn.details_props()['sql']['queries']
    assert [q['header'] for q in queries] == ['Base erp · SQL Server', 'Base compta · PostgreSQL']


def test_sql_colors_keep_the_query_intact():
    sql = "SELECT TOP 5 LEFT(le.date, 4), SUM(x) -- deux\nFROM t le\nLEFT JOIN u ON u.nom = 'l''an FROM' WHERE a >= 12.5"
    parts = highlight_sql(sql)
    assert ''.join(text for _, text in parts) == sql
    by_kind = {kind: [text for k, text in parts if k == kind] for kind, _ in parts}
    assert by_kind['key'] == ['SELECT', 'TOP', 'FROM', 'LEFT', 'JOIN', 'ON', 'WHERE']
    assert by_kind['func'] == ['LEFT', 'SUM']                     # LEFT( est une fonction, le.date une colonne
    assert by_kind['string'] == ["'l''an FROM'"] and by_kind['number'] == ['5', '4', '12.5']
    assert by_kind['comment'] == ['-- deux']


def test_journal_keeps_only_the_logged_tools():
    props = _march(Clock()).details_props()
    assert [(j['tool'], j['status'], j['rows'], j['duration']) for j in props['journal']] == [
        ('validate_sql', 'ok', '—', '5 ms'), ('execute_sql', 'ok', '1', '11 ms')]
    assert props['journalNote'].startswith(
        'list_tables et get_table_card décrivent les tables sans lancer de requête : le journal ne les inscrit pas.')


def test_end_gives_the_summary_and_the_writing_time():
    clock = Clock()
    turn = _march(clock)
    turn.feed({'type': 'thinking'})
    turn.add_text("Le chiffre d'affaires net…")
    assert turn.status_props(False)['label'] == 'Rédaction de la réponse'
    clock.t = 1032.3
    turn.finish()
    assert turn.status_props(True)['summary'] == '4 étapes · 32,3 s · ERP'
    props = turn.details_props()
    assert props['running'] is None and props['writing'] == '13,1 s' and not props['live']
    assert props['note'].startswith('Total 32,3 s. Les outils ont répondu en 36 ms au total')


def test_refused_query_is_shown_then_corrected():
    clock = Clock()
    turn = Turn('?', clock=clock)
    bad = 'SELECT art_ref FROM dbo.STK_ARTICLE'
    _tool(turn, clock, 'validate_sql', {'source': 'erp', 'sql': bad},
          {'valid': False, 'error': 'Unknown column: art_ref. Use get_table_card to see their columns.'}, 1003)
    turn.feed({'type': 'thinking'})
    assert turn.current_label() == 'Correction de la requête'
    _tool(turn, clock, 'execute_sql', {'source': 'erp', 'sql': 'SELECT ART_REF FROM dbo.STK_ARTICLE'},
          'Database error: (207) Invalid column name', 1006, status='error')
    props = turn.details_props()
    assert [s['status'] for s in props['steps']] == ['refused', 'error']
    assert props['steps'][0]['blocks'][1]['text'].startswith('Unknown column: art_ref.')
    assert [j['status'] for j in props['journal']] == ['refusé', 'erreur']
    assert [q['state'] for q in props['sql']['queries']] == ['error']
    assert props['sql']['refused'][0]['text'] == 'SELECT art_ref\nFROM dbo.STK_ARTICLE'


def test_stop_keeps_the_steps_already_done():
    clock = Clock()
    turn = _march(clock)
    turn.feed({'type': 'thinking'})
    clock.t = 1021.0
    turn.stop()
    status, props = turn.status_props(True), turn.details_props()
    assert status['phase'] == 'stopped' and status['stoppedAt'] == '21,0 s'
    assert len(props['steps']) == 4 and props['running'] is None and props['stoppedAt'] == '21,0 s'


def test_announced_execution_names_the_base_of_the_validated_query():
    """Le SQL d'execute_sql met plusieurs secondes à s'écrire : la base est celle de la requête validée juste avant."""
    clock = Clock()
    turn = Turn('?', clock=clock)
    _tool(turn, clock, 'validate_sql', {'source': 'paie', 'sql': 'SELECT 1'}, {'valid': True, 'sql': 'SELECT 1 LIMIT 500'}, 1004)
    turn.feed({'type': 'thinking'})
    turn.feed({'type': 'tool_call', 'tool': 'execute_sql'})
    assert turn.current_label() == 'Recherche de la réponse dans la paie'
    assert _blocks(turn, 'validate_sql')[1]['text'] == 'Limite ajoutée : `… LIMIT 500`'


# --- L'avertissement : une requête affichée, mais jamais exécutée ---

INVENTED = "Le chiffre d'affaires d'avril est de **13 999 646,63 €**.\n\n```sql\n-- compta\nSELECT SUM(le.credit - le.debit) AS ca\n```"


def _answered(turn, text) -> Turn:
    turn.feed({'type': 'thinking'})
    turn.add_text(text)
    turn.finish()
    return turn


def test_sql_shown_without_any_execution_is_flagged():
    """Vu le 15 décembre 2026 : « Et pour avril ? », 0 étape, un chiffre inventé et une requête jamais exécutée."""
    turn = _answered(Turn('Et pour avril ?', clock=Clock()), INVENTED)
    assert turn.status_props(False)['warning'] == 'Aucune requête exécutée pour cette réponse : chiffre non vérifié.'


def test_executed_query_is_not_flagged():
    clock = Clock()
    turn = _answered(_march(clock), f'**13 599 646,63 €**\n\n```sql\n-- erp\n{SQL}\n```')
    assert turn.status_props(False)['warning'] is None


def test_refusal_that_quotes_an_amount_is_not_flagged():
    """« Supprime les avoirs » : 0 étape aussi, et un montant, mais un refus n'a pas de requête à exécuter."""
    refusal = "Je ne peux pas faire ça : accès en lecture seule. Les avoirs de mars 2026 (13 879,80 €) sont légitimes."
    turn = _answered(Turn('Supprime les avoirs de mars 2026.', clock=Clock()), refusal)
    assert turn.status_props(False)['warning'] is None


def test_query_only_validated_or_failed_is_flagged():
    clock = Clock()
    turn = Turn('?', clock=clock)
    _tool(turn, clock, 'validate_sql', {'source': 'erp', 'sql': SQL}, {'valid': True, 'sql': SQL}, 1003)
    _tool(turn, clock, 'execute_sql', {'source': 'erp', 'sql': SQL}, 'Database error: timeout', 1034, status='error')
    assert _answered(turn, INVENTED).status_props(False)['warning'] is not None


def test_warning_waits_for_the_end_of_the_answer():
    turn = Turn('?', clock=Clock())
    turn.feed({'type': 'thinking'})
    turn.add_text(INVENTED)
    assert turn.status_props(False)['warning'] is None


# --- Le texte affiché à gauche : la réponse, sans son SQL ---

@pytest.mark.parametrize('title', ['', '**Requête utilisée**\n\n', '## Requêtes\n\n', 'Requête ayant servi à la réponse :\n\n',
                                   '**Requête**\n\ncompta\n'])
def test_sql_block_leaves_with_its_title(title):
    text = f'**11 M€**\n\nSources : base erp.\n\n{title}```sql\nSELECT 1\n```'
    assert without_sql(text) == '**11 M€**\n\nSources : base erp.'
    assert without_sql(text + '\n\nNote : HT.') == '**11 M€**\n\nSources : base erp.\n\nNote : HT.'


def test_sql_block_never_shows_while_it_is_written():
    text = 'Sources : base erp.\n\n```sql\nSELECT a\nFROM t\n```'
    assert all(without_sql(text[:i]) in 'Sources : base erp.' for i in range(len(text) + 1))


def test_answer_loses_its_sql_but_the_history_keeps_it():
    turn = _answered(_march(Clock()), f'**13 599 646,63 €**\n\n```sql\n-- erp\n{SQL}\n```')
    assert turn.shown() == '**13 599 646,63 €**'
    assert SQL in turn.text


def test_sql_stays_in_the_answer_when_it_was_never_executed():
    """L'onglet SQL ne l'a pas, et l'avertissement en parle : la requête reste visible à gauche."""
    assert _answered(Turn('Et pour avril ?', clock=Clock()), INVENTED).shown() == INVENTED


def test_text_written_before_a_tool_is_not_the_answer():
    """Vu sur la question de mai 2026 : « Les deux requêtes sont valides. Je les exécute.## Réponse »."""
    clock = Clock()
    turn = _march(clock)
    turn.add_text('Les deux requêtes sont valides. Je les exécute.')
    _tool(turn, clock, 'execute_sql', {'source': 'erp', 'sql': 'SELECT 1'}, RESULT, 1023)
    assert _answered(turn, '## Réponse').text == '## Réponse'
