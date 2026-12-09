"""Le LLM local (llama.cpp, port 8000) vu par LangChain."""
from langchain_openai import ChatOpenAI

from calorvia_t2sql.config import settings


def get_llm() -> ChatOpenAI:
    """llama.cpp imite l'API OpenAI : ChatOpenAI lui parle comme à OpenAI."""
    return ChatOpenAI(
        base_url=settings.llm_url,
        model=settings.llm_model,
        api_key=settings.llm_server_api_key or 'sans-cle',   # llama.cpp n'en demande pas, mais le client en exige une
        temperature=0,                                       # mêmes réponses à chaque essai (voir docker-compose.yml)
    )
