import base64
import json
import anthropic
from backend.ingestion.base import BaseDocumentParser
from backend.ingestion.preprocessing import prepare_pages, visual_payloads
from backend.ingestion.schemas import ExtractedDocument, ExtractedPage, ExtractedTable
from backend.ingestion.quality import refresh_page_confidence, document_confidence

PROMPT = ("Extract all readable text and tables from this document image. Return only JSON "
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
            text_parts = [asset.text.strip()] if asset.text.strip() else []
            tables = [ExtractedTable(**table) for table in (asset.tables or [])]
            for image_bytes, mime_type in visual_payloads(asset):
                response = self.client.messages.create(
                    model=self.model, max_tokens=8192,
                    messages=[{"role": "user", "content": [
                        {"type": "image", "source": {"type": "base64",
                         "media_type": mime_type,
                         "data": base64.b64encode(image_bytes).decode("ascii")}},
                        {"type": "text", "text": PROMPT}
                    ]}]
                )
                raw = "".join(block.text for block in response.content
                              if getattr(block, "type", "") == "text").strip()
                fence = chr(96) * 3
                raw = raw.replace(fence + "json", "").replace(fence, "").strip()
                payload = json.loads(raw)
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
