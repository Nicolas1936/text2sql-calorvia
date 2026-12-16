"""Ce que l'écran de démonstration montre pendant une question : le statut, les étapes, le SQL et le journal.

Tout vient des étapes que l'API envoie quand on lui demande trace (événements SSE « step »).
Ce module ne dépend pas de Chainlit : il se teste seul, et app.py n'a plus qu'à envoyer
ses props aux deux éléments de l'écran (Statut sous la réponse, Details dans le panneau).
"""
import json
import re
import time
import uuid
from datetime import datetime

SOURCES = {'erp': "l'ERP", 'compta': 'la comptabilité', 'paie': 'la paie'}
SOURCE_LABELS = {'erp': 'ERP', 'compta': 'Compta', 'paie': 'Paie'}
ENGINES = {'erp': 'SQL Server', 'compta': 'PostgreSQL', 'paie': 'PostgreSQL'}

# Les outils que le serveur MCP inscrit dans query_log. Les autres décrivent les tables sans lancer de requête de l'agent.
JOURNALED = ('find_values', 'validate_sql', 'execute_sql')

RAW_MAX = 6_000        # la réponse brute d'un outil, telle qu'affichée à la demande
TABLE_ROWS = 8         # les premières lignes d'un résultat, dans le résumé d'execute_sql

NOT_EXECUTED = 'Aucune requête exécutée pour cette réponse : chiffre non vérifié.'

# Une colonne dont la valeur n'est pas une quantité : pas de séparateur de milliers (2026, pas 2 026).
_NOT_A_QUANTITY = re.compile(r'(^|_)(ID|NUM|NO|CODE|REF|ANNEE|AN|YEAR|MOIS|MONTH|MATRICULE|MAT)$', re.I)
_NUMBER = re.compile(r'-?\d+(\.\d+)?')


# --- 1. Les nombres et les durées, à la française ---

def fr_number(value) -> str:
    """13599646.63 -> « 13 599 646,63 » (espaces fines insécables), 651 -> « 651 ». Le reste, tel quel."""
    if value is None:
        return '—'
    text = str(value)
    if isinstance(value, bool) or not _NUMBER.fullmatch(text):
        return text
    sign, digits = ('−', text[1:]) if text.startswith('-') else ('', text)
    whole, _, decimals = digits.partition('.')
    return sign + f'{int(whole):,}'.replace(',', ' ') + (',' + decimals if decimals else '')


def cell(column: str, value) -> str:
    """Une valeur de résultat : un nombre à la française, sauf un identifiant, un code ou une année."""
    if _NOT_A_QUANTITY.search(column or ''):
        return '—' if value is None else str(value)
    return fr_number(value)


def fr_seconds(seconds: float) -> str:
    return f'{seconds:.1f}'.replace('.', ',') + ' s'


def fr_ms(seconds: float | None) -> str:
    if seconds is None:
        return '—'
    return f'{max(1, round(seconds * 1000))} ms' if seconds < 1 else fr_seconds(seconds)


def plural(n: int, word: str, words: str | None = None) -> str:
    return f'{fr_number(n)} {word if n <= 1 else (words or word + "s")}'


# --- 2. Le SQL, lisible ---

_BREAK = re.compile(
    r'\s+(FROM|WHERE|GROUP BY|ORDER BY|HAVING|UNION(?: ALL)?|'
    r'(?:LEFT |RIGHT |INNER |FULL |CROSS )?(?:OUTER )?JOIN)\b', re.I)


def _top_level(sql: str) -> list[bool]:
    """Pour chaque caractère : est-il hors des chaînes et hors des parenthèses ?"""
    depth, quote, top = 0, None, []
    for ch in sql:
        if quote:
            top.append(False)
            if ch == quote:
                quote = None
            continue
        if ch in '\'"':
            quote = ch
        elif ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        top.append(depth == 0 and ch not in '\'"()')
    return top


