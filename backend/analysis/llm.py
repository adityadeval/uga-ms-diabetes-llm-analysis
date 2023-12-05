"""Creates the two OpenAI clients the tool needs, through LangChain.

The API key is read by the OpenAI client from the environment variable OPENAI_API_KEY.
It is never stored in this project.
"""
import os

from .config import Settings


class MissingApiKey(RuntimeError):
    """Raised when OPENAI_API_KEY is not set."""


def require_api_key() -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        raise MissingApiKey(
            "The environment variable OPENAI_API_KEY is not set. "
            "Set it before starting the backend."
        )


def build_chat_model(settings: Settings):
    """The chat model that answers the prompts (gpt-3.5-turbo unless configured otherwise)."""
    require_api_key()
    from langchain.chat_models import ChatOpenAI

    return ChatOpenAI(model_name=settings.model_name, temperature=settings.temperature)


def build_embeddings(settings: Settings):
    """The embedding model that turns report chunks and questions into vectors."""
    require_api_key()
    from langchain.embeddings import OpenAIEmbeddings

    return OpenAIEmbeddings()
