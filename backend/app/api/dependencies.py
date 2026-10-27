"""Values the routes receive through FastAPI's Depends, like constructor injection in ASP.NET Core."""

from fastapi import Request
from langchain_core.language_models import BaseChatModel

from app.llm.config import ModelConfig


def get_chat_model(request: Request) -> BaseChatModel:
    """The chat model built at startup for LLM_PROVIDER (FR-001, FR-005).

    Tests swap it for a scripted fake with app.dependency_overrides[get_chat_model] = lambda: FakeChatModel(...),
    the way a test replaces a service registration in WebApplicationFactory.
    Input: the current request. Output: for example ChatOllama(model="qwen3.5:4b", ...).
    """
    chat_model: BaseChatModel = request.app.state.chat_model  # set once by the lifespan in create_app
    return chat_model


def get_model_config(request: Request) -> ModelConfig:
    """The selected provider's models.yaml entry, read at startup: provider and model names for saving and logs.

    Input: the current request. Output: for example ModelConfig(provider="ollama", entry=ProviderEntry(...), ...).
    """
    model_config: ModelConfig = request.app.state.model_config  # set once by the lifespan in create_app
    return model_config
