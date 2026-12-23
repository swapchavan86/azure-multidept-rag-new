from types import SimpleNamespace
from backend.ingestion.providers import openai as openai_provider
from backend.ingestion.preprocessing import PageAsset
from backend.ingestion.providers.openai import OpenAIVisionParser

class FakeResponses:
    def create(self, **kwargs):
        assert kwargs["model"] == "gpt-6.1-terra"
        content = kwargs["input"][0]["content"]
        assert content[0]["type"] == "input_text"
        assert content[1]["type"] == "input_image"
        assert content[1]["image_url"].startswith("data:image/png;base64,")
        return SimpleNamespace(output_text='{"text":"OCR text from OpenAI vision.","tables":[]}')

class FakeOpenAIClient:
    responses = FakeResponses()


def test_openai_parser_uses_responses_api_and_scores_extracted_page(monkeypatch):
    monkeypatch.setattr(openai_provider, "prepare_pages", lambda *_: [
        PageAsset(page_number=1, image_bytes=b"png-bytes", mime_type="image/png")
    ])
    parser = OpenAIVisionParser("test-key", model="gpt-6.1-terra", client=FakeOpenAIClient())
    result = parser.parse(b"input", "scan.png")
    assert result.provider_used == "openai"
    assert result.pages[0].text == "OCR text from OpenAI vision."
    assert result.pages[0].confidence > 0.75


def test_openai_parser_ocr_handles_embedded_docx_image(monkeypatch):
    from backend.ingestion.preprocessing import PageAsset
    monkeypatch.setattr(openai_provider, "prepare_pages", lambda *_: [
        PageAsset(page_number=1, text="DOCX text", embedded_images=[(b"image", "image/png")])
    ])
    parser = OpenAIVisionParser("test-key", model="gpt-6.1-terra", client=FakeOpenAIClient())
    result = parser.parse(b"input", "report.docx")
    assert "DOCX text" in result.pages[0].text
    assert "OCR text from OpenAI vision." in result.pages[0].text