def format_sql(sql: str) -> str:
    """Une requête écrite sur une ligne, mise en forme : une clause par ligne, une colonne par ligne
    si la liste est longue. Une requête que le modèle a déjà mise en forme reste telle quelle."""
    sql = sql.strip()
    if '\n' in sql:
        return sql
    top = _top_level(sql)
    breaks = [m for m in _BREAK.finditer(sql) if top[m.start()]]
    select_end = breaks[0].start() if breaks else len(sql)
    commas = [i for i, ch in enumerate(sql[:select_end]) if ch == ',' and top[i]] if select_end > 60 else []
    out, last = [], 0
    for i in commas:
        out += [sql[last:i + 1], '\n      ']
        last = i + 1
    for m in breaks:
        out += [sql[last:m.start()], '\n', m.group(1)]
        last = m.end()
    out.append(sql[last:])
    return ''.join(out)


def _normalized(sql: str) -> str:
    return ' '.join(sql.upper().split())


_KEYWORDS = frozenset("""
    ALL AND AS ASC BETWEEN BY CASE CROSS CURRENT DESC DISTINCT ELSE END ESCAPE EXCEPT EXISTS FETCH FILTER FIRST FOLLOWING
    FROM FULL GROUP HAVING ILIKE IN INNER INTERSECT INTERVAL IS JOIN LATERAL LEFT LIKE LIMIT NEXT NOT NULL NULLS OFFSET ON
    ONLY OR ORDER OUTER OVER PARTITION PRECEDING RANGE RIGHT ROW ROWS SELECT THEN TOP UNBOUNDED UNION USING VALUES WHEN
    WHERE WITH WITHIN
""".split())
_TYPES = frozenset('BIGINT DATE DATETIME DECIMAL FLOAT INT INTEGER NUMERIC NVARCHAR TEXT TIMESTAMP VARCHAR'.split())
_TOKEN = re.compile(r"""
    (?P<comment>--[^\n]*|/\*.*?\*/)
  | (?P<string>'(?:[^']|'')*')
  | (?P<quoted>"[^"]*"|\[[^\]]*\])
  | (?P<number>\b\d+(?:\.\d+)?\b)
  | (?P<word>[^\W\d]\w*)""", re.X | re.S)


def highlight_sql(sql: str) -> list[list[str]]:
    """La requête en morceaux [genre, texte], pour les couleurs de Details.jsx : key (mot-clé), func (fonction ou type),
    string, number, comment, ou '' pour le reste. Les morceaux mis bout à bout redonnent la requête."""
    parts = []

    def add(kind: str, text: str) -> None:
        if parts and parts[-1][0] == kind == '':
            parts[-1][1] += text
        elif text:
            parts.append([kind, text])

    last = 0
    for m in _TOKEN.finditer(sql):
        add('', sql[last:m.start()])
        kind, text, last = m.lastgroup, m.group(), m.end()
        if kind == 'word':
            # Une colonne citée après un point (le.date) n'est jamais un mot-clé ; LEFT( est une fonction, LEFT JOIN non
            column, call = sql[:m.start()].endswith('.'), sql[last:last + 1] == '('
            upper = text.upper()
            if column:
                kind = ''
            elif upper in _KEYWORDS and not (call and upper in ('LEFT', 'RIGHT')):
                kind = 'key'
            else:
                kind = 'func' if call or (upper in _TYPES and text.isupper()) else ''
        add('' if kind == 'quoted' else kind, text)
    add('', sql[last:])
    return parts


# Le bloc ```sql d'une réponse, avec ce qui l'annonce : un petit titre (« **Requête utilisée** », « ## Requêtes »,
# « Requête : ») et parfois le nom de la base, seul sur sa ligne
_SQL_BLOCK = re.compile(r"""
    \s*
    (?: ^[ \t]*(?:[-*][ \t]+)?
        (?: (?:\#+[ \t]*\**|\*\*) (?:requête|sql) [^\n]{0,80}
          | (?:requête|sql) [^\n]{0,80} : )
        [ \t]*$ \s* )?
    (?: ^[ \t]*\**(?:erp|compta|paie)\**[ \t]*:?[ \t]*$ \s* )?
    ^[ \t]*```sql\b .*? (?: ^[ \t]*``` | \Z )""", re.X | re.S | re.M | re.I)
_FENCE_START = re.compile(r'\n\s*`{1,3}(?:s|sq)?\Z', re.I)      # « ```sql » en train d'arriver


