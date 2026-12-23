from dataclasses import dataclass, field
import io
import mimetypes
import os
import zipfile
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
    embedded_images: list[tuple[bytes, str]] = field(default_factory=list)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_DOCX_EMBEDDED_IMAGES = 20
MAX_DOCX_EMBEDDED_IMAGE_BYTES = 5 * 1024 * 1024
MAX_DOCX_EMBEDDED_IMAGE_PIXELS = 25_000_000


def validate_upload(file_bytes: bytes, filename: str) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {ext or 'unknown'}")
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(file_bytes) > MAX_FILE_BYTES:
        raise ValueError("File exceeds the 25 MB ingestion limit.")
    return ext


def _extract_docx_images(file_bytes: bytes) -> list[tuple[bytes, str]]:
    """Extract bounded raster images from DOCX package media parts."""
    from PIL import Image, UnidentifiedImageError

    images = []
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
            media_names = sorted(
                name for name in archive.namelist()
                if name.startswith("word/media/") and not name.endswith("/")
            )
            for name in media_names:
                if len(images) >= MAX_DOCX_EMBEDDED_IMAGES:
                    break
                info = archive.getinfo(name)
                if info.file_size <= 0 or info.file_size > MAX_DOCX_EMBEDDED_IMAGE_BYTES:
                    continue
                raw = archive.read(name)
                if not raw:
                    continue
                try:
                    with Image.open(io.BytesIO(raw)) as source:
                        if source.width * source.height > MAX_DOCX_EMBEDDED_IMAGE_PIXELS:
                            continue
                        source.load()
                        normalized = source.convert("RGB")
                        output = io.BytesIO()
                        normalized.save(output, format="PNG")
                        images.append((output.getvalue(), "image/png"))
                except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
                    # Ignore non-raster media such as SVG and malformed image parts.
                    continue
    except zipfile.BadZipFile as exc:
        raise ValueError("DOCX package is invalid or corrupted.") from exc
    return images


def prepare_pages(file_bytes: bytes, filename: str, render_dpi: int = 144) -> list[PageAsset]:
    ext = validate_upload(file_bytes, filename)
    if ext == ".pdf":
        pages = []
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        for index, page in enumerate(reader.pages):
            pages.append(PageAsset(index + 1, text=(page.extract_text() or "").strip()))
        if any(len(page.text) < 30 for page in pages):
            pdf = fitz.open(stream=file_bytes, filetype="pdf")
            try:
                for page in pages:
                    if len(page.text) < 30:
                        pix = pdf[page.page_number - 1].get_pixmap(dpi=render_dpi, alpha=False)
                        page.image_bytes = pix.tobytes("png")
                        page.mime_type = "image/png"
            finally:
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
        return [PageAsset(
            1,
            text="\n\n".join(paragraphs),
            tables=tables,
            embedded_images=_extract_docx_images(file_bytes),
        )]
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


def visual_payloads(asset: PageAsset) -> list[tuple[bytes, str]]:
    payloads = []
    if asset.image_bytes:
        payloads.append((asset.image_bytes, asset.mime_type or "image/png"))
    payloads.extend(asset.embedded_images)
    return payloads
