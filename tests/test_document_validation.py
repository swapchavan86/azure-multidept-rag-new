import io
import pytest
from pypdf import PdfWriter

from backend.ingestion.preprocessing import (
    DocumentValidationError,
    MAX_FILE_BYTES,
    validate_upload,
)


def test_valid_pdf_is_accepted():
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    output = io.BytesIO()
    writer.write(output)
    assert validate_upload(output.getvalue(), "valid.pdf") == ".pdf"


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"%PDF-this-is-not-a-valid-pdf", "broken.pdf"),
        (b"PK\\x03\\x04broken", "broken.docx"),
        (bytes([0xff, 0xfe, 0x00]), "bad.txt"),
        (b"", "empty.txt"),
    ],
)
def test_corrupted_or_empty_documents_are_permanent_validation_errors(content, filename):
    with pytest.raises(DocumentValidationError):
        validate_upload(content, filename)


def test_upload_size_limit_is_increased_for_large_documents():
    assert MAX_FILE_BYTES >= 100 * 1024 * 1024
