import sys
from types import ModuleType, SimpleNamespace

import pytest

from src.utils.llm_factory import get_llm


@pytest.mark.parametrize(
    ("provider", "module_name", "class_name", "model_name", "key_name"),
    [
        ("openai", "langchain_openai", "ChatOpenAI", "gpt-4o", "api_key"),
        (
            "gemini",
            "langchain_google_genai",
            "ChatGoogleGenerativeAI",
            "gemini-2.0-flash",
            "google_api_key",
        ),
        (
            "groq",
            "langchain_groq",
            "ChatGroq",
            "llama-3.3-70b-versatile",
            "groq_api_key",
        ),
    ],
)
def test_get_llm_uses_configured_provider(
    monkeypatch, provider, module_name, class_name, model_name, key_name
):
    calls = []

    def create_model(**kwargs):
        calls.append(kwargs)
        return object()

    integration = ModuleType(module_name)
    setattr(integration, class_name, create_model)
    monkeypatch.setitem(sys.modules, module_name, integration)
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test-key")
    monkeypatch.setenv("GOOGLE_API_KEY", "google-test-key")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-key")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "45")

    llm = get_llm()

    assert llm is not None
    assert calls == [
        {
            "model": model_name,
            "timeout": 45.0,
            key_name: {
                "api_key": "openai-test-key",
                "google_api_key": "google-test-key",
                "groq_api_key": "groq-test-key",
            }[key_name],
        }
    ]


def test_get_llm_uses_explicit_model_and_timeout(monkeypatch):
    calls = []
    integration = ModuleType("langchain_openai")
    integration.ChatOpenAI = (
        lambda **kwargs: calls.append(kwargs) or SimpleNamespace()
    )
    monkeypatch.setitem(sys.modules, "langchain_openai", integration)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    get_llm(model="custom-model", timeout=12)

    assert calls == [
        {"model": "custom-model", "timeout": 12, "api_key": "test-key"}
    ]


def test_get_llm_rejects_unsupported_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")

    with pytest.raises(ValueError, match="LLM provider"):
        get_llm(provider="unsupported")
