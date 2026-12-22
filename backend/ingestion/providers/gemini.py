import json
from google import genai
from google.genai import types
from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable

PROMPT = ("Extract all readable text and tables from this document page. Return only JSON "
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
            if not asset.image_bytes:
                pages.append(ExtractedPage(page_number=asset.page_number, text=asset.text,
                                           confidence=0.88 if asset.text else 0.0, provider=self.name))
                continue
            response = self.client.models.generate_content(
                model=self.model,
                contents=[PROMPT, types.Part.from_bytes(data=asset.image_bytes,
                                                        mime_type=asset.mime_type or "image/png")],
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            payload = json.loads(response.text or "{}")
            tables = [ExtractedTable(**item, confidence=0.75) for item in payload.get("tables", [])]
            text = str(payload.get("text", "")).strip()
            pages.append(ExtractedPage(page_number=asset.page_number, text=text, tables=tables,
                                       confidence=0.75 if text or tables else 0.0, provider=self.name))
        scores = [p.confidence for p in pages]
        return ExtractedDocument(filename=filename, pages=pages,
                                 confidence=sum(scores) / len(scores) if scores else 0.0,
                                 provider_used=self.name)
