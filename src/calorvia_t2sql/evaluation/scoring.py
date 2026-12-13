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
