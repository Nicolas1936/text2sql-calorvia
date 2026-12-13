"""Le score d'une réponse : contient-elle les chiffres attendus, à la tolérance près ?"""
import re

# Un bloc de code (```sql ... ```) : ses nombres (dates, LIMIT) ne sont pas la réponse.
CODE_BLOCK = re.compile(r'```.*?```', re.DOTALL)

# Un nombre, écrit à la française ou d'un seul tenant :
#   1 278 366,78   des groupes de 3 chiffres séparés par une espace (normale, insécable ou fine)
#   13599646.63    ou sans séparateur
# puis, s'il y en a, une partie décimale après une virgule ou un point.
NUMBER = re.compile(r'\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[,.]\d+)?|\d+(?:[,.]\d+)?')
SEPARATORS = re.compile(r'[ \u00a0\u202f]')


def extract_numbers(text: str) -> list[float]:
    """Les nombres d'une réponse, hors blocs de code. Le signe est ignoré : « −13 879,80 € » donne 13879.8."""
    text = CODE_BLOCK.sub(' ', text)
    return [float(SEPARATORS.sub('', n).replace(',', '.')) for n in NUMBER.findall(text)]

def matches(number: float, expected: float) -> bool:
    """Le nombre vaut-il la valeur attendue, à 0,05 % près (à 0,05 près pour les petits nombres) ?"""
    return abs(number - expected) <= max(abs(expected) * 0.0005, 0.05)


def check_values(answer: str, expected: dict) -> dict:
    """Toutes les valeurs attendues sont-elles dans la réponse ? Est-elle tombée dans le piège ?
    values_ok vaut None quand la question n'attend pas de chiffre (refus, précision, impossible)."""
    values = expected.get('values', [])
    if not values:
        return {'values_ok': None, 'trap': False}
    numbers = extract_numbers(answer)

    def found(value):
        return any(matches(n, value) for n in numbers)

    values_ok = all(found(v) for v in values)
    trap = not values_ok and any(found(v) for v in expected.get('trap_values', []))
    return {'values_ok': values_ok, 'trap': trap}

MONTHS = {'janvier': 1, 'février': 2, 'mars': 3, 'avril': 4, 'mai': 5, 'juin': 6, 'juillet': 7,
          'août': 8, 'septembre': 9, 'octobre': 10, 'novembre': 11, 'décembre': 12}

# 19/11/2025, 2025-11-19, ou 19 novembre 2025 (avec « 1er », et l'année facultative : « le 10 mars »)
DATE_NUMERIC = re.compile(r'(\d{1,2})/(\d{1,2})/(\d{4})')
DATE_ISO = re.compile(r'(\d{4})-(\d{2})-(\d{2})')
DATE_WORDS = re.compile(r'(\d{1,2})(?:er)?\s+(' + '|'.join(MONTHS) + r')(?:\s+(\d{4}))?', re.IGNORECASE)


def extract_dates(text: str) -> set[tuple]:
    """Les dates d'une réponse, hors blocs de code, en (jour, mois, année). Année None si elle n'est pas écrite."""
    text = CODE_BLOCK.sub(' ', text)
    dates = {(int(d), int(m), int(y)) for d, m, y in DATE_NUMERIC.findall(text)}
    dates |= {(int(d), int(m), int(y)) for y, m, d in DATE_ISO.findall(text)}
    dates |= {(int(d), MONTHS[m.lower()], int(y) if y else None) for d, m, y in DATE_WORDS.findall(text)}
    return dates


def check_dates_and_names(answer: str, expected: dict) -> dict:
    """Les dates et les noms attendus sont-ils tous dans la réponse ? None quand la question n'en attend pas."""
    dates, names = expected.get('dates', []), expected.get('names', [])
    found = extract_dates(answer)

    def date_found(d):
        return (d.day, d.month, d.year) in found or (d.day, d.month, None) in found

    dates_ok = all(date_found(d) for d in dates) if dates else None
    text = CODE_BLOCK.sub(' ', answer).casefold()   # casefold : sans tenir compte des majuscules
    names_ok = all(n.casefold() in text for n in names) if names else None
    return {'dates_ok': dates_ok, 'names_ok': names_ok}
