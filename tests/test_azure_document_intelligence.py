from types import SimpleNamespace
from backend.ingestion.providers.azure_document_intelligence import AzureDocumentIntelligenceParser

class FakeClient:
    def begin_analyze_document(self, model, body):
        assert model == "prebuilt-layout"
        assert body.read() == b"document-bytes"
        page = SimpleNamespace(
            page_number=1,
            lines=[SimpleNamespace(content="Invoice number 123"),
                   SimpleNamespace(content="Total 250.00")],
        )
        table = SimpleNamespace(
            bounding_regions=[SimpleNamespace(page_number=1)],
            row_count=2,
            column_count=2,
            cells=[
                SimpleNamespace(row_index=0, column_index=0, content="Item"),
                SimpleNamespace(row_index=0, column_index=1, content="Amount"),
                SimpleNamespace(row_index=1, column_index=0, content="Service"),
                SimpleNamespace(row_index=1, column_index=1, content="250.00"),
            ],
        )
        return SimpleNamespace(result=lambda: SimpleNamespace(pages=[page], tables=[table]))

def test_document_intelligence_maps_lines_and_tables_to_pages():
    parser = AzureDocumentIntelligenceParser(
        "https://example.cognitiveservices.azure.com", "test-key", client=FakeClient())
    result = parser.parse(b"document-bytes", "invoice.pdf")
    assert result.provider_used == "azure_document_intelligence"
    assert result.pages[0].text == "Invoice number 123\nTotal 250.00"
    assert result.pages[0].tables[0].headers == ["Item", "Amount"]
    assert result.pages[0].tables[0].rows == [["Service", "250.00"]]
