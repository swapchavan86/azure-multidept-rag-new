from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable
from backend.ingestion.quality import refresh_page_confidence, document_confidence

class NativeDocumentParser(BaseDocumentParser):
    name = "native"

    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        assets = prepare_pages(file_bytes, filename)
        pages = []
        for asset in assets:
            tables = [ExtractedTable(**table) for table in (asset.tables or [])]
            page = ExtractedPage(
                page_number=asset.page_number,
                text=asset.text.strip(),
                tables=tables,
                provider=self.name,
                warnings=["Page requires visual extraction."] if asset.image_bytes or asset.embedded_images else [],
            )
            pages.append(refresh_page_confidence(page))

        return ExtractedDocument(
            filename=filename,
            pages=pages,
            confidence=document_confidence(pages),
            provider_used=self.name,
            warnings=["One or more pages contain no native text."]
            if any(not page.text and not page.tables for page in pages) else [],
        )