def without_sql(text: str) -> str:
    """Une réponse sans ses blocs SQL. Marche aussi sur un texte qui s'écrit : un bloc commencé est déjà retiré."""
    return _FENCE_START.sub('', _SQL_BLOCK.sub('', text)).rstrip()


# --- 3. Une question, étape par étape ---

class Turn:
    """Une question et sa réponse : les étapes reçues de l'API, l'heure de chacune, le texte.

    feed() reçoit une étape, add_text() un morceau de réponse ; status_props() et details_props()
    donnent ce que les deux éléments de l'écran affichent à cet instant."""

    def __init__(self, question: str, clock=time.time):
        self.id = uuid.uuid4().hex[:12]
        self.question = question
        self.clock = clock              # remplaçable dans les tests
        self.started = clock()
        self.since = self.started       # début de l'étape en cours : la fin de la précédente
        self.steps = []                 # les appels d'outils terminés
        self.running = []               # les appels commencés : outil et arguments
        self.announced = None           # l'outil que le modèle est en train de demander
        self.text = ''
        self.phase = 'thinking'         # thinking, tool, writing, done, stopped, error
        self.ended = None
        self.error = None

    # Ce que l'API envoie

    def feed(self, step: dict) -> None:
        kind = step.get('type')
        if kind == 'thinking' and not self.text:
            self.phase, self.announced = 'thinking', None
        elif kind == 'tool_call':
            self.text = ''              # ce qui précède un appel d'outil (« Je les exécute. ») n'est pas la réponse
            self.phase, self.announced = 'tool', step['tool']
        elif kind == 'tool_start':
            self.phase, self.announced = 'tool', None
            self.running.append({'tool': step['tool'], 'input': step.get('input') or {}})
        elif kind == 'tool_end':
            now = self.clock()
            started = next((r for r in self.running if r['tool'] == step['tool']), None)
            if started:
                self.running.remove(started)
            self.steps.append({
                'tool': step['tool'],
                'input': started['input'] if started else {},
                'output': step.get('output') or '',
                'error': step.get('status') == 'error',
                'cut': bool(step.get('truncated')),
                'tool_s': step.get('duration_s'),
                'began': self.since,
                'ended': now,
            })
            self.since = now
            self.phase = 'thinking'

    def add_text(self, chunk: str) -> None:
        self.text += chunk
        self.phase, self.announced = 'writing', None

    def finish(self) -> None:
        self.phase, self.ended = 'done', self.clock()

    def stop(self) -> None:
        self.phase, self.ended = 'stopped', self.clock()

    def fail(self, message: str) -> None:
        self.phase, self.ended, self.error = 'error', self.clock(), message

    # Ce qu'on en tire

    @property
    def live(self) -> bool:
        return self.phase in ('thinking', 'tool', 'writing')

    def elapsed(self) -> float:
        return (self.ended or self.clock()) - self.started

    def sources(self) -> list[str]:
        found = []
        for s in self.steps + self.running:
            src = s['input'].get('source')
            if src and src not in found:
                found.append(src)
        return found

    def final_sql(self) -> dict | None:
        """La dernière requête écrite par l'agent (vérifiée ou exécutée), avec sa source."""
        for s in reversed(self.steps + self.running):
            if s['tool'] in ('validate_sql', 'execute_sql') and s['input'].get('sql'):
                return s
        return None

    def queries(self) -> list[dict]:
        """Les requêtes de l'onglet SQL : toutes celles exécutées, dans l'ordre, et la dernière écrite."""
        found = {}
        for s in self.steps:
            if s['tool'] == 'execute_sql' and outcome(s) == 'ok':
                found.setdefault(_query_key(s), s)
        last = self.final_sql()
        if last:
            found[_query_key(last)] = last
        return list(found.values())

    def shown(self) -> str:
        """Le texte affiché à gauche : la réponse sans son SQL, que l'onglet SQL montre déjà.
        Avec l'avertissement, la requête n'a pas été exécutée et l'onglet ne l'a pas : elle reste dans la réponse."""
        if self.warning():
            return self.text
        return without_sql(self.text) or ('' if self.live else self.text)

    def warning(self) -> str | None:
        """La réponse montre une requête SQL, mais aucune n'a été exécutée pour cette question : le modèle a pu
        inventer le chiffre. Le bloc SQL est le seul signe retenu, pas les montants : un refus peut en citer un."""
        if self.phase != 'done' or '```sql' not in self.text.lower():
            return None
        executed = any(s['tool'] == 'execute_sql' and outcome(s) == 'ok' for s in self.steps)
        return None if executed else NOT_EXECUTED

    def current_tool(self) -> str:
        if self.phase != 'tool':
            return ''
        return self.running[-1]['tool'] if self.running else (self.announced or '')

    def current_label(self) -> str:
        """Ce que fait l'agent en ce moment, en clair."""
        if self.phase == 'writing':
            return 'Rédaction de la réponse'
        if self.phase == 'tool':
            if self.running:
                return running_label(self.running[-1]['tool'], self.running[-1]['input'])
            return running_label(self.announced, self._expected_args(self.announced))
        if self.phase == 'thinking' and self.steps:
            last = self.steps[-1]
            if outcome(last) != 'ok':
                return 'Correction de la requête'
            if last['tool'] == 'get_table_card' and last['input'].get('table'):
                return f"Réflexion à partir de la fiche de {last['input']['table']}"
        return 'Réflexion'

    def _expected_args(self, tool: str | None) -> dict:
        """Les arguments d'un outil annoncé arrivent quand le modèle a fini de les écrire (le SQL : plusieurs
        secondes). execute_sql lance la requête que validate_sql vient d'accepter : même base."""
        if tool == 'execute_sql' and self.steps and self.steps[-1]['tool'] == 'validate_sql' \
                and outcome(self.steps[-1]) == 'ok':
            return {'source': self.steps[-1]['input'].get('source')}
        return {}

    def summary(self) -> str:
        """La ligne de fin : « 4 étapes · 32,3 s · ERP »."""
        parts = [plural(len(self.steps), 'étape'), fr_seconds(self.elapsed())]
        if self.sources():
            parts.append(', '.join(SOURCE_LABELS.get(s, s) for s in self.sources()))
        return ' · '.join(parts)

    def status_props(self, panel_open: bool) -> dict:
        """L'élément Statut, sous la réponse : ce que fait l'agent, puis le bilan."""
        return {
            'turn': self.id,
            'phase': self.phase,
            'label': self.current_label(),
            'tool': self.current_tool(),
            'steps': len(self.steps),
            'started': self.started * 1000,
            'now': self.clock() * 1000,
            'summary': self.summary(),
            'warning': self.warning(),
            'stoppedAt': fr_seconds(self.elapsed()),
            'error': self.error,
            'panelOpen': panel_open,
            'hasText': bool(self.shown()),
        }

    def details_props(self) -> dict:
        """L'élément Details, dans le panneau : les étapes, le SQL et le journal."""
        steps = [step_props(s, self) for s in self.steps]
        props = {
            'turn': self.id,
            'live': self.live,
            'now': self.clock() * 1000,
            'steps': steps,
            'running': None,
            'writing': None,
            'note': None,
            'stoppedAt': fr_seconds(self.elapsed()) if self.phase == 'stopped' else None,
            'error': self.error,
            'sql': sql_props(self),
            'journal': journal_rows(self.steps),
            'journalNote': journal_note(self.steps),
        }
        if self.live:
            props['running'] = {'tool': self.current_tool(), 'label': self.current_label(), 'since': self.since * 1000}
        elif self.phase == 'done':
            props['writing'] = fr_seconds(self.ended - self.since)
            tools = sum(s['tool_s'] or 0 for s in self.steps)
            props['note'] = (f'Total {fr_seconds(self.elapsed())}. Les outils ont répondu en {fr_ms(tools)} '
                             'au total : le reste du temps, le modèle réfléchit et écrit.')
        return props


