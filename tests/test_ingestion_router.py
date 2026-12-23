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


def test_router_merge_keeps_additive_ocr_text_when_confidence_ties():
    from backend.ingestion.router import merge_page_extractions
    from backend.ingestion.schemas import ExtractedDocument, ExtractedPage

    native = ExtractedDocument(
        filename="report.docx",
        pages=[ExtractedPage(page_number=1, text="Original DOCX paragraph.",
                             confidence=0.98, provider="native")],
        confidence=0.98,
        provider_used="native",
    )
    candidate = ExtractedDocument(
        filename="report.docx",
        pages=[ExtractedPage(page_number=1,
                             text="Original DOCX paragraph.\n\nOCR chart label.",
                             confidence=0.98, provider="gemini")],
        confidence=0.98,
        provider_used="gemini",
    )

    merged, improved = merge_page_extractions(native, candidate)

    assert improved is True
    assert "OCR chart label." in merged.pages[0].text
    assert merged.fallback_triggered is True
