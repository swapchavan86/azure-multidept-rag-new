import pytest
from backend.ingestion.preprocessing import validate_upload, prepare_pages
from backend.ingestion.providers.native import NativeDocumentParser

def test_native_txt_extraction_keeps_page_contract():
    result = NativeDocumentParser().parse(b"Company policy text.", "policy.txt")
    assert result.provider_used == "native"
    assert result.pages[0].page_number == 1
    assert result.pages[0].text == "Company policy text."
    assert result.confidence >= 0.75

def test_upload_validation_rejects_unsupported_extension():
    with pytest.raises(ValueError, match="Unsupported file type"):
        validate_upload(b"data", "policy.xls")

def test_upload_validation_rejects_empty_file():
    with pytest.raises(ValueError, match="empty"):
        validate_upload(b"", "policy.txt")

def test_docx_parser_collects_tables(tmp_path):
    from docx import Document
    path = tmp_path / "policy.docx"
    doc = Document()
    doc.add_paragraph("Policy intro")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Rule"
    table.cell(0, 1).text = "Owner"
    table.cell(1, 0).text = "A"
    table.cell(1, 1).text = "IT"
    doc.save(path)
    result = NativeDocumentParser().parse(path.read_bytes(), "policy.docx")
    assert result.pages[0].text == "Policy intro"
    assert result.pages[0].tables[0].headers == ["Rule", "Owner"]
