import base64
import json
from openai import OpenAI
from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable
from backend.ingestion.quality import refresh_page_confidence, document_confidence

PROMPT = ("Extract all readable text and tables from this document page. Return only JSON "
          "with keys text and tables. tables must be an array of objects with headers "
          "(string array), rows (array of string arrays), and caption (optional string). "
          "Do not infer missing content.")


class OpenAIVisionParser(BaseDocumentParser):
    name = "openai"

    def __init__(self, api_key: str, model: str = "gpt-6.1-terra", client=None):
        self.client = client or OpenAI(api_key=api_key)
        self.model = model

    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        assets = prepare_pages(file_bytes, filename)
        pages = []
        for asset in assets:
            if not asset.image_bytes:
                page = ExtractedPage(page_number=asset.page_number,
                                     text=asset.text, provider=self.name)
            else:
                encoded = base64.b64encode(asset.image_bytes).decode("ascii")
                mime = asset.mime_type or "image/png"
                response = self.client.responses.create(
                    model=self.model,
                    input=[{"role": "user", "content": [
                        {"type": "input_text", "text": PROMPT},
                        {"type": "input_image", "image_url": f"data:{mime};base64,{encoded}"},
                    ]}],
                )
                payload = json.loads(response.output_text or "{}")
                tables = [ExtractedTable(**item) for item in payload.get("tables", [])]
                page = ExtractedPage(
                    page_number=asset.page_number,
                    text=str(payload.get("text", "")).strip(),
                    tables=tables,
                    provider=self.name,
                )
            pages.append(refresh_page_confidence(page))

        return ExtractedDocument(filename=filename, pages=pages,
                                 confidence=document_confidence(pages), provider_used=self.name)
