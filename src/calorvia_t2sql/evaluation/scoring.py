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
