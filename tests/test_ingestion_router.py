from types import SimpleNamespace
from backend.ingestion.router import FallbackRouter

def test_router_uses_native_parser_for_digital_text():
    settings = SimpleNamespace(GEMINI_API_KEY="", ANTHROPIC_API_KEY="")
    router = FallbackRouter({"quality": {"min_confidence": 0.75}}, settings)
    result = router.parse(b"Readable digital policy content.", "policy.txt")
    assert result.provider_used == "native"
    assert result.fallback_triggered is False
    assert result.pages[0].text == "Readable digital policy content."
