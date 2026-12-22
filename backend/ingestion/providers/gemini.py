import json
from google import genai
from google.genai import types
from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages, visual_payloads
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable
from backend.ingestion.quality import refresh_page_confidence, document_confidence

PROMPT = ("Extract all readable text and tables from this document image. Return only JSON "
          "with keys text and tables. tables must be an array of objects with headers "
          "(string array), rows (array of string arrays), and caption (optional string). "
          "Do not infer missing content.")


class GeminiVisionParser(BaseDocumentParser):
    name = "gemini"

    def __init__(self, api_key: str, model: str):
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        assets = prepare_pages(file_bytes, filename)
        pages = []
        for asset in assets:
            text_parts = [asset.text.strip()] if asset.text.strip() else []
            tables = [ExtractedTable(**table) for table in (asset.tables or [])]
            for image_bytes, mime_type in visual_payloads(asset):
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=[PROMPT, types.Part.from_bytes(
                        data=image_bytes, mime_type=mime_type)],
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                )
                payload = json.loads(response.text or "{}")
                extracted_text = str(payload.get("text", "")).strip()
                if extracted_text:
                    text_parts.append(extracted_text)
                tables.extend(ExtractedTable(**item) for item in payload.get("tables", []))
            page = ExtractedPage(
                page_number=asset.page_number,
                text="\n\n".join(text_parts),
                tables=tables,
                provider=self.name,
            )
            pages.append(refresh_page_confidence(page))

        return ExtractedDocument(filename=filename, pages=pages,
                                 confidence=document_confidence(pages), provider_used=self.name)
