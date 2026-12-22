from types import SimpleNamespace
from backend.ingestion.router import FallbackRouter

def test_router_uses_native_parser_for_digital_text():
    settings = SimpleNamespace(
        GEMINI_API_KEY="", ANTHROPIC_API_KEY="", OPENAI_API_KEY="",
        AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=None,
        AZURE_DOCUMENT_INTELLIGENCE_KEY=None,
    )
    router = FallbackRouter({"quality": {"min_confidence": 0.75}}, settings)
    result = router.parse(b"Readable digital policy content.", "policy.txt")
    assert result.provider_used == "native"
    assert result.fallback_triggered is False
    assert result.pages[0].text == "Readable digital policy content."
