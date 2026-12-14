"""Le prompt système de l'agent : ses consignes, puis le glossaire certifié de l'ontologie."""
import json

from calorvia_t2sql.config import settings


def system_prompt() -> str:
    prompt = settings.agent_prompt.read_text(encoding='utf-8').rstrip()
    if not settings.use_ontology:
        return f'{prompt}\n'
    entries = json.loads(settings.glossary_file.read_text(encoding='utf-8'))
    glossary = '\n'.join(f"- {e['name']} : {e['description']}" for e in entries)
    return f'{prompt}\n\nDéfinitions de Calorvia, à appliquer (glossaire certifié) :\n{glossary}\n'
