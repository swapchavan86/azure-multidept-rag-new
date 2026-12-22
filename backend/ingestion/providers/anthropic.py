import base64
import json
import anthropic
from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable

PROMPT = ("Extract all readable text and tables from this document page. Return only JSON "
          "with keys text and tables. tables must be an array of objects with headers "
          "(string array), rows (array of string arrays), and caption (optional string). "
          "Do not infer missing content.")

class AnthropicVisionParser(BaseDocumentParser):
    name = "anthropic"
    def __init__(self, api_key: str, model: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        assets = prepare_pages(file_bytes, filename)
        pages = []
        for asset in assets:
            if not asset.image_bytes:
                pages.append(ExtractedPage(page_number=asset.page_number, text=asset.text,
                                           confidence=0.88 if asset.text else 0.0, provider=self.name))
                continue
            response = self.client.messages.create(
                model=self.model, max_tokens=8192,
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64",
                     "media_type": asset.mime_type or "image/png",
                     "data": base64.b64encode(asset.image_bytes).decode("ascii")}},
                    {"type": "text", "text": PROMPT}
                ]}]
            )
            raw = "".join(block.text for block in response.content
                          if getattr(block, "type", "") == "text").strip()
            fence = chr(96) * 3
            raw = raw.replace(fence + "json", "").replace(fence, "").strip()
            payload = json.loads(raw)
            tables = [ExtractedTable(**item, confidence=0.72) for item in payload.get("tables", [])]
            text = str(payload.get("text", "")).strip()
            pages.append(ExtractedPage(page_number=asset.page_number, text=text, tables=tables,
                                       confidence=0.72 if text or tables else 0.0, provider=self.name))
        scores = [p.confidence for p in pages]
        return ExtractedDocument(filename=filename, pages=pages,
                                 confidence=sum(scores) / len(scores) if scores else 0.0,
                                 provider_used=self.name)
