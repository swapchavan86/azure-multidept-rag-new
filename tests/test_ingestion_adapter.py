from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable
from backend.ingestion.adapter import to_legacy_pages

def test_adapter_preserves_legacy_chunking_contract():
    document = ExtractedDocument(filename="policy.pdf", pages=[
        ExtractedPage(page_number=2, text="Policy text", tables=[
            ExtractedTable(headers=["Rule", "Owner"], rows=[["A", "IT"]])
        ], confidence=0.9)
    ])
    assert to_legacy_pages(document) == [{
        "page_number": 2,
        "text": "Policy text\n\n[TABLE]\nRule | Owner\nA | IT"
    }]

def test_adapter_omits_empty_pages():
    document = ExtractedDocument(filename="scan.pdf", pages=[ExtractedPage(page_number=1)])
    assert to_legacy_pages(document) == []
