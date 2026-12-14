"""Le jeu d'évaluation (evaluation/questions.yaml)."""
import yaml

from calorvia_t2sql.config import settings


def load_questions(split: str = 'dev') -> list[dict]:
    """Les questions de développement ('dev'), de réserve ('test'), ou toutes ('all')."""
    questions = yaml.safe_load(settings.evaluation_file.read_text(encoding='utf-8'))
    if split == 'all':
        return questions
    # Une question sans split appartient au jeu de développement
    return [q for q in questions if q.get('split', 'dev') == split]