# --- 4. Les étiquettes ---

def running_label(tool: str | None, args: dict) -> str:
    """Le statut pendant un appel d'outil. Les arguments arrivent après le nom : d'abord une forme courte."""
    src = SOURCES.get(args.get('source'))
    if tool == 'list_sources':
        return 'Recherche des bases disponibles'
    if tool == 'list_tables':
        return f'Recherche des tables de {src}' if src else 'Recherche des tables'
    if tool == 'get_table_card':
        return f"Lecture de la fiche de {args['table']}" if args.get('table') else "Lecture d'une fiche de table"
    if tool == 'find_values':
        return f"Recherche de « {args['value']} » dans {src or 'les données'}" if args.get('value') else "Recherche d'une valeur"
    if tool == 'validate_sql':
        return 'Vérification de la requête'
    if tool == 'execute_sql':
        return f'Recherche de la réponse dans {src}' if src else 'Recherche de la réponse'
    return f'Appel de {tool}' if tool else 'Réflexion'


def done_label(step: dict) -> str:
    """Ce qu'a fait une étape terminée."""
    args, tool = step['input'], step['tool']
    src = SOURCES.get(args.get('source'))
    if tool == 'list_sources':
        return 'Lister les bases'
    if tool == 'list_tables':
        return f'Lister les tables de {src}' if src else 'Lister les tables'
    if tool == 'get_table_card':
        return f"Lire la fiche de {args.get('table', '?')}"
    if tool == 'find_values':
        return f"Chercher « {args.get('value', '?')} » dans {src or 'les données'}"
    if tool == 'validate_sql':
        return 'Valider la requête'
    if tool == 'execute_sql':
        data = _json(step['output'])
        if outcome(step) == 'ok' and isinstance(data, dict) and 'row_count' in data:
            return 'Exécuter la requête · ' + plural(data['row_count'], 'ligne')
        return 'Exécuter la requête'
    return tool


