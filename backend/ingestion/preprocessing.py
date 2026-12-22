from dataclasses import dataclass
import io
import mimetypes
import os
import fitz
import docx
import pypdf

@dataclass
class PageAsset:
    page_number: int
    text: str = ""
    image_bytes: bytes | None = None
    mime_type: str | None = None
    tables: list[dict] | None = None

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_BYTES = 25 * 1024 * 1024

def validate_upload(file_bytes: bytes, filename: str) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {ext or 'unknown'}")
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(file_bytes) > MAX_FILE_BYTES:
        raise ValueError("File exceeds the 25 MB ingestion limit.")
    return ext

def prepare_pages(file_bytes: bytes, filename: str, render_dpi: int = 144) -> list[PageAsset]:
    ext = validate_upload(file_bytes, filename)
    if ext == ".pdf":
        pages = []
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        for index, page in enumerate(reader.pages):
            pages.append(PageAsset(index + 1, text=(page.extract_text() or "").strip()))
        if any(len(page.text) < 30 for page in pages):
            pdf = fitz.open(stream=file_bytes, filetype="pdf")
            for page in pages:
                if len(page.text) < 30:
                    pix = pdf[page.page_number - 1].get_pixmap(dpi=render_dpi, alpha=False)
                    page.image_bytes = pix.tobytes("png")
                    page.mime_type = "image/png"
            pdf.close()
        return pages
    if ext == ".docx":
        document = docx.Document(io.BytesIO(file_bytes))
        paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        tables = []
        for table in document.tables:
            rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
            if rows:
                tables.append({"headers": rows[0], "rows": rows[1:]})
        return [PageAsset(1, text="\n\n".join(paragraphs), tables=tables)]
    if ext == ".txt":
        return [PageAsset(1, text=file_bytes.decode("utf-8-sig", errors="replace"))]
    mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    if mime == "image/webp":
        from PIL import Image
        image = Image.open(io.BytesIO(file_bytes)).convert("RGB")
        output = io.BytesIO()
        image.save(output, format="PNG")
        return [PageAsset(1, image_bytes=output.getvalue(), mime_type="image/png")]
    return [PageAsset(1, image_bytes=file_bytes, mime_type=mime)]
