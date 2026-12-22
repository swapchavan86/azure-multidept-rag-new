from backend.ingestion.quality import score_extraction
from backend.ingestion.router import merge_page_extractions
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable


def test_quality_score_rewards_readable_complete_text():
    short = score_extraction("OK")
    complete = score_extraction("This is a readable policy paragraph. " * 20)
    assert complete > short
    assert 0.0 <= complete <= 1.0


def test_quality_score_penalizes_empty_page():
    assert score_extraction("") == 0.0


def test_quality_score_checks_table_shape():
    valid = score_extraction("", [ExtractedTable(headers=["A", "B"], rows=[["1", "2"]])])
    invalid = score_extraction("", [ExtractedTable(headers=["A", "B"], rows=[["1"]])])
    assert valid > invalid


def test_page_merge_keeps_better_native_page_and_improves_scanned_page():
    native = ExtractedDocument(filename="mixed.pdf", pages=[
        ExtractedPage(page_number=1, text="Native page text " * 20, confidence=0.9, provider="native"),
        ExtractedPage(page_number=2, confidence=0.0, provider="native"),
    ])
    candidate = ExtractedDocument(filename="mixed.pdf", pages=[
        ExtractedPage(page_number=1, text="Short", confidence=0.2, provider="gemini"),
        ExtractedPage(page_number=2, text="OCR extracted scanned page content " * 10,
                      confidence=0.85, provider="gemini"),
    ], provider_used="gemini")
    merged, improved = merge_page_extractions(native, candidate)
    assert improved is True
    assert merged.pages[0].provider == "native"
    assert merged.pages[1].provider == "gemini"
    assert merged.fallback_triggered is True
