from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable

class NativeDocumentParser(BaseDocumentParser):
    name = "native"
    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        assets = prepare_pages(file_bytes, filename)
        pages = []
        for asset in assets:
            text = asset.text.strip()
            tables = [ExtractedTable(**table, confidence=0.85) for table in (asset.tables or [])]
            score = 0.92 if text else (0.65 if tables else 0.0)
            warnings = ["Page requires visual extraction."] if asset.image_bytes else []
            pages.append(ExtractedPage(page_number=asset.page_number, text=text, tables=tables,
                                       confidence=score, provider=self.name, warnings=warnings))
        usable = [p.confidence for p in pages if p.text or p.tables]
        confidence = sum(usable) / len(usable) if usable else 0.0
        return ExtractedDocument(filename=filename, pages=pages, confidence=confidence,
                                 provider_used=self.name,
                                 warnings=["One or more pages contain no native text."]
                                 if any(not p.text for p in pages) else [])
