import io
import json
from pathlib import Path
from types import SimpleNamespace

from docx import Document
from PIL import Image

from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.providers.native import NativeDocumentParser
from backend.ingestion.providers.gemini import GeminiVisionParser


def _docx_with_picture() -> bytes:
    image_buffer = io.BytesIO()
    Image.new("RGB", (80, 40), "white").save(image_buffer, format="PNG")
    document = Document()
    document.add_paragraph("Embedded chart follows.")
    document.add_picture(io.BytesIO(image_buffer.getvalue()))
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def test_docx_embedded_raster_images_are_extracted_as_visual_assets():
    content = _docx_with_picture()
    pages = prepare_pages(content, "report.docx")

    assert len(pages) == 1
    assert len(pages[0].embedded_images) == 1
    image_bytes, mime_type = pages[0].embedded_images[0]
    assert image_bytes
    assert mime_type == "image/png"


def test_docx_embedded_images_are_bounded_and_native_page_warns_for_vision():
    content = _docx_with_picture()
    result = NativeDocumentParser().parse(content, "report.docx")

    assert result.pages[0].page_number == 1
    assert result.pages[0].text == "Embedded chart follows."
    assert "visual extraction" in result.pages[0].warnings[0]


def test_gemini_provider_ocr_is_applied_to_embedded_docx_image():
    content = _docx_with_picture()

    class FakeModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            return SimpleNamespace(text=json.dumps({
                "text": "Chart label: quarterly revenue",
                "tables": [{"headers": ["Quarter", "Revenue"],
                            "rows": [["Q1", "100"]]}],
            }))

    parser = GeminiVisionParser.__new__(GeminiVisionParser)
    parser.client = SimpleNamespace(models=FakeModels())
    parser.model = "fake-vision-model"

    result = parser.parse(content, "report.docx")

    assert parser.client.models.calls == 1
    assert "Embedded chart follows." in result.pages[0].text
    assert "Chart label: quarterly revenue" in result.pages[0].text
    assert result.pages[0].tables[0].headers == ["Quarter", "Revenue"]


def test_golden_dataset_executes_native_document_contracts():
    dataset_path = Path(__file__).with_name("golden_dataset.json")
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    fixture_dir = Path(__file__).with_name("fixtures")

    for case in dataset["cases"]:
        if case["id"] == "txt-native-basic":
            content = (fixture_dir / case["fixture"]).read_bytes()
        elif case["id"] == "docx-native-table":
            document = Document()
            document.add_paragraph("Access policy")
            table = document.add_table(rows=2, cols=2)
            table.cell(0, 0).text = "Control"
            table.cell(0, 1).text = "Owner"
            table.cell(1, 0).text = "MFA"
            table.cell(1, 1).text = "IT"
            output = io.BytesIO()
            document.save(output)
            content = output.getvalue()
        elif case["id"] == "docx-embedded-image":
            content = _docx_with_picture()
        else:
            raise AssertionError(f"Unknown golden case: {case['id']}")

        result = NativeDocumentParser().parse(content, case["filename"])
        assert len(result.pages) == case["expected_page_count"]
        if case.get("expected_text_contains"):
            for phrase in case["expected_text_contains"]:
                assert phrase in result.pages[0].text
        if case.get("expected_table_headers"):
            assert result.pages[0].tables[0].headers == case["expected_table_headers"]
        if case.get("expected_visual_asset_count"):
            assets = prepare_pages(content, case["filename"])
            assert len(assets[0].embedded_images) == case["expected_visual_asset_count"]
            assert any("visual extraction" in warning
                       for warning in result.pages[0].warnings)


def test_golden_dataset_schema_and_fixture_references():
    dataset = json.loads(
        Path(__file__).with_name("golden_dataset.json").read_text(encoding="utf-8")
    )
    assert dataset["version"] == 2
    assert len(dataset["cases"]) >= 3
    for case in dataset["cases"]:
        assert case["id"]
        assert case["filename"]
        assert case["provider"] in {"native", "vision_fallback"}
        assert case["expected_page_count"] >= 1
        if case.get("fixture"):
            assert (Path(__file__).with_name("fixtures") / case["fixture"]).is_file()
