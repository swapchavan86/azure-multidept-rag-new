from dataclasses import dataclass, field
import io
import mimetypes
import os
import zipfile
from pathlib import PurePosixPath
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
MAX_FILE_BYTES = int(os.getenv("MAX_INGESTION_FILE_BYTES", str(100 * 1024 * 1024)))
MAX_DOCX_EMBEDDED_IMAGES = 20
MAX_DOCX_EMBEDDED_IMAGE_BYTES = 5 * 1024 * 1024
MAX_DOCX_EMBEDDED_IMAGE_PIXELS = 25_000_000


class DocumentValidationError(ValueError):
    """Permanent input/document integrity error; do not retry this job."""


def _validate_docx_package(file_bytes: bytes) -> None:
    max_entries = 1000
    max_uncompressed_bytes = 100 * 1024 * 1024
    max_compression_ratio = 100
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
            entries = archive.infolist()
            if len(entries) > max_entries:
                raise DocumentValidationError("DOCX package contains too many entries.")
            names = {entry.filename for entry in entries}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise DocumentValidationError("DOCX package is missing required document parts.")
            total_size = 0
            for entry in entries:
                path = PurePosixPath(entry.filename.replace("\\", "/"))
                if path.is_absolute() or ".." in path.parts:
                    raise DocumentValidationError("DOCX package contains an unsafe path.")
                if entry.file_size < 0 or entry.compress_size < 0:
                    raise DocumentValidationError("DOCX package contains invalid ZIP metadata.")
                total_size += entry.file_size
                if total_size > max_uncompressed_bytes:
                    raise DocumentValidationError("DOCX package exceeds the uncompressed size limit.")
                if entry.file_size and (
                    entry.compress_size == 0
                    or entry.file_size / entry.compress_size > max_compression_ratio
                ):
                    raise DocumentValidationError("DOCX package compression ratio exceeds the safety limit.")
                if entry.filename.lower().endswith("vbaproject.bin"):
                    raise DocumentValidationError("Macro-enabled Office documents are not supported.")
    except zipfile.BadZipFile as exc:
        raise DocumentValidationError("DOCX package is invalid or corrupted.") from exc


def validate_upload(file_bytes: bytes, filename: str) -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise DocumentValidationError("A valid filename is required.")
    if filename in {".", ".."} or "/" in filename or "\\" in filename:
        raise DocumentValidationError("Filename must not contain path components.")
    if any(ord(character) < 32 for character in filename):
        raise DocumentValidationError("Filename contains invalid control characters.")

    ext = os.path.splitext(filename.lower())[1]
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentValidationError(f"Unsupported file type: {ext or 'unknown'}")
    if not file_bytes:
        raise DocumentValidationError("Uploaded file is empty.")
    if len(file_bytes) > MAX_FILE_BYTES:
        raise DocumentValidationError(f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB ingestion limit.")

    signatures = {
        ".pdf": file_bytes.startswith(b"%PDF-"),
        ".png": file_bytes.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": file_bytes.startswith(b"\xff\xd8\xff"),
        ".jpeg": file_bytes.startswith(b"\xff\xd8\xff"),
        ".webp": (
            len(file_bytes) >= 12
            and file_bytes.startswith(b"RIFF")
            and file_bytes[8:12] == b"WEBP"
        ),
    }
    if ext == ".pdf":
        try:
            reader = pypdf.PdfReader(io.BytesIO(file_bytes), strict=True)
            if reader.is_encrypted:
                raise DocumentValidationError("Password-protected PDF files are not supported.")
            if len(reader.pages) == 0:
                raise DocumentValidationError("PDF contains no pages.")
            for page in reader.pages:
                page.get("/Type")
        except DocumentValidationError:
            raise
        except Exception as exc:
            raise DocumentValidationError("PDF content is invalid or corrupted.") from exc
    elif ext == ".docx":
        _validate_docx_package(file_bytes)
        try:
            docx.Document(io.BytesIO(file_bytes))
        except Exception as exc:
            raise DocumentValidationError("DOCX document content is invalid or corrupted.") from exc
    elif ext == ".txt":
        if b"\x00" in file_bytes:
            raise DocumentValidationError("Text file contains binary data.")
        try:
            file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentValidationError("Text file must be valid UTF-8.") from exc
    elif not signatures.get(ext, False):
        raise DocumentValidationError("File content does not match its extension.")

    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        from PIL import Image, UnidentifiedImageError
        try:
            with Image.open(io.BytesIO(file_bytes)) as image:
                if image.width * image.height > MAX_DOCX_EMBEDDED_IMAGE_PIXELS:
                    raise DocumentValidationError("Image dimensions exceed the supported pixel limit.")
                image.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise DocumentValidationError("Image file is invalid or corrupted.") from exc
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
        raise DocumentValidationError("DOCX package is invalid or corrupted.") from exc
    return images


def prepare_pages(file_bytes: bytes, filename: str, render_dpi: int = 144) -> list[PageAsset]:
    ext = validate_upload(file_bytes, filename)
    if ext == ".pdf":
        try:
            pages = []
            reader = pypdf.PdfReader(io.BytesIO(file_bytes), strict=True)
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
        except DocumentValidationError:
            raise
        except Exception as exc:
            raise DocumentValidationError("PDF content cannot be parsed safely.") from exc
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
