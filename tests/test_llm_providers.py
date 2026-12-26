from types import SimpleNamespace
import pytest
from backend import llm


def test_anthropic_chat_uses_environment_model(monkeypatch):
    calls = {}
    class Messages:
        def create(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="answer")])
    class Client:
        def __init__(self, api_key):
            assert api_key == "anthropic-key"
            self.messages = Messages()
    monkeypatch.setattr(llm, "Anthropic", Client)
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(llm.settings, "LLM_MODEL", "claude-sonnet-test")
    monkeypatch.setattr(llm.settings, "ANTHROPIC_API_KEY", "anthropic-key")
    assert llm.generate_text("system", "question", 100) == "answer"
    assert calls["model"] == "claude-sonnet-test"


def test_gemini_chat_uses_environment_model(monkeypatch):
    calls = {}
    class Models:
        def generate_content(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(text="gemini answer")
    class Client:
        def __init__(self, api_key):
            assert api_key == "gemini-key"
            self.models = Models()
    monkeypatch.setattr(llm.genai, "Client", Client)
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm.settings, "LLM_MODEL", "gemini-chat-test")
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "gemini-key")
    assert llm.generate_text("system", "question") == "gemini answer"
    assert calls["model"] == "gemini-chat-test"


def test_openai_chat_uses_environment_model(monkeypatch):
    calls = {}
    class Responses:
        def create(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(output_text="openai answer")
    class Client:
        def __init__(self, api_key):
            assert api_key == "openai-key"
            self.responses = Responses()
    monkeypatch.setattr(llm, "OpenAI", Client)
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(llm.settings, "LLM_MODEL", "gpt-test")
    monkeypatch.setattr(llm.settings, "OPENAI_API_KEY", "openai-key")
    assert llm.generate_text("system", "question") == "openai answer"
    assert calls["model"] == "gpt-test"


def test_empty_provider_response_fails(monkeypatch):
    class Messages:
        def create(self, **kwargs):
            return SimpleNamespace(content=[])
    class Client:
        def __init__(self, api_key):
            self.messages = Messages()
    monkeypatch.setattr(llm, "Anthropic", Client)
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "anthropic")
    with pytest.raises(RuntimeError, match="empty model response"):
        llm.generate_text("system", "question")