def outcome(step: dict) -> str:
    """ok, refused (requête refusée : l'agent la corrige) ou error (la base a répondu par une erreur)."""
    if step['error']:
        return 'error' if 'Database error' in step['output'] else 'refused'
    data = _json(step['output'])
    if step['tool'] == 'validate_sql' and isinstance(data, dict) and data.get('valid') is False:
        return 'refused'
    return 'ok'


# --- 5. Le résumé de chaque réponse d'outil ---

def _json(text: str):
    """La réponse d'un outil, décodée ; une liste arrive enveloppée dans {"result": [...]}."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if isinstance(data, dict) and list(data) == ['result']:
        return data['result']
    return data


def _raw(step: dict) -> str:
    data = _json(step['output'])
    text = step['output'] if data is None else json.dumps(data, ensure_ascii=False, indent=1)
    cut = step['cut'] or len(text) > RAW_MAX
    return text[:RAW_MAX] + ('\n… (coupé pour l\'affichage)' if cut else '')


def step_props(step: dict, turn: Turn) -> dict:
    return {
        'tool': step['tool'],
        'label': done_label(step),
        'status': outcome(step),
        'duration': fr_seconds(step['ended'] - step['began']),
        'blocks': summarize(step, turn),
        'raw': _raw(step),
    }


def line(text: str) -> dict:
    """Une ligne de résumé. **gras** et `mono` y sont reconnus par Details.jsx."""
    return {'t': 'line', 'text': text}


def muted(text: str) -> dict:
    return {'t': 'muted', 'text': text}


def summarize(step: dict, turn: Turn) -> list[dict]:
    """Quelques lignes qui disent ce qu'un outil a répondu, sans la réponse brute."""
    data, result = _json(step['output']), outcome(step)
    if result != 'ok':
        reason = data.get('error') if isinstance(data, dict) and data.get('error') else step['output']
        title = '**Erreur de la base.**' if result == 'error' else '**Refusée.**'
        return [line(title + " L'agent lit la raison et corrige sa requête."), muted(reason[:600])]
    tool = step['tool']
    if tool == 'list_sources' and isinstance(data, list):
        names = ', '.join(f"`{d.get('source')}`" for d in data)
        return [line(f"**{plural(len(data), 'base')}** : {names}.")]
    if tool == 'list_tables' and isinstance(data, list):
        return _summary_tables(data, turn)
    if tool == 'get_table_card' and isinstance(data, dict):
        return _summary_card(data, turn)
    if tool == 'validate_sql' and isinstance(data, dict):
        blocks = [line('**Acceptée.** Une seule instruction SELECT, tables et colonnes connues.')]
        limit = re.search(r'\b(TOP \d+|LIMIT \d+)\b', data.get('sql', ''), re.I)
        if limit and limit.group(1).upper() not in _normalized(step['input'].get('sql', '')):
            shown = f'SELECT {limit.group(1)} …' if limit.group(1).upper().startswith('TOP') else f'… {limit.group(1)}'
            blocks.append(muted(f'Limite ajoutée : `{shown}`'))
        return blocks
    if tool == 'execute_sql' and isinstance(data, dict):
        return _summary_result(data)
    if tool == 'find_values' and isinstance(data, list):
        if not data:
            return [line('**Aucune valeur trouvée.**')]
        return [line(f"**{plural(len(data), 'colonne')}** où la valeur apparaît."),
                {'t': 'chips', 'label': '', 'chips': [
                    {'name': f"{d.get('table')}.{d.get('column')}", 'hint': ', '.join(map(str, d.get('values', [])[:3]))}
                    for d in data[:6]], 'more': ''}]
    return [muted(step['output'][:300])]


