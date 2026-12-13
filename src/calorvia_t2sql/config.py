from pathlib import Path
from urllib.parse import quote_plus

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    # Agent : ses consignes, et le glossaire certifié de l'ontologie ajouté à la fin
    agent_prompt: Path = Path('./prompts/agent.txt')
    glossary_file: Path = Path('./ontology/export/glossaire.json')
    ontology_file: Path = Path('./ontology/export/auto-ontology-model.yaml')

    # Évaluation : USE_ONTOLOGY=false retire le glossaire du prompt, et les descriptions, termes et
    # attributs SQL de l'ontologie de la fiche des tables (expérience « sans ontologie »)
    use_ontology: bool = True
    evaluation_file: Path = Path('./evaluation/questions.yaml')
    # Évaluation : le runner le donne au serveur MCP (EXPERIMENT_ID), qui l'écrit dans le journal
    experiment_id: int | None = None

    # Le juge de l'évaluation (service t2sql-judge, profil judge) : un autre modèle que l'agent
    judge_url: str = 'http://127.0.0.1:8003/v1'
    judge_model: str = 'gemma-4-26b'      # l'alias donné par --alias dans docker-compose.yml
    judge_prompt: Path = Path('./prompts/judge.txt')

    # Sources de données : compte en lecture seule
    agent_ro_password: str
    erp_host: str = '127.0.0.1'
    erp_port: int = 1433
    compta_host: str = '127.0.0.1'
    compta_port: int = 5433
    paie_host: str = '127.0.0.1'
    paie_port: int = 5434

    # Limites d'exécution du serveur MCP
    max_rows: int = 500
    query_timeout_s: int = 30
    # Ce que le modèle lit d'un résultat : max_rows protège la base, pas le contexte du LLM.
    # Deux résultats de 500 lignes ont ajouté 30 000 tokens et fait déborder les 32 768 (Q26, expérience 21).
    max_rows_model: int = 50

    # Mêmes noms que dans calorvia_rag
    # Base de l'application (journal) : service t2sql-postgres, port 5435
    postgres_url: str | None = None
    sql_statement_folder: Path = Path('./sql')
    llm_server_api_key: str | None = None
    llm_url: str = 'http://127.0.0.1:8000/v1'
    llm_model: str = 'qwen3.8-27b'  # l'alias donné par --alias dans docker-compose.yml
    llm_parallel_requests: int = 3      # les 3 slots de llama.cpp (-np 3 dans docker-compose.yml)

    embedding_url: str = 'http://127.0.0.1:8001/v1'
    rerank_url: str = 'http://127.0.0.1:8002/rerank'

    # API HTTP de l'agent (8010 est pris par calorvia_rag)
    api_host: str = '127.0.0.1'
    api_port: int = 9000

    @computed_field
    @property
    def sources(self) -> dict[str, dict]:
        pw = quote_plus(self.agent_ro_password)
        return {
            'erp': {'dialect': 'tsql',
                    'url': f'mssql+pymssql://agent_ro:{pw}@{self.erp_host}:{self.erp_port}/GESPRO'},
            'compta': {'dialect': 'postgres',
                       'url': f'postgresql+psycopg://agent_ro:{pw}@{self.compta_host}:{self.compta_port}/compta'},
            'paie': {'dialect': 'postgres',
                     'url': f'postgresql+psycopg://agent_ro:{pw}@{self.paie_host}:{self.paie_port}/paie'},
        }


settings = Settings()
