from types import SimpleNamespace
from backend.ingestion.preprocessing import PageAsset
from backend.ingestion.providers import anthropic as anthropic_provider
from backend.ingestion.providers.anthropic import AnthropicVisionParser


class FakeMessages:
    def __init__(self):
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        image_block = kwargs["messages"][0]["content"][0]
        assert image_block["type"] == "image"
        assert image_block["source"]["media_type"] == "image/png"
        return SimpleNamespace(content=[
            SimpleNamespace(type="text", text='{"text":"Embedded diagram OCR","tables":[]}')
        ])


class FakeAnthropicClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_anthropic_parser_ocr_handles_embedded_docx_image(monkeypatch):
    monkeypatch.setattr(anthropic_provider, "prepare_pages", lambda *_: [
        PageAsset(page_number=1, text="DOCX text",
                  embedded_images=[(b"image-bytes", "image/png")])
    ])
    client = FakeAnthropicClient()
    parser = AnthropicVisionParser.__new__(AnthropicVisionParser)
    parser.client = client
    parser.model = "fake-model"

    result = parser.parse(b"input", "report.docx")

    assert client.messages.calls == 1
    assert "DOCX text" in result.pages[0].text
    assert "Embedded diagram OCR" in result.pages[0].text