def _summary_tables(tables: list[dict], turn: Turn) -> list[dict]:
    blocks = [line(f"**{plural(len(tables), 'table')}**, chacune avec son nombre de lignes.")]
    # Les tables que l'agent ouvre ensuite : celles qui comptent pour la question
    read = [s['input'].get('table', '').upper() for s in turn.steps + turn.running if s['tool'] == 'get_table_card']
    found = [t for name in read for t in tables if t.get('table', '').upper() == name]
    if found:
        blocks.append(muted('Dont ' + ' ; '.join(
            f"`{t['table']}` · {plural(t['row_count'], 'ligne')}" if t.get('row_count') is not None else f"`{t['table']}`"
            for t in found) + '.'))
    return blocks


def _summary_card(card: dict, turn: Turn) -> list[dict]:
    columns, terms, rules = card.get('columns') or [], card.get('terms') or [], card.get('sql_attributes') or []
    counts = [plural(len(columns), 'colonne')]
    if card.get('row_count') is not None:
        counts.insert(0, plural(card['row_count'], 'ligne'))
    if terms or rules:
        counts.append(f"{plural(len(terms), 'terme')} et {plural(len(rules), 'règle')} de l'ontologie")
    blocks = [muted(' · '.join(counts))]
    sql = turn.final_sql()
    if not sql:
        if rules:
            blocks.append(muted("Règles de l'ontologie : " + ', '.join(r.get('name', '?') for r in rules) + '.'))
        return blocks
    query = _normalized(sql['input']['sql'])
    # La règle de l'ontologie que la requête reprend : la formule la plus longue retrouvée dans le SQL
    shown = []
    for rule in sorted(rules, key=lambda r: -len(r.get('sql') or '')):
        m = re.match(r'SELECT (.+?) FROM ', _normalized(rule.get('sql') or ''))
        formula = m.group(1) if m else ''
        if formula and formula != '*' and formula in query and not any(formula in f for f in shown):
            shown.append(formula)
            blocks.append({'t': 'rule', 'name': rule.get('name', ''), 'description': rule.get('description') or '',
                           'same': True})
    used = [c for c in columns if re.search(rf"\b{re.escape(c['name'].upper())}\b", query)]
    if used:
        codes = card.get('code_values') or {}
        blocks.append({'t': 'chips', 'label': 'Colonnes utiles', 'chips': [
            {'name': c['name'], 'hint': ', '.join(map(str, codes[c['name']][:4])) if c['name'] in codes else c.get('type', '')}
            for c in used],
            'more': f"et {plural(len(columns) - len(used), 'autre colonne', 'autres colonnes')}." if len(columns) > len(used) else ''})
    return blocks


