import pytest
from docx import Document
from io import BytesIO

from backend.ingestion.preprocessing import validate_upload


def _docx_bytes():
    document = Document()
    document.add_paragraph("Valid document")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"not a pdf", "fake.pdf"),
        (b"plain text", "fake.png"),
        (b"plain text", "fake.jpg"),
        (b"plain text", "fake.webp"),
        (b"plain text", "fake.docx"),
    ],
)
def test_upload_validation_rejects_mismatched_file_signatures(content, filename):
    with pytest.raises(ValueError, match="content|DOCX"):
        validate_upload(content, filename)


@pytest.mark.parametrize("filename", ["../policy.txt", "..\\policy.txt", "/tmp/policy.txt"])
def test_upload_validation_rejects_path_components(filename):
    with pytest.raises(ValueError, match="path"):
        validate_upload(b"valid text", filename)


def test_upload_validation_accepts_utf8_text():
    assert validate_upload("Policy – café".encode("utf-8"), "policy.txt") == ".txt"


def test_upload_validation_accepts_valid_docx_package():
    assert validate_upload(_docx_bytes(), "policy.docx") == ".docx"


def test_upload_validation_rejects_invalid_utf8_text():
    with pytest.raises(ValueError, match="UTF-8"):
        validate_upload(b"\\xff\\xfe", "policy.txt")
