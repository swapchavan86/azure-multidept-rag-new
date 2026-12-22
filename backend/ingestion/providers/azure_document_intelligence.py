import io
from azure.core.credentials import AzureKeyCredential
from azure.ai.documentintelligence import DocumentIntelligenceClient
from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable
from backend.ingestion.quality import refresh_page_confidence, document_confidence


class AzureDocumentIntelligenceParser(BaseDocumentParser):
    """Layout/OCR extraction using Azure AI Document Intelligence."""
    name = "azure_document_intelligence"

    def __init__(self, endpoint: str, api_key: str, model: str = "prebuilt-layout", client=None):
        self.client = client or DocumentIntelligenceClient(
            endpoint=endpoint, credential=AzureKeyCredential(api_key))
        self.model = model

    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        poller = self.client.begin_analyze_document(
            self.model, body=io.BytesIO(file_bytes))
        result = poller.result()
        page_map = {}
        for source_page in (result.pages or []):
            lines = [line.content for line in (source_page.lines or []) if line.content]
            page_map[source_page.page_number] = ExtractedPage(
                page_number=source_page.page_number,
                text="\n".join(lines),
                provider=self.name,
            )

        for source_table in (result.tables or []):
            page_number = 1
            if source_table.bounding_regions:
                page_number = source_table.bounding_regions[0].page_number
            cells = {}
            for cell in source_table.cells:
                cells[(cell.row_index, cell.column_index)] = cell.content or ""
            row_count = source_table.row_count
            column_count = source_table.column_count
            matrix = [[cells.get((r, c), "") for c in range(column_count)]
                      for r in range(row_count)]
            headers = matrix[0] if matrix else []
            rows = matrix[1:] if len(matrix) > 1 else []
            page = page_map.setdefault(page_number, ExtractedPage(
                page_number=page_number, provider=self.name))
            page.tables.append(ExtractedTable(headers=headers, rows=rows))

        # DOCX has no stable physical page boundaries in the native adapter; preserve its
        # single logical-page contract by aggregating service pages into page 1.
        if filename.lower().endswith(".docx") and page_map:
            combined_text = "\\n".join(
                page.text for _, page in sorted(page_map.items()) if page.text)
            combined_tables = [
                table for _, page in sorted(page_map.items()) for table in page.tables
            ]
            page_map = {1: ExtractedPage(page_number=1, text=combined_text,
                                         tables=combined_tables, provider=self.name)}

        pages = [refresh_page_confidence(page) for _, page in sorted(page_map.items())]
        return ExtractedDocument(
            filename=filename,
            pages=pages,
            confidence=document_confidence(pages),
            provider_used=self.name,
        )