def _summary_result(data: dict) -> list[dict]:
    columns, rows = data.get('columns') or [], data.get('rows') or []
    count, shown = data.get('row_count', len(rows)), data.get('rows_returned', len(rows))
    if data.get('truncated'):
        head = f"{plural(count, 'ligne lue', 'lignes lues')}, {plural(shown, 'montrée', 'montrées')} au modèle."
    else:
        head = f"{plural(count, 'ligne')}, {plural(len(columns), 'colonne')}, résultat complet."
    blocks = [muted(head)]
    if len(rows) == 1:
        blocks.append({'t': 'table', 'vertical': True, 'columns': ['Colonne', 'Valeur'],
                       'rows': [[c, cell(c, v)] for c, v in zip(columns, rows[0])]})
    elif rows:
        blocks.append({'t': 'table', 'vertical': False, 'columns': columns,
                       'rows': [[cell(c, v) for c, v in zip(columns, r)] for r in rows[:TABLE_ROWS]]})
        if len(rows) > TABLE_ROWS:
            blocks.append(muted(f"… et {plural(len(rows) - TABLE_ROWS, 'autre ligne', 'autres lignes')} dans la réponse brute."))
    return blocks


# --- 6. Les onglets SQL et Journal ---

def _query_key(step: dict) -> tuple:
    """La même requête validée puis exécutée ne compte qu'une fois. Les majuscules comptent : un nom refusé
    pour sa casse, puis corrigé, donne bien deux requêtes."""
    return step['input'].get('source'), ' '.join(step['input'].get('sql', '').split())


def _code(step: dict) -> dict:
    text = format_sql(step['input'].get('sql', ''))
    return {'text': text, 'tokens': highlight_sql(text)}


def sql_props(turn: Turn) -> dict | None:
    """L'onglet SQL : les requêtes, puis celles refusées avant elles. None tant que l'agent n'en a pas écrit."""
    queries = turn.queries()
    if not queries:
        return None
    keys = [_query_key(s) for s in queries]
    attempts = [s for s in turn.steps if s['tool'] in ('validate_sql', 'execute_sql') and outcome(s) != 'ok']
    return {
        'queries': [{
            'header': ' · '.join(filter(None, [f"Base {s['input'].get('source', '')}", ENGINES.get(s['input'].get('source'))])),
            # en cours, ok (acceptée ou exécutée), refused ou error
            'state': 'running' if s in turn.running else outcome(s),
            **_code(s),
        } for s in queries],
        'refused': [{'reason': _reason(s), **_code(s)} for s in attempts if _query_key(s) not in keys],
    }


def _reason(step: dict) -> str:
    data = _json(step['output'])
    return (data.get('error') if isinstance(data, dict) and data.get('error') else step['output'])[:300]


def journal_rows(steps: list[dict]) -> list[dict]:
    """Les lignes que le serveur MCP inscrit dans query_log : outil, statut, lignes, durée. Ni résultats ni noms."""
    rows = []
    for s in steps:
        if s['tool'] not in JOURNALED:
            continue
        data, result = _json(s['output']), outcome(s)
        count = '—'
        if result == 'ok' and s['tool'] == 'execute_sql' and isinstance(data, dict):
            count = fr_number(data.get('row_count'))
        elif result == 'ok' and s['tool'] == 'find_values' and isinstance(data, list):
            count = fr_number(len(data))
        rows.append({
            'time': datetime.fromtimestamp(s['ended']).strftime('%H:%M:%S'),
            'tool': s['tool'],
            'status': {'ok': 'ok', 'refused': 'refusé', 'error': 'erreur'}[result],
            'rows': count,
            'duration': fr_ms(s['tool_s']),
        })
    return rows


def journal_note(steps: list[dict]) -> str:
    others = list(dict.fromkeys(s['tool'] for s in steps if s['tool'] not in JOURNALED))
    if not any(s['tool'] in JOURNALED for s in steps):
        return "Rien d'inscrit pour l'instant : seules validate_sql, execute_sql et find_values sont journalisées."
    note = "Durées mesurées par l'API, aller-retour vers le serveur MCP compris."
    if others:
        names = ' et '.join(', '.join(others).rsplit(', ', 1))
        verb, them = ('décrivent', 'les ') if len(others) > 1 else ('décrit', "l'")
        note = f'{names} {verb} les tables sans lancer de requête : le journal ne {them}inscrit pas. ' + note
    return note
