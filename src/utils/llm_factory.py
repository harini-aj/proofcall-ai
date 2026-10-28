"""Create a chat model for the configured LLM provider."""

import math

from langchain_core.language_models.chat_models import BaseChatModel

from src.utils.config import load_config


_DEFAULT_MODELS = {
    "openai": "gpt-4o",
    "gemini": "gemini-2.0-flash",
    "groq": "llama-3.3-70b-versatile",
}


def get_llm(
    provider: str | None = None,
    model: str | None = None,
    timeout: float | None = None,
) -> BaseChatModel:
    """Create the configured chat model, using explicit arguments when supplied."""
    config = load_config()
    selected_provider = (provider or config.llm_provider).strip().lower()
    if selected_provider not in _DEFAULT_MODELS:
        raise ValueError("LLM provider must be one of: openai, gemini, groq")

    selected_model = model or _DEFAULT_MODELS[selected_provider]
    selected_timeout = (
        config.llm_timeout_seconds if timeout is None else timeout
    )
    if not math.isfinite(selected_timeout) or selected_timeout <= 0:
        raise ValueError("LLM timeout must be a finite number greater than 0")

    if selected_provider == "openai":
        if not config.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY is required when LLM_PROVIDER=openai"
            )
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=selected_model,
            timeout=selected_timeout,
            api_key=config.openai_api_key,
        )

    if selected_provider == "gemini":
        if not config.google_api_key:
            raise ValueError(
                "GOOGLE_API_KEY is required when LLM_PROVIDER=gemini"
            )
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=selected_model,
            timeout=selected_timeout,
            google_api_key=config.google_api_key,
        )

    if not config.groq_api_key:
        raise ValueError("GROQ_API_KEY is required when LLM_PROVIDER=groq")
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=selected_model,
        timeout=selected_timeout,
        groq_api_key=config.groq_api_key,
    )
