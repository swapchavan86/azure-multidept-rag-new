from types import SimpleNamespace
from backend.ingestion.factory import ParserFactory


def test_factory_orders_optional_document_intelligence_before_llm_fallbacks():
    settings = SimpleNamespace(
        AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT="https://example.cognitiveservices.azure.com/",
        AZURE_DOCUMENT_INTELLIGENCE_KEY="test-key",
        GEMINI_API_KEY="gemini-test",
        ANTHROPIC_API_KEY="anthropic-test", OPENAI_API_KEY="openai-test",
    )
    factory = ParserFactory({"providers": {
        "azure_document_intelligence": {"enabled": True, "model": "prebuilt-layout"},
        "gemini": {"enabled": True, "model": "gemini-3.1-flash-lite"},
        "openai": {"enabled": True, "model": "gpt-6.1-terra"},
        "anthropic": {"enabled": True, "model": "claude-haiku-5-5"},
    }}, settings)
    assert [name for name, _ in factory.available()] == [
        "azure_document_intelligence", "gemini", "openai", "anthropic"
    ]


def test_factory_skips_optional_provider_without_credentials():
    settings = SimpleNamespace(
        AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=None,
        AZURE_DOCUMENT_INTELLIGENCE_KEY=None,
        GEMINI_API_KEY="",
        ANTHROPIC_API_KEY="", OPENAI_API_KEY="",
    )
    assert ParserFactory({"providers": {}}, settings).available() == []
